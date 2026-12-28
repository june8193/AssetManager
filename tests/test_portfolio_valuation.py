import datetime
import pytest
from sqlalchemy import event

from src.backend.market import FakeMarketAdapter, MarketDataProvider
from src.backend.models import Account, Asset, ExchangeRate, HistoricalPrice, Transaction, User
from src.backend.services.ledger_engine import LedgerEngine
from src.backend.services.portfolio_valuation import DEFAULT_USD_KRW_RATE, PortfolioValuation


class _FxSpyFakeAdapter(FakeMarketAdapter):
    """환율 및 현재가 호출 횟수와 예외/실패 시나리오를 제어하는 테스트용 어댑터."""

    def __init__(self) -> None:
        super().__init__()
        self.fx_calls: list[tuple[str, str, datetime.date | None]] = []
        self.current_price_calls: list[list[str]] = []
        self.raise_on_fx: bool = False
        self.raise_on_prices: bool = False

    async def get_exchange_rate(
        self,
        sell_currency: str = "USD",
        buy_currency: str = "KRW",
        target_date: datetime.date | None = None,
    ):
        self.fx_calls.append((sell_currency, buy_currency, target_date))
        if self.raise_on_fx:
            raise RuntimeError("FX provider unavailable")
        return await super().get_exchange_rate(sell_currency, buy_currency, target_date=target_date)

    async def get_current_prices(self, tickers: list[str]):
        self.current_price_calls.append(list(tickers))
        if self.raise_on_prices:
            raise RuntimeError("Price provider unavailable")
        return await super().get_current_prices(tickers)


def _seed_multi_account_portfolio(db_session):
    """복수 활성/비활성 계좌와 국내·해외·현금 자산을 포함한 테스트 포트폴리오를 구성합니다."""
    user = User(name="Valuation Tester")
    db_session.add(user)
    db_session.flush()

    acc_kr = Account(user_id=user.id, name="국내계좌", provider="키움", account_type="BROKERAGE", is_active=True)
    acc_us = Account(user_id=user.id, name="해외계좌", provider="토스", account_type="BROKERAGE", is_active=True)
    acc_inactive = Account(user_id=user.id, name="해지계좌", provider="구증권", account_type="BROKERAGE", is_active=False)
    db_session.add_all([acc_kr, acc_us, acc_inactive])
    db_session.flush()

    krw = Asset(ticker="KRW", name="원화", major_category="현금", sub_category="원화예수금", country="KR")
    usd = Asset(ticker="USD", name="달러", major_category="현금", sub_category="달러예수금", country="US")
    samsung = Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR")
    aapl = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US")
    db_session.add_all([krw, usd, samsung, aapl])
    db_session.flush()

    today = datetime.date.today()
    db_session.add_all([
        # 국내계좌: 원화 1,000,000 입금 후 삼성전자 10주 @ 70,000 매수 -> 현금 300,000 + 삼성전자 10주
        Transaction(
            account_id=acc_kr.id, asset_id=krw.id, transaction_date=today,
            type="DEPOSIT", quantity=1_000_000.0, price=1.0, total_amount=1_000_000.0, currency="KRW",
        ),
        Transaction(
            account_id=acc_kr.id, asset_id=samsung.id, transaction_date=today,
            type="BUY", quantity=10.0, price=70_000.0, total_amount=700_000.0, currency="KRW",
        ),
        # 해외계좌: 달러 1,000 입금 후 애플 2주 @ 200 매수 -> 현금 $600 + 애플 2주
        Transaction(
            account_id=acc_us.id, asset_id=usd.id, transaction_date=today,
            type="DEPOSIT", quantity=1_000.0, price=1.0, total_amount=1_000.0, currency="USD",
        ),
        Transaction(
            account_id=acc_us.id, asset_id=aapl.id, transaction_date=today,
            type="BUY", quantity=2.0, price=200.0, total_amount=400.0, currency="USD",
        ),
        # 비활성 계좌: 제외되어야 함
        Transaction(
            account_id=acc_inactive.id, asset_id=krw.id, transaction_date=today,
            type="DEPOSIT", quantity=9_999_999.0, price=1.0, total_amount=9_999_999.0, currency="KRW",
        ),
        ExchangeRate(date=today, currency="USD", rate=1400.0),
        HistoricalPrice(ticker="005930", price_date=today, close_price=80_000.0),
        HistoricalPrice(ticker="AAPL", price_date=today, close_price=250.0),
    ])
    db_session.commit()
    return acc_kr, acc_us, acc_inactive


