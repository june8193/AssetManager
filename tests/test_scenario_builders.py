# -*- coding: utf-8 -*-
"""도메인 시나리오 빌더 및 conftest 단일 하네스 픽스처 검증 테스트."""

import datetime

from src.backend.models import (
    Account,
    AccountSnapshot,
    Asset,
    ExchangeRate,
    Expense,
    ExpenseCategory,
    ExpenseRule,
    HistoricalPrice,
    PaymentMethod,
    Transaction,
)
from tests.builders import DEFAULT_EXPENSE_CATEGORIES


def test_portfolio_builder_assembles_full_scenario(db_session, portfolio_builder):
    """PortfolioScenarioBuilder가 사용자·계좌·자산·환율·종가·거래·스냅샷을 선언적으로 조립하는지 검증합니다."""
    tx_date = datetime.date(2026, 6, 20)
    snap_date = datetime.date(2026, 6, 30)

    user = portfolio_builder.with_user("홍길동")
    acc = portfolio_builder.with_account(name="111-222", provider="키움증권", alias="위탁")
    krw = portfolio_builder.with_cash_asset("KRW")
    aapl = portfolio_builder.with_asset(
        ticker="AAPL",
        name="애플",
        major_category="주식",
        sub_category="코어(지수)",
        country="US",
    )
    portfolio_builder.with_exchange_rate(1350.0, rate_date=tx_date)
    portfolio_builder.with_historical_price("AAPL", 180.0, price_date=tx_date)
    portfolio_builder.with_transaction(
        account=acc,
        asset=krw,
        tx_type="DEPOSIT",
        transaction_date=tx_date,
        total_amount=5_000_000.0,
        currency="KRW",
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=aapl,
        tx_type="BUY",
        transaction_date=tx_date,
        quantity=10.0,
        price=180.0,
        currency="USD",
        exchange_rate=1350.0,
    )
    portfolio_builder.with_snapshot(
        account=acc,
        snapshot_date=snap_date,
        period_deposit=5_000_000.0,
        total_valuation=5_100_000.0,
        total_profit=100_000.0,
    )
    portfolio_builder.commit()

    assert db_session.query(Account).filter_by(user_id=user.id).count() == 1
    assert db_session.query(Asset).count() == 2
    assert db_session.query(ExchangeRate).filter_by(date=tx_date).one().rate == 1350.0
    assert db_session.query(HistoricalPrice).filter_by(ticker="AAPL").one().close_price == 180.0
    assert db_session.query(Transaction).filter_by(account_id=acc.id).count() == 2
    assert db_session.query(AccountSnapshot).filter_by(account_id=acc.id, snapshot_date=snap_date).one().total_profit == 100_000.0


def test_expense_builder_seeds_10_default_categories_idempotently(db_session, expense_builder):
    """ExpenseScenarioBuilder가 10개 기본 지출 카테고리를 멱등하게 시드하고 결제수단·규칙·지출을 조립하는지 검증합니다."""
    categories = expense_builder.with_default_categories()
    # 중복 호출 시에도 10개만 유지되어야 한다
    categories_again = expense_builder.with_default_categories()

    assert len(DEFAULT_EXPENSE_CATEGORIES) == 10
    assert len(categories) == 10
    assert set(categories.keys()) == set(categories_again.keys())
    assert db_session.query(ExpenseCategory).count() == 10

    pm = expense_builder.with_payment_method(owner="장준", institution="현대카드", account_number="1002")
    rule = expense_builder.with_rule(keyword="스타벅스", category_name="식비/카페")
    exp = expense_builder.with_expense(
        merchant="스타벅스 강남점",
        amount=6500.0,
        transaction_date=datetime.datetime(2026, 8, 10, 12, 30),
        payment_method=pm,
        category=categories["식비/카페"],
    )
    expense_builder.commit()

    assert db_session.query(PaymentMethod).filter_by(id=pm.id).one().alias == "장준 현대카드"
    assert db_session.query(ExpenseRule).filter_by(id=rule.id).one().category_id == categories["식비/카페"].id
    saved_exp = db_session.query(Expense).filter_by(id=exp.id).one()
    assert saved_exp.year_month == "2026-08"
    assert saved_exp.owner == "장준"


def test_seeded_expense_categories_fixture_works_with_client(client, seeded_expense_categories):
    """seeded_expense_categories 픽스처와 단일 client 픽스처가 API 계층까지 연동되는지 검증합니다."""
    assert len(seeded_expense_categories) == 10

    response = client.get("/api/expenses/categories")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 10
    assert {item["name"] for item in data} == {name for name, _, _ in DEFAULT_EXPENSE_CATEGORIES}
