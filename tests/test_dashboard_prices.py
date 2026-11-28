import datetime
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

from src.backend.main import app
from src.backend.market import MarketDataProvider, get_market_provider
from src.backend.models import Account, Asset, HistoricalPrice, Transaction, User
from src.backend.services.dashboard_service import DashboardService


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