@pytest.mark.asyncio
async def test_portfolio_valuation_evaluates_accounts_tickers_and_categories(
    db_session, fake_market_adapter, fake_market_provider
):
    """PortfolioValuation이 계좌별·티커별·카테고리별 원화/외화 평가액을 일괄 산출하고 비활성 계좌를 제외한다."""
    acc_kr, acc_us, acc_inactive = _seed_multi_account_portfolio(db_session)
    fake_market_adapter.set_current_price("005930", 80_000.0)
    fake_market_adapter.set_current_price("AAPL", 250.0)
    today = datetime.date.today()

    valuation = PortfolioValuation(db_session, provider=fake_market_provider)
    result = await valuation.evaluate(as_of=today)

    # 환율 1400 적용:
    # 국내계좌: KRW 300,000 + 삼성전자 10 * 80,000 (800,000) = 1,100,000
    # 해외계좌: USD 600 * 1400 (840,000) + 애플 2 * 250 * 1400 (700,000) = 1,540,000
    # 합계: 2,640,000
    assert result.exchange_rate == pytest.approx(1400.0)
    assert result.total_valuation_krw == pytest.approx(2_640_000.0)
    assert result.cash_balances["KRW"] == pytest.approx(300_000.0)
    assert result.cash_balances["USD"] == pytest.approx(600.0)

    assert acc_inactive.id not in result.by_account
    assert result.by_account[acc_kr.id].total_valuation_krw == pytest.approx(1_100_000.0)
    assert result.by_account[acc_us.id].total_valuation_krw == pytest.approx(1_540_000.0)

    assert result.by_ticker["005930"].valuation == pytest.approx(800_000.0)
    assert result.by_ticker["005930"].valuation_krw == pytest.approx(800_000.0)
    assert result.by_ticker["AAPL"].valuation == pytest.approx(500.0)
    assert result.by_ticker["AAPL"].valuation_krw == pytest.approx(700_000.0)

    assert result.by_category["주식"].value_krw == pytest.approx(1_500_000.0)
    assert result.by_category["주식"].sub_categories["알파(성장)"] == pytest.approx(800_000.0)
    assert result.by_category["주식"].sub_categories["코어(지수)"] == pytest.approx(700_000.0)
    assert result.by_category["현금"].value_krw == pytest.approx(1_140_000.0)


def test_ledger_engine_get_positions_by_account_avoids_n_plus_one(db_session):
    """LedgerEngine.get_positions_by_account가 계좌 수와 무관하게 일정한 쿼리 수로 일괄 조회한다."""
    user = User(name="Batch Tester")
    db_session.add(user)
    db_session.flush()

    krw = Asset(ticker="KRW", name="원화", major_category="현금", sub_category="원화예수금", country="KR")
    db_session.add(krw)
    db_session.flush()

    accounts = [
        Account(user_id=user.id, name=f"계좌{i}", provider="키움", account_type="BROKERAGE", is_active=True)
        for i in range(6)
    ]
    db_session.add_all(accounts)
    db_session.flush()

    for idx, acc in enumerate(accounts):
        db_session.add(
            Transaction(
                account_id=acc.id, asset_id=krw.id, transaction_date=datetime.date.today(),
                type="DEPOSIT", quantity=1000.0 * (idx + 1), price=1.0, total_amount=1000.0 * (idx + 1), currency="KRW",
            )
        )
    db_session.commit()

    query_count = 0

    def count_queries(conn, cursor, statement, parameters, context, executemany):
        nonlocal query_count
        query_count += 1

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count_queries)
    try:
        states = LedgerEngine.get_positions_by_account(db_session)
    finally:
        event.remove(engine, "before_cursor_execute", count_queries)

    assert len(states) == 6
    # 6개 계좌여도 계좌별 3N(18회)이 아니라 고정 소수 쿼리(<= 5회)로 완료되어야 함
    assert query_count <= 5
    for idx, acc in enumerate(accounts):
        assert states[acc.id].cash_krw == pytest.approx(1000.0 * (idx + 1))


