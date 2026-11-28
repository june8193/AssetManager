import pytest
import datetime
from unittest.mock import patch
from src.backend.models import User, Account, Asset, Transaction, ExchangeRate, HistoricalPrice
from src.backend.market import FakeMarketAdapter, MarketDataProvider, get_market_provider
from src.backend.services.portfolio_service import get_portfolio_status
from src.backend.main import app


@pytest.fixture
def setup_portfolio_data(portfolio_builder):
    """테스트용 사용자, 계좌, 자산 마스터 및 초기 예수금 데이터를 셋업합니다."""
    portfolio_builder.with_user("Test Owner")
    account = portfolio_builder.with_account(name="Test Brokerage", provider="KB증권")

    krw_cash = portfolio_builder.with_cash_asset("KRW")
    usd_cash = portfolio_builder.with_cash_asset("USD")
    aapl = portfolio_builder.with_asset(
        ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US"
    )
    samsung = portfolio_builder.with_asset(
        ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR"
    )

    portfolio_builder.with_exchange_rate(1350.0, rate_date=datetime.date(2026, 6, 20))
    portfolio_builder.with_exchange_rate(1360.0, rate_date=datetime.date(2026, 6, 23))

    for d, p in [(20, 180.0), (22, 185.0), (23, 186.0)]:
        portfolio_builder.with_historical_price("AAPL", p, price_date=datetime.date(2026, 6, d))
    for d, p in [(20, 70000.0), (22, 71000.0), (23, 71500.0)]:
        portfolio_builder.with_historical_price("005930", p, price_date=datetime.date(2026, 6, d))

    # 2026-06-20: KRW 1,000,000 입금 및 USD 1,000 입금
    portfolio_builder.with_transaction(
        account=account, asset=krw_cash, tx_type="DEPOSIT",
        transaction_date=datetime.date(2026, 6, 20), quantity=1000000.0, price=1.0, currency="KRW",
    )
    portfolio_builder.with_transaction(
        account=account, asset=usd_cash, tx_type="DEPOSIT",
        transaction_date=datetime.date(2026, 6, 20), quantity=1000.0, price=1.0, currency="USD",
    )
    # 2026-06-21: 삼성전자 10주 매수 (단가 70,000원), AAPL 5주 매수 (단가 180$)
    portfolio_builder.with_transaction(
        account=account, asset=samsung, tx_type="BUY",
        transaction_date=datetime.date(2026, 6, 21), quantity=10.0, price=70000.0, currency="KRW",
    )
    portfolio_builder.with_transaction(
        account=account, asset=aapl, tx_type="BUY",
        transaction_date=datetime.date(2026, 6, 21), quantity=5.0, price=180.0, currency="USD",
    )
    # 2026-06-23: 삼성전자 3주 매도 (단가 71,000원)
    portfolio_builder.with_transaction(
        account=account, asset=samsung, tx_type="SELL",
        transaction_date=datetime.date(2026, 6, 23), quantity=3.0, price=71000.0, currency="KRW",
    )
    portfolio_builder.commit()

    return {
        "account": account,
        "krw_cash": krw_cash,
        "usd_cash": usd_cash,
        "aapl": aapl,
        "samsung": samsung,
    }

@pytest.mark.asyncio
async def test_get_portfolio_status_by_date(db_session, setup_portfolio_data, fake_market_provider):
    """특정 과거 일자에 맞추어 주식 수량 및 예수금 잔고가 정확히 조회되는지 확인합니다."""
    # 1. 2026-06-20 기준 (입금만 완료된 상태)
    status_20 = await get_portfolio_status(db_session, "2026-06-20", provider=fake_market_provider)
    assert status_20["cash_balances"]["KRW"] == 1000000.0
    assert status_20["cash_balances"]["USD"] == 1000.0
    assert len(status_20["holdings"]) == 0  # 주식 매수 전

    # 2. 2026-06-22 기준 (삼성전자 10주, AAPL 5주 매수한 상태)
    # 예수금: KRW 300,000 (100만 - 70만), USD 100 (1000 - 900)
    status_22 = await get_portfolio_status(db_session, "2026-06-22", provider=fake_market_provider)
    assert status_22["cash_balances"]["KRW"] == 300000.0
    assert status_22["cash_balances"]["USD"] == 100.0
    
    # 보유 종목 검증
    holdings = {h["ticker"]: h for h in status_22["holdings"]}
    assert len(holdings) == 2
    assert holdings["AAPL"]["quantity"] == 5.0
    assert holdings["AAPL"]["current_price"] == 185.0  # 22일 주가 반영
    assert holdings["AAPL"]["valuation"] == 5.0 * 185.0
    
    assert holdings["005930"]["quantity"] == 10.0
    assert holdings["005930"]["current_price"] == 71000.0  # 22일 주가 반영

    # 3. 2026-06-23 기준 (삼성전자 3주 매도한 상태)
    # 예수금: KRW 513,000 (30만 + 21.3만)
    # 삼성전자 수량: 7주
    status_23 = await get_portfolio_status(db_session, "2026-06-23", provider=fake_market_provider)
    assert status_23["cash_balances"]["KRW"] == 513000.0
    holdings_23 = {h["ticker"]: h for h in status_23["holdings"]}
    assert holdings_23["005930"]["quantity"] == 7.0

