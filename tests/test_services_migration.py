# -*- coding: utf-8 -*-
"""BenchmarkService 및 MarketDataProvider 마이그레이션 검증 테스트."""

import pytest
import datetime
from unittest.mock import patch, MagicMock, AsyncMock
from sqlalchemy.orm import Session

from src.backend.models import Asset, Watchlist, HistoricalPrice, ExchangeRate
from src.backend.market import MarketDataProvider, MarketCalendar, FakeMarketAdapter
from src.backend.services.benchmark_service import BenchmarkService


@pytest.fixture
def fake_provider(db_session: Session):
    """FakeMarketAdapter가 주입된 테스트용 MarketDataProvider를 제공합니다."""
    kr_adapter = FakeMarketAdapter()
    kr_adapter.set_current_prices({
        "005930": 70000.0,
        "000660": 180000.0,
        "^KS11": 2700.0,
        "^KQ11": 850.0,
    })
    # 2026-06-15 (월), 2026-06-16 (화), 2026-06-17 (수) - 모두 일반 영업일
    kr_adapter.set_historical_prices("005930", [
        {"price_date": datetime.date(2026, 6, 15), "close_price": 70000.0},
        {"price_date": datetime.date(2026, 6, 16), "close_price": 71000.0},
        {"price_date": datetime.date(2026, 6, 17), "close_price": 72000.0},
    ])
    kr_adapter.set_stock_name("005930", "삼성전자")
    kr_adapter.set_stock_name("000660", "SK하이닉스")
    kr_adapter.set_exchange_rate(1350.0, sell_currency="USD", buy_currency="KRW")

    us_adapter = FakeMarketAdapter()
    us_adapter.set_current_prices({
        "AAPL": 180.0,
        "MSFT": 420.0,
        "^KS11": 2700.0,
        "^GSPC": 5200.0,
        "^IXIC": 16500.0,
    })
    us_adapter.set_historical_prices("AAPL", [
        {"price_date": datetime.date(2026, 6, 15), "close_price": 180.0},
        {"price_date": datetime.date(2026, 6, 16), "close_price": 182.0},
        {"price_date": datetime.date(2026, 6, 17), "close_price": 185.0},
    ])
    us_adapter.set_historical_prices("^KS11", [
        {"price_date": datetime.date(2026, 6, 15), "close_price": 2700.0},
        {"price_date": datetime.date(2026, 6, 16), "close_price": 2720.0},
        {"price_date": datetime.date(2026, 6, 17), "close_price": 2750.0},
    ])
    us_adapter.set_historical_prices("^GSPC", [
        {"price_date": datetime.date(2026, 6, 15), "close_price": 5200.0},
        {"price_date": datetime.date(2026, 6, 16), "close_price": 5250.0},
        {"price_date": datetime.date(2026, 6, 17), "close_price": 5300.0},
    ])
    us_adapter.set_stock_name("AAPL", "Apple Inc.")
    us_adapter.set_stock_name("MSFT", "Microsoft Corporation")
    us_adapter.set_exchange_rate(1350.0, sell_currency="USD", buy_currency="KRW")

    calendar = MarketCalendar()
    return MarketDataProvider(
        db=db_session,
        calendar=calendar,
        kr_adapter=kr_adapter,
        us_adapter=us_adapter,
    )


@pytest.mark.asyncio
async def test_benchmark_service_get_historical_prices_via_provider(db_session: Session, fake_provider: MarketDataProvider):
    """BenchmarkService가 MarketDataProvider를 통해 시세를 조회하고 List[HistoricalPrice]를 반환하는지 검증."""
    service = BenchmarkService(db=db_session, provider=fake_provider)

    start_date = datetime.date(2026, 6, 15)
    end_date = datetime.date(2026, 6, 17)

    prices = await service.get_historical_prices("^KS11", start_date, end_date)
    assert isinstance(prices, list)
    assert len(prices) == 3
    assert all(isinstance(p, HistoricalPrice) for p in prices)
    assert prices[0].ticker == "^KS11"
    assert prices[0].price_date == start_date
    assert prices[0].close_price == 2700.0
    assert prices[1].close_price == 2720.0
    assert prices[2].close_price == 2750.0


@pytest.mark.asyncio
async def test_benchmark_service_cumulative_returns_with_provider(db_session: Session, fake_provider: MarketDataProvider):
    """BenchmarkService의 calculate_cumulative_returns가 Provider 연동 상태에서 정상 동작하는지 검증."""
    from src.backend.models import AccountSnapshot
    for d, val in [
        (datetime.date(2026, 6, 15), 1000000.0),
        (datetime.date(2026, 6, 16), 1050000.0),
        (datetime.date(2026, 6, 17), 1070000.0)
    ]:
        db_session.add(AccountSnapshot(account_id=1, snapshot_date=d, period_deposit=0.0, total_valuation=val, total_profit=0.0))
    db_session.commit()

    service = BenchmarkService(db=db_session, provider=fake_provider)
    result = await service.calculate_cumulative_returns(
        start_date=datetime.date(2026, 6, 15),
        end_date=datetime.date(2026, 6, 17),
        tickers=["^KS11"],
    )

    assert "labels" in result
    assert "datasets" in result
    assert "alpha_summaries" in result
    assert len(result["datasets"]) == 2


@pytest.mark.asyncio
async def test_provider_exchange_rate_with_target_date_and_db_cache(db_session: Session, fake_provider: MarketDataProvider):
    """MarketDataProvider가 특정 일자 환율을 DB 캐시에서 우선 조회하고, 없을 시 어댑터에서 가져와 DB에 캐싱하는지 검증."""
    target_date = datetime.date(2026, 6, 25)
    adapter = fake_provider.get_adapter("KR")
    if isinstance(adapter, FakeMarketAdapter):
        adapter.set_exchange_rate(1395.0, sell_currency="USD", buy_currency="KRW", target_date=target_date)

    # 1. 처음 조회 시 어댑터에서 가져와 DB에 저장
    rate = await fake_provider.get_exchange_rate(sell_currency="USD", buy_currency="KRW", target_date=target_date)
    assert rate == 1395.0

    db_record = db_session.query(ExchangeRate).filter_by(date=target_date, currency="USD").first()
    assert db_record is not None
    assert db_record.rate == 1395.0

    # 2. DB에 이미 존재하는 경우 어댑터 없이 DB 값 반환
    rate_cached = await fake_provider.get_exchange_rate(sell_currency="USD", buy_currency="KRW", target_date=target_date)
    assert rate_cached == 1395.0


@pytest.mark.asyncio
async def test_async_kiwoom_client_check_holiday():
    """AsyncKiwoomClient.check_holiday가 정상 영업일/휴장일을 올바르게 판별하는지 검증."""
    from src.kiwoom.client import AsyncKiwoomClient

    # 모킹된 API 응답 테스트
    with patch("httpx.AsyncClient.post") as mock_post, \
         patch("src.kiwoom.auth.KiwoomAuthManager.get_valid_token", new_callable=AsyncMock, return_value="token"):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "return_code": "0",
            "stk_dt_pole_chart_qry": [{"dt": "20260616"}]
        }
        mock_post.return_value = mock_response

        async with AsyncKiwoomClient() as client:
            # 당일 데이터 존재 -> 영업일(False)
            is_holiday = await client.check_holiday(datetime.date(2026, 6, 16), "KR")
            assert is_holiday is False

            # 당일 데이터 없음 -> 휴장일(True)
            is_holiday_other = await client.check_holiday(datetime.date(2026, 6, 17), "KR")
            assert is_holiday_other is True