def test_portfolio_valuation_evaluate_sync_with_explicit_prices(db_session, fake_market_provider):
    """evaluate_sync가 전달된 환율과 시세 맵으로 동기 평가를 수행한다."""
    acc_kr, acc_us, _ = _seed_multi_account_portfolio(db_session)
    valuation = PortfolioValuation(db_session, provider=fake_market_provider)

    result = valuation.evaluate_sync(
        as_of=datetime.date.today(),
        exchange_rate=1500.0,
        price_map={"005930": 90_000.0, "AAPL": 300.0},
    )

    # 국내계좌: 300,000 + 10 * 90,000 = 1,200,000
    # 해외계좌: (600 + 2 * 300) * 1500 = 1,800,000
    assert result.total_valuation_krw == pytest.approx(3_000_000.0)
    assert result.by_account[acc_kr.id].total_valuation_krw == pytest.approx(1_200_000.0)
    assert result.by_account[acc_us.id].total_valuation_krw == pytest.approx(1_800_000.0)


@pytest.mark.asyncio
async def test_evaluate_prefers_db_exchange_rate_on_or_before_as_of_without_provider_call(
    db_session,
):
    """기준일 이하 DB 유효 환율이 있으면 미래·비유효 환율을 무시하고 프로바이더를 호출하지 않는다."""
    today = datetime.date.today()
    target_date = today - datetime.timedelta(days=2)
    user = User(name="FX Priority Tester")
    db_session.add(user)
    db_session.flush()
    acc = Account(user_id=user.id, name="해외계좌", provider="토스", account_type="BROKERAGE", is_active=True)
    usd = Asset(ticker="USD", name="달러", major_category="현금", sub_category="달러예수금", country="US")
    db_session.add_all([acc, usd])
    db_session.flush()
    db_session.add_all([
        Transaction(
            account_id=acc.id, asset_id=usd.id, transaction_date=target_date - datetime.timedelta(days=5),
            type="DEPOSIT", quantity=100.0, price=1.0, total_amount=100.0, currency="USD",
        ),
        ExchangeRate(date=target_date - datetime.timedelta(days=2), currency="USD", rate=1370.0),
        ExchangeRate(date=target_date - datetime.timedelta(days=1), currency="USD", rate=0.0),
        ExchangeRate(date=target_date + datetime.timedelta(days=1), currency="USD", rate=1500.0),
    ])
    db_session.commit()

    adapter = _FxSpyFakeAdapter()
    adapter.set_exchange_rate(1420.0, "USD", "KRW")
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)
    valuation = PortfolioValuation(db_session, provider=provider)

    result = await valuation.evaluate(as_of=target_date, allow_fx_fallback=True)

    assert result.exchange_rate == pytest.approx(1370.0)
    assert result.total_valuation_krw == pytest.approx(137_000.0)
    assert adapter.fx_calls == []