@pytest.mark.asyncio
async def test_get_portfolio_status_exchange_rate_fallback(db_session, setup_portfolio_data):
    """과거 환율이 등록되어 있지 않은 주말/공휴일 조회 시 직전 영업일의 최근 환율을 사용하는지 검증합니다."""
    adapter = FakeMarketAdapter()
    adapter.set_exchange_rate(0.0, "USD", "KRW")
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)

    # 2026-06-21 (일요일) 조회
    # DB에는 2026-06-20 환율(1350.0)만 있으므로 이를 사용해야 함 (23일 환율은 미래이므로 배제)
    status_21 = await get_portfolio_status(db_session, "2026-06-21", provider=provider)
    assert status_21["exchange_rate"] == 1350.0

    # 2026-06-23 (화요일) 조회 -> 당일 환율(1360.0)이 있으므로 그것을 사용해야 함
    status_23 = await get_portfolio_status(db_session, "2026-06-23", provider=provider)
    assert status_23["exchange_rate"] == 1360.0

def test_portfolio_status_api_endpoint(db_session, setup_portfolio_data, fake_market_provider, client):
    """TestClient를 통해 REST API 엔드포인트의 구조와 응답을 검증합니다."""
    # 실제 애플리케이션의 DB 의존성을 테스트 세션 DB로 재정의
    from src.backend.database import get_db
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider

    try:
        response = client.get("/api/portfolio/status?date=2026-06-22")
        assert response.status_code == 200
        data = response.json()

        assert "total_valuation_krw" in data
        assert "cash_balances" in data
        assert "exchange_rate" in data
        assert "holdings" in data

        assert data["cash_balances"]["KRW"] == 300000.0
        assert len(data["holdings"]) == 2
    finally:
        # 의존성 재정의 해제
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_get_portfolio_status_holiday_uses_cache_without_adapter_call(
    db_session, setup_portfolio_data, spy_market_adapter
):
    """평일 공휴일(휴장일)에 오늘 기준 포트폴리오 조회 시 외부 어댑터를 호출하지 않고 DB 캐시를 사용하는지 검증합니다."""
    today = datetime.date.today()
    db_session.add_all([
        HistoricalPrice(ticker="AAPL", price_date=today, close_price=195.0),
        HistoricalPrice(ticker="005930", price_date=today, close_price=72500.0),
    ])
    db_session.commit()

    spy_adapter = spy_market_adapter()
    spy_adapter.set_current_price("AAPL", 999.0, 0.0)
    spy_adapter.set_current_price("005930", 99999.0, 0.0)
    provider = MarketDataProvider(db=db_session, kr_adapter=spy_adapter, us_adapter=spy_adapter)

    with patch.object(provider.calendar, "is_kr_market_open", return_value=False), \
         patch.object(provider.calendar, "is_us_market_open", return_value=False):
        status = await get_portfolio_status(db_session, provider=provider)

    holdings = {h["ticker"]: h for h in status["holdings"]}
    assert holdings["AAPL"]["current_price"] == 195.0
    assert holdings["005930"]["current_price"] == 72500.0
    assert spy_adapter.current_price_calls == []


def test_portfolio_status_api_uses_injected_market_provider(db_session, setup_portfolio_data, client):
    """포트폴리오 API 엔드포인트가 FastAPI DI로 주입된 MarketDataProvider를 사용하는지 검증합니다."""
    adapter = FakeMarketAdapter()
    adapter.set_current_price("AAPL", 210.0, 1.0)
    adapter.set_current_price("005930", 80000.0, 1.0)
    adapter.set_exchange_rate(1400.0, "USD", "KRW")
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)

    app.dependency_overrides[get_market_provider] = lambda: provider
    try:
        with patch.object(provider.calendar, "is_kr_market_open", return_value=True), \
             patch.object(provider.calendar, "is_us_market_open", return_value=True):
            response = client.get("/api/portfolio/status")
        assert response.status_code == 200
        data = response.json()
        holdings = {h["ticker"]: h for h in data["holdings"]}
        assert holdings["AAPL"]["current_price"] == 210.0
        assert holdings["005930"]["current_price"] == 80000.0
    finally:
        app.dependency_overrides.pop(get_market_provider, None)
