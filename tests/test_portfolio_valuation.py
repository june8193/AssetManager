import datetime
import pytest
from sqlalchemy import event

from src.backend.models import Account, Asset, ExchangeRate, HistoricalPrice, Transaction, User
from src.backend.services.ledger_engine import LedgerEngine
from src.backend.services.portfolio_valuation import PortfolioValuation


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