@pytest.mark.asyncio
async def test_evaluate_fx_fallback_allowed_disallowed_and_default_policy(db_session):
    """DB 환율 부재 시 실시간 폴백 허용/비허용, 예외/실패 기본값 폴백, force_update 우선순위를 검증한다."""
    today = datetime.date.today()
    target_date = today - datetime.timedelta(days=3)
    user = User(name="FX Policy Tester")
    db_session.add(user)
    db_session.flush()
    acc = Account(user_id=user.id, name="해외계좌", provider="토스", account_type="BROKERAGE", is_active=True)
    usd = Asset(ticker="USD", name="달러", major_category="현금", sub_category="달러예수금", country="US")
    db_session.add_all([acc, usd])
    db_session.flush()
    db_session.add_all([
        Transaction(
            account_id=acc.id, asset_id=usd.id, transaction_date=target_date - datetime.timedelta(days=1),
            type="DEPOSIT", quantity=100.0, price=1.0, total_amount=100.0, currency="USD",
        ),
        # 기준일 이후 미래 환율만 존재
        ExchangeRate(date=target_date + datetime.timedelta(days=2), currency="USD", rate=1550.0),
    ])
    db_session.commit()

    adapter = _FxSpyFakeAdapter()
    adapter.set_exchange_rate(1420.0, "USD", "KRW")
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)
    valuation = PortfolioValuation(db_session, provider=provider)

    # 1. 실시간 폴백 비허용: 프로바이더 호출 없이 기본값 사용
    res_no_fallback = await valuation.evaluate(
        as_of=target_date,
        allow_fx_fallback=False,
        default_exchange_rate=1380.0,
    )
    assert res_no_fallback.exchange_rate == pytest.approx(1380.0)
    assert res_no_fallback.total_valuation_krw == pytest.approx(138_000.0)
    assert adapter.fx_calls == []

    # 2. 실시간 폴백 허용 + 프로바이더 예외: 기본값으로 폴백
    adapter.raise_on_fx = True
    res_exc = await valuation.evaluate(
        as_of=target_date,
        allow_fx_fallback=True,
    )
    assert res_exc.exchange_rate == pytest.approx(DEFAULT_USD_KRW_RATE)
    assert res_exc.total_valuation_krw == pytest.approx(100.0 * DEFAULT_USD_KRW_RATE)
    assert len(adapter.fx_calls) == 1

    # 3. 실시간 폴백 허용 + 프로바이더 0.0 반환: 기본값으로 폴백
    adapter.raise_on_fx = False
    adapter.set_exchange_rate(0.0, "USD", "KRW")
    res_zero = await valuation.evaluate(
        as_of=target_date,
        allow_fx_fallback=True,
        default_exchange_rate=1390.0,
    )
    assert res_zero.exchange_rate == pytest.approx(1390.0)
    assert len(adapter.fx_calls) == 2

    # 4. 실시간 폴백 허용 + 정상 응답: 프로바이더 환율 사용
    adapter.set_exchange_rate(1420.0, "USD", "KRW")
    res_live = await valuation.evaluate(
        as_of=target_date,
        allow_fx_fallback=True,
    )
    assert res_live.exchange_rate == pytest.approx(1420.0)
    assert res_live.total_valuation_krw == pytest.approx(142_000.0)
    assert len(adapter.fx_calls) == 3

    # 5. force_update=True: DB에 방금 캐싱된 1420.0이 있어도 프로바이더 우선 조회, 실패 시 DB 폴백
    adapter.set_exchange_rate(1460.0, "USD", "KRW")
    res_forced = await valuation.evaluate(
        as_of=target_date,
        allow_fx_fallback=True,
        force_update=True,
    )
    assert res_forced.exchange_rate == pytest.approx(1460.0)
    assert len(adapter.fx_calls) == 4

    adapter.raise_on_fx = True
    res_forced_fail = await valuation.evaluate(
        as_of=target_date,
        allow_fx_fallback=True,
        force_update=True,
    )
    assert res_forced_fail.exchange_rate == pytest.approx(1460.0)
    assert len(adapter.fx_calls) == 5

    # 6. force_update=True + allow_fx_fallback=False: 프로바이더 미호출, DB 환율 유지
    res_forced_no_fallback = await valuation.evaluate(
        as_of=target_date,
        allow_fx_fallback=False,
        force_update=True,
    )
    assert res_forced_no_fallback.exchange_rate == pytest.approx(1460.0)
    assert len(adapter.fx_calls) == 5

    # 7. as_of=None + force_update=True: 실시간 환율 조회 시 provider에 target_date=None 전달
    adapter.raise_on_fx = False
    adapter.set_exchange_rate(1475.0, "USD", "KRW")
    res_current_live = await valuation.evaluate(
        as_of=None,
        allow_fx_fallback=True,
        force_update=True,
    )
    assert res_current_live.exchange_rate == pytest.approx(1475.0)
    assert adapter.fx_calls[-1] == ("USD", "KRW", None)


