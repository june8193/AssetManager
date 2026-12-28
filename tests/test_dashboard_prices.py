import datetime
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

from src.backend.main import app
from src.backend.market import MarketDataProvider, get_market_provider
from src.backend.models import Account, Asset, ExchangeRate, HistoricalPrice, Transaction, User
from src.backend.services.dashboard_service import DashboardService
from src.backend.services.ledger_engine import LedgerEngine


@pytest.mark.asyncio
async def test_get_current_prices_routes_by_country_and_cash(db_session, spy_market_adapter):
    """국내·해외·현금 티커가 MarketDataProvider를 통해 국가별 어댑터로 분기되고 현금은 1.0을 반환하는지 검증합니다."""
    db_session.add_all([
        Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="코어(지수)", country="KR"),
        Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US"),
        Asset(ticker="KRW", name="원화예수금", major_category="현금", sub_category="원화예수금", country="KR"),
    ])
    db_session.commit()

    kr_adapter = spy_market_adapter()
    kr_adapter.set_current_price("005930", 80000.0, 1.2)
    us_adapter = spy_market_adapter()
    us_adapter.set_current_price("AAPL", 190.0, -0.5)

    provider = MarketDataProvider(db=db_session, kr_adapter=kr_adapter, us_adapter=us_adapter)
    service = DashboardService(db_session, provider=provider)

    prices = await service.get_current_prices(["005930", "AAPL", "KRW"], force_update=True)

    assert prices["005930"] == 80000.0
    assert prices["AAPL"] == 190.0
    assert prices["KRW"] == 1.0
    assert kr_adapter.current_price_calls == [["005930"]]
    assert us_adapter.current_price_calls == [["AAPL"]]


@pytest.mark.asyncio
async def test_get_current_prices_holiday_uses_cache_without_adapter_call(db_session, spy_market_adapter):
    """평일 공휴일(휴장일)에 force_update=False이면 외부 어댑터를 호출하지 않고 DB 캐시를 반환하는지 검증합니다."""
    today = datetime.date.today()
    db_session.add(Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="코어(지수)", country="KR"))
    db_session.add(HistoricalPrice(ticker="005930", price_date=today, close_price=72000.0))
    db_session.commit()

    kr_adapter = spy_market_adapter()
    kr_adapter.set_current_price("005930", 75000.0, 0.0)
    provider = MarketDataProvider(db=db_session, kr_adapter=kr_adapter)
    service = DashboardService(db_session, provider=provider)

    with patch.object(provider.calendar, "is_kr_market_open", return_value=False):
        prices = await service.get_current_prices(["005930"], force_update=False)

    assert prices["005930"] == 72000.0
    assert kr_adapter.current_price_calls == []


@pytest.mark.asyncio
async def test_get_current_prices_open_market_fetches_adapter(db_session, spy_market_adapter):
    """장중 시간에는 캐시가 있어도 어댑터를 호출해 최신 시세를 반영하는지 검증합니다."""
    today = datetime.date.today()
    db_session.add(Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US"))
    db_session.add(HistoricalPrice(ticker="AAPL", price_date=today, close_price=150.0))
    db_session.commit()

    us_adapter = spy_market_adapter()
    us_adapter.set_current_price("AAPL", 180.0, 1.0)
    provider = MarketDataProvider(db=db_session, us_adapter=us_adapter)
    service = DashboardService(db_session, provider=provider)

    with patch.object(provider.calendar, "is_us_market_open", return_value=True):
        prices = await service.get_current_prices(["AAPL"], force_update=False)

    assert prices["AAPL"] == 180.0
    assert us_adapter.current_price_calls == [["AAPL"]]


def test_dashboard_summary_endpoint_uses_injected_provider(db_session, spy_market_adapter):
    """대시보드 요약 API가 FastAPI DI로 주입된 MarketDataProvider를 통해 시세를 계산하는지 검증합니다."""
    user = User(name="Tester")
    db_session.add(user)
    db_session.commit()

    account = Account(user_id=user.id, name="Main", provider="키움", is_active=True)
    db_session.add(account)
    db_session.commit()

    samsung = Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="코어(지수)", country="KR")
    db_session.add(samsung)
    db_session.commit()

    db_session.add(
        Transaction(
            account_id=account.id,
            asset_id=samsung.id,
            transaction_date=datetime.date.today(),
            type="BUY",
            quantity=10.0,
            price=70000.0,
            total_amount=700000.0,
            currency="KRW",
        )
    )
    db_session.commit()

    kr_adapter = spy_market_adapter()
    kr_adapter.set_current_price("005930", 85000.0, 2.0)
    kr_adapter.set_exchange_rate(1380.0, "USD", "KRW")
    provider = MarketDataProvider(db=db_session, kr_adapter=kr_adapter)

    app.dependency_overrides[get_market_provider] = lambda: provider
    client = TestClient(app)
    try:
        response = client.get("/api/dashboard/summary?force_update=true")
        assert response.status_code == 200
        data = response.json()
        assert data["total_valuation_krw"] == 850000.0
        assert data["exchange_rate"]["rate"] == 1380.0
        assert kr_adapter.current_price_calls == [["005930"]]
    finally:
        app.dependency_overrides.pop(get_market_provider, None)


