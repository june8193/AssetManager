import datetime
from unittest.mock import AsyncMock, Mock, patch
import pytest
from sqlalchemy.orm import Session

from src.backend.market import FakeMarketAdapter, MarketDataProvider
from src.backend.models import ExchangeRate
from src.kiwoom.api import KiwoomAPI


@pytest.mark.asyncio
async def test_kiwoom_api_get_exchange_rate():
    """KiwoomAPI.get_exchange_rate 메서드가 헤더 및 바디를 올바르게 설정하여 호출하는지 검증합니다."""
    api = KiwoomAPI()

    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.json = Mock(return_value={
        "return_code": 0,
        "sell_aplc_exrt": "1,415.96",
        "buy_aplc_exrt": "0.00",
        "aplc_exrt": "1415.960000"
    })

    with patch("httpx.post", return_value=mock_response) as mock_post:
        res = api.get_exchange_rate(token="mock_token", sell_crnc="USD", buy_crnc="KRW", exch_tp="2")

        assert res is not None
        assert res["sell_aplc_exrt"] == "1,415.96"

        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        assert args[0] == "https://api.kiwoom.com/api/us/exchange"
        assert kwargs["headers"]["api-id"] == "ust31301"
        assert kwargs["headers"]["authorization"] == "Bearer mock_token"
        assert kwargs["json"]["sell_crnc_code"] == "USD"
        assert kwargs["json"]["buy_crnc_code"] == "KRW"
        assert kwargs["json"]["exch_tp"] == "2"


@pytest.mark.asyncio
async def test_fetch_and_save_exchange_rate(db_session: Session):
    """MarketDataProvider.get_exchange_rate(force_update=True)가 환율을 조회해 DB에 저장 및 갱신하는지 검증합니다."""
    kr_adapter = FakeMarketAdapter()
    kr_adapter.set_exchange_rate(1385.5, sell_currency="USD", buy_currency="KRW")
    provider = MarketDataProvider(db=db_session, kr_adapter=kr_adapter)

    target_date = datetime.date(2026, 7, 19)

    # 1. 신규 저장 테스트
    rate = await provider.get_exchange_rate(
        sell_currency="USD",
        buy_currency="KRW",
        target_date=target_date,
        force_update=True,
    )
    assert rate == 1385.5

    db_rate = db_session.query(ExchangeRate).filter_by(date=target_date, currency="USD").first()
    assert db_rate is not None
    assert db_rate.rate == 1385.5

    # 2. 업데이트(덮어쓰기) 테스트
    kr_adapter.set_exchange_rate(1390.0, sell_currency="USD", buy_currency="KRW")
    rate_updated = await provider.get_exchange_rate(
        sell_currency="USD",
        buy_currency="KRW",
        target_date=target_date,
        force_update=True,
    )
    assert rate_updated == 1390.0

    db_rate_updated = db_session.query(ExchangeRate).filter_by(date=target_date, currency="USD").first()
    assert db_rate_updated.rate == 1390.0


@pytest.mark.asyncio
async def test_update_all_market_prices_exchange_trigger(db_session: Session):
    """오전 9시 30분 이후 영업일에 당일 환율 정보가 없으면 환율 수집이 트리거되는지 검증합니다."""
    today = datetime.date(2026, 7, 20)  # 월요일 (영업일)

    kr_adapter = FakeMarketAdapter()
    kr_adapter.get_exchange_rate = AsyncMock(return_value=1350.0)
    provider = MarketDataProvider(db=db_session, kr_adapter=kr_adapter)

    # 1. 오전 9시 30분 이전(오전 9시 00분) 실행 시 -> 환율 수집 미실행
    now_kst_9am = datetime.datetime(2026, 7, 20, 9, 0, 0)
    await provider.refresh_all_market_prices(is_manual=False, now=now_kst_9am)
    kr_adapter.get_exchange_rate.assert_not_called()

    # 2. 오전 9시 30분 이후(오전 9시 30분) 실행 & DB에 오늘 환율이 없을 때 -> 환율 수집 실행
    now_kst_930am = datetime.datetime(2026, 7, 20, 9, 30, 0)
    await provider.refresh_all_market_prices(is_manual=False, now=now_kst_930am)
    kr_adapter.get_exchange_rate.assert_called_once()
    saved = db_session.query(ExchangeRate).filter_by(date=today, currency="USD").first()
    assert saved is not None
    assert saved.rate == 1350.0

    # 3. 오전 9시 30분 이후 실행 & DB에 이미 오늘 환율이 있을 때 -> 환율 수집 스킵
    kr_adapter.get_exchange_rate.reset_mock()
    now_kst_10am = datetime.datetime(2026, 7, 20, 10, 0, 0)
    await provider.refresh_all_market_prices(is_manual=False, now=now_kst_10am)
    kr_adapter.get_exchange_rate.assert_not_called()

    # 4. 수동 새로고침 (is_manual=True) 일 때 -> 오전 9시 30분 이후여도 환율 수집 미실행
    kr_adapter.get_exchange_rate.reset_mock()
    db_session.delete(saved)
    db_session.commit()
    await provider.refresh_all_market_prices(is_manual=True, now=now_kst_930am)
    kr_adapter.get_exchange_rate.assert_not_called()