def _seed_price_fallback_portfolio(db_session, *, include_future_and_neg_sentinel: bool = False):
    """시세 폴백 테스트용 계좌·자산·거래·과거 종가 데이터를 구성합니다."""
    today = datetime.date.today()
    user = User(name="Price Fallback Tester")
    db_session.add(user)
    db_session.flush()
    acc = Account(user_id=user.id, name="통합계좌", provider="키움", account_type="BROKERAGE", is_active=True)
    krw = Asset(ticker="KRW", name="원화", major_category="현금", sub_category="원화예수금", country="KR")
    samsung = Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR")
    aapl = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US")
    no_hist = Asset(ticker="TSLA", name="테슬라", major_category="주식", sub_category="알파(성장)", country="US")
    db_session.add_all([acc, krw, samsung, aapl, no_hist])
    db_session.flush()

    rows = [
        Transaction(
            account_id=acc.id, asset_id=krw.id, transaction_date=today - datetime.timedelta(days=5),
            type="DEPOSIT", quantity=1_000_000.0, price=1.0, total_amount=1_000_000.0, currency="KRW",
        ),
        Transaction(
            account_id=acc.id, asset_id=samsung.id, transaction_date=today - datetime.timedelta(days=5),
            type="BUY", quantity=10.0, price=70_000.0, total_amount=700_000.0, currency="KRW",
        ),
        Transaction(
            account_id=acc.id, asset_id=aapl.id, transaction_date=today - datetime.timedelta(days=5),
            type="BUY", quantity=2.0, price=200.0, total_amount=400.0, currency="USD",
        ),
        Transaction(
            account_id=acc.id, asset_id=no_hist.id, transaction_date=today - datetime.timedelta(days=5),
            type="BUY", quantity=1.0, price=100.0, total_amount=100.0, currency="USD",
        ),
        ExchangeRate(date=today, currency="USD", rate=1400.0),
        HistoricalPrice(ticker="AAPL", price_date=today - datetime.timedelta(days=3), close_price=245.0),
        HistoricalPrice(ticker="AAPL", price_date=today - datetime.timedelta(days=2), close_price=0.0),
        HistoricalPrice(ticker="005930", price_date=today - datetime.timedelta(days=2), close_price=75_000.0),
    ]
    if include_future_and_neg_sentinel:
        rows.extend([
            HistoricalPrice(ticker="AAPL", price_date=today - datetime.timedelta(days=1), close_price=-1.0),
            HistoricalPrice(ticker="AAPL", price_date=today + datetime.timedelta(days=1), close_price=999.0),
        ])
    db_session.add_all(rows)
    db_session.commit()