@pytest.mark.asyncio
async def test_get_dashboard_summary_replays_ledger_once(db_session, spy_market_adapter):
    """대시보드 요약 실행 시 원장 리플레이(get_positions_by_account)가 1회만 수행되는지 검증합니다."""
    user = User(name="Replay Tester")
    db_session.add(user)
    db_session.flush()
    acc = Account(user_id=user.id, name="Main", provider="키움", is_active=True)
    krw = Asset(ticker="KRW", name="원화예수금", major_category="현금", sub_category="원화예수금", country="KR")
    samsung = Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="코어(지수)", country="KR")
    db_session.add_all([acc, krw, samsung])
    db_session.flush()
    today = datetime.date.today()
    db_session.add_all([
        Transaction(
            account_id=acc.id, asset_id=krw.id, transaction_date=today,
            type="DEPOSIT", quantity=1_000_000.0, price=1.0, total_amount=1_000_000.0, currency="KRW",
        ),
        Transaction(
            account_id=acc.id, asset_id=samsung.id, transaction_date=today,
            type="BUY", quantity=5.0, price=70_000.0, total_amount=350_000.0, currency="KRW",
        ),
        ExchangeRate(date=today, currency="USD", rate=1400.0),
    ])
    db_session.commit()

    kr_adapter = spy_market_adapter()
    kr_adapter.set_current_price("005930", 80_000.0)
    provider = MarketDataProvider(db=db_session, kr_adapter=kr_adapter)
    service = DashboardService(db_session, provider=provider)

    with patch.object(
        LedgerEngine,
        "get_positions_by_account",
        wraps=LedgerEngine.get_positions_by_account,
    ) as spy_replay:
        summary = await service.get_dashboard_summary(force_update=True)

    assert spy_replay.call_count == 1
    # 현금 650,000 + 삼성전자 5 * 80,000 = 1,050,000
    assert summary["total_valuation_krw"] == pytest.approx(1_050_000.0)
    assert summary["exchange_rate"]["rate"] == pytest.approx(1400.0)
    assert len(summary["accounts"]) == 1
    assert summary["accounts"][0]["total_valuation_krw"] == pytest.approx(1_050_000.0)
    assert {a["ticker"] for a in summary["accounts"][0]["assets"]} == {"KRW", "005930"}


@pytest.mark.asyncio
async def test_get_dashboard_summary_fx_and_price_fallback_via_valuation(db_session, spy_market_adapter):
    """현재가 조회 실패(0.0) 시 직전 유효 종가로 폴백하고 DB 환율이 프로바이더보다 우선 적용되는지 검증합니다."""
    today = datetime.date.today()
    user = User(name="Fallback Tester")
    db_session.add(user)
    db_session.flush()
    acc = Account(user_id=user.id, name="US Main", provider="토스", is_active=True)
    usd = Asset(ticker="USD", name="달러예수금", major_category="현금", sub_category="달러예수금", country="US")
    aapl = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="알파(성장)", country="US")
    db_session.add_all([acc, usd, aapl])
    db_session.flush()
    db_session.add_all([
        Transaction(
            account_id=acc.id, asset_id=usd.id, transaction_date=today - datetime.timedelta(days=5),
            type="DEPOSIT", quantity=1000.0, price=1.0, total_amount=1000.0, currency="USD",
        ),
        Transaction(
            account_id=acc.id, asset_id=aapl.id, transaction_date=today - datetime.timedelta(days=5),
            type="BUY", quantity=2.0, price=200.0, total_amount=400.0, currency="USD",
        ),
        ExchangeRate(date=today - datetime.timedelta(days=1), currency="USD", rate=1380.0),
        HistoricalPrice(ticker="AAPL", price_date=today - datetime.timedelta(days=2), close_price=215.0),
    ])
    db_session.commit()

    adapter = spy_market_adapter()
    adapter.set_current_price("AAPL", 0.0)
    adapter.set_exchange_rate(1500.0, "USD", "KRW")
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)
    service = DashboardService(db_session, provider=provider)

    # force_update=False: DB 환율(1380.0) 우선, AAPL 현재가 0.0 실패 시 직전 유효 종가(215.0) 폴백
    with patch.object(provider.calendar, "is_us_market_open", return_value=True):
        summary = await service.get_dashboard_summary(force_update=False)

    # USD 현금 600 + AAPL 2 * 215 = 1030 USD * 1380 = 1,421,400 KRW
    assert summary["exchange_rate"]["rate"] == pytest.approx(1380.0)
    assert summary["exchange_rate"]["date"] == today - datetime.timedelta(days=1)
    assert summary["total_valuation_krw"] == pytest.approx(1030.0 * 1380.0)
    aapl_entry = next(a for a in summary["accounts"][0]["assets"] if a["ticker"] == "AAPL")
    assert aapl_entry["price"] == pytest.approx(215.0)

    # force_update=True: 실시간 환율(1500.0)이 적용되면 exchange_rate.date도 평가 기준일(today)로 일치해야 함
    summary_forced = await service.get_dashboard_summary(force_update=True)
    assert summary_forced["exchange_rate"]["rate"] == pytest.approx(1500.0)
    assert summary_forced["exchange_rate"]["date"] == today
    assert summary_forced["total_valuation_krw"] == pytest.approx(1030.0 * 1500.0)

    # force_update=True에서 실시간 환율이 우연히 DB 환율(1380.0)과 같아도 출처 날짜는 today여야 함
    adapter.set_exchange_rate(1380.0, "USD", "KRW")
    summary_same_live = await service.get_dashboard_summary(force_update=True)
    assert summary_same_live["exchange_rate"]["rate"] == pytest.approx(1380.0)
    assert summary_same_live["exchange_rate"]["date"] == today