@pytest.mark.asyncio
async def test_evaluate_bulk_prices_fallback_to_last_valid_close_and_skip_cash(db_session):
    """현재가 부분 실패(0.0/누락) 시 직전 유효 종가로 폴백하고 현금 티커는 시세 조회에서 제외한다."""
    _seed_price_fallback_portfolio(db_session, include_future_and_neg_sentinel=True)

    adapter = _FxSpyFakeAdapter()
    adapter.set_current_price("005930", 82_000.0)
    adapter.set_current_price("AAPL", 0.0)
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)
    valuation = PortfolioValuation(db_session, provider=provider)

    # 장중 강제 갱신: 005930 성공(82,000), AAPL 0.0 실패 -> 245.0 폴백, TSLA 이력 없음 -> 0.0
    res_partial = await valuation.evaluate(is_current=True, force_update=True)
    called_tickers = {t for batch in adapter.current_price_calls for t in batch}
    assert "KRW" not in called_tickers
    assert "USD" not in called_tickers
    assert res_partial.by_ticker["005930"].price == pytest.approx(82_000.0)
    assert res_partial.by_ticker["AAPL"].price == pytest.approx(245.0)
    assert res_partial.by_ticker["AAPL"].valuation_krw == pytest.approx(2.0 * 245.0 * 1400.0)
    assert res_partial.by_ticker["TSLA"].price == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_evaluate_bulk_prices_exception_falls_back_to_last_valid_close(db_session):
    """일괄 현재가 조회가 예외를 발생시켜도 모든 비현금 종목이 직전 유효 종가로 폴백한다."""
    _seed_price_fallback_portfolio(db_session)

    adapter = _FxSpyFakeAdapter()
    adapter.raise_on_prices = True
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)
    valuation = PortfolioValuation(db_session, provider=provider)

    res_exc = await valuation.evaluate(is_current=True, force_update=True)
    assert res_exc.by_ticker["005930"].price == pytest.approx(75_000.0)
    assert res_exc.by_ticker["AAPL"].price == pytest.approx(245.0)
    assert res_exc.by_ticker["TSLA"].price == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_evaluate_historical_price_per_ticker_exception_preserves_other_tickers(db_session):
    """과거 기준일 시세 조회 중 일부 종목이 예외를 발생시켜도 다른 종목의 조회 결과는 유지된다."""
    target_date = datetime.date(2026, 6, 22)
    prior_date = datetime.date(2026, 6, 19)
    user = User(name="Partial Hist Tester")
    db_session.add(user)
    db_session.flush()
    acc = Account(user_id=user.id, name="통합계좌", provider="키움", account_type="BROKERAGE", is_active=True)
    samsung = Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR")
    aapl = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US")
    db_session.add_all([acc, samsung, aapl])
    db_session.flush()
    db_session.add_all([
        Transaction(
            account_id=acc.id, asset_id=samsung.id, transaction_date=prior_date,
            type="BUY", quantity=10.0, price=70_000.0, total_amount=700_000.0, currency="KRW",
        ),
        Transaction(
            account_id=acc.id, asset_id=aapl.id, transaction_date=prior_date,
            type="BUY", quantity=2.0, price=200.0, total_amount=400.0, currency="USD",
        ),
        ExchangeRate(date=target_date, currency="USD", rate=1400.0),
        HistoricalPrice(ticker="AAPL", price_date=prior_date, close_price=245.0),
    ])
    db_session.commit()

    class _PartialHistFailAdapter(_FxSpyFakeAdapter):
        async def get_historical_prices(self, ticker: str, start_date, end_date):
            if ticker == "AAPL":
                raise RuntimeError("AAPL history failed")
            return await super().get_historical_prices(ticker, start_date, end_date)

    adapter = _PartialHistFailAdapter()
    adapter.set_historical_prices("005930", [{"price_date": target_date, "close_price": 79_000.0}])
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)
    valuation = PortfolioValuation(db_session, provider=provider)

    result = await valuation.evaluate(as_of=target_date, is_current=False)
    assert result.by_ticker["005930"].price == pytest.approx(79_000.0)
    assert result.by_ticker["AAPL"].price == pytest.approx(245.0)


def test_evaluate_sync_resolves_db_fx_and_last_valid_close_when_omitted(
    db_session, fake_market_provider
):
    """evaluate_sync가 환율·시세 맵 생략 시 기준일 이하 DB 환율/기본값 및 직전 유효 종가로 평가한다."""
    acc_kr, acc_us, _ = _seed_multi_account_portfolio(db_session)
    today = datetime.date.today()
    valuation = PortfolioValuation(db_session, provider=fake_market_provider)

    # 1. 기준일 당일 DB 환율(1400.0)과 직전 유효 종가(005930=80,000, AAPL=250) 자동 해석
    result_today = valuation.evaluate_sync(as_of=today)
    assert result_today.exchange_rate == pytest.approx(1400.0)
    assert result_today.by_account[acc_kr.id].total_valuation_krw == pytest.approx(1_100_000.0)
    assert result_today.by_account[acc_us.id].total_valuation_krw == pytest.approx(1_540_000.0)
    assert result_today.total_valuation_krw == pytest.approx(2_640_000.0)

    # 2. DB 환율이 없는 과거 기준일(거래는 없지만 환율 폴백 확인) → 기본 환율 반환
    db_session.add(
        ExchangeRate(date=today + datetime.timedelta(days=5), currency="USD", rate=1600.0)
    )
    db_session.commit()
    result_past = valuation.evaluate_sync(
        as_of=today - datetime.timedelta(days=10),
        default_exchange_rate=1320.0,
    )
    assert result_past.exchange_rate == pytest.approx(1320.0)
    assert result_past.total_valuation_krw == pytest.approx(0.0)
