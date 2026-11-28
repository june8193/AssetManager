# -*- coding: utf-8 -*-
"""백엔드 테스트용 선언적 도메인 시나리오 빌더 모듈입니다."""

import datetime
from typing import Sequence
from sqlalchemy.orm import Session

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
    User,
)

# 지출 도메인 기본 10개 카테고리 정의: (이름, HEX 색상, 기본 여부)
DEFAULT_EXPENSE_CATEGORIES: tuple[tuple[str, str, bool], ...] = (
    ("식비/카페", "#FF6B6B", True),
    ("쇼핑", "#4ECDC4", True),
    ("주거/통신", "#45B7D1", True),
    ("교통/차량", "#FFA07A", True),
    ("문화/여가", "#98D8C8", True),
    ("의료/건강", "#F7DC6F", True),
    ("금융/보험", "#BB8FCE", True),
    ("생활/기타", "#95A5A6", True),
    ("구독료", "#8B5CF6", True),
    ("모임회비", "#EC4899", True),
)

_DEFAULT_CASH_ASSETS: dict[str, tuple[str, str, str, str]] = {
    "KRW": ("원화예수금", "현금", "원화예수금", "KR"),
    "USD": ("달러예수금", "현금", "달러예수금", "US"),
}


def seed_expense_categories(
    db: Session,
    names: Sequence[str] | None = None,
) -> dict[str, ExpenseCategory]:
    """기본 지출 카테고리를 멱등하게 시드하고 이름별 매핑을 반환합니다.

    Args:
        db: SQLAlchemy 세션.
        names: 시드할 카테고리 이름 목록. 생략 시 10개 기본 카테고리 전체를 시드합니다.

    Returns:
        카테고리 이름을 키로 하는 ExpenseCategory 딕셔너리.
    """
    target_defs = DEFAULT_EXPENSE_CATEGORIES
    if names is not None:
        name_set = set(names)
        target_defs = tuple(item for item in DEFAULT_EXPENSE_CATEGORIES if item[0] in name_set)

    existing = {
        cat.name: cat
        for cat in db.query(ExpenseCategory).filter(
            ExpenseCategory.name.in_([item[0] for item in target_defs])
        ).all()
    }

    created = []
    for name, color, is_default in target_defs:
        if name not in existing:
            cat = ExpenseCategory(name=name, color=color, is_default=is_default)
            db.add(cat)
            existing[name] = cat
            created.append(cat)

    if created:
        db.commit()
        for cat in created:
            db.refresh(cat)

    return existing


class PortfolioScenarioBuilder:
    """포트폴리오(사용자·계좌·자산·환율·거래·스냅샷) 테스트 데이터를 선언적으로 조립하는 빌더입니다."""

    def __init__(self, db: Session) -> None:
        """빌더를 초기화합니다.

        Args:
            db: 테스트용 SQLAlchemy 세션.
        """
        self.db = db
        self.users: list[User] = []
        self.accounts: list[Account] = []
        self.assets: dict[str, Asset] = {}
        self.transactions: list[Transaction] = []
        self.snapshots: list[AccountSnapshot] = []

    def with_user(self, name: str = "테스트유저") -> User:
        """사용자를 생성하거나 기존 동일 이름 사용자를 반환합니다."""
        existing = self.db.query(User).filter_by(name=name).first()
        if existing is not None:
            return existing
        user = User(name=name)
        self.db.add(user)
        self.db.flush()
        self.users.append(user)
        return user

    def _ensure_default_user(self) -> User:
        """계좌 생성 시 기본 사용자가 없으면 자동 생성합니다."""
        if self.users:
            return self.users[0]
        return self.with_user()

    def with_account(
        self,
        name: str = "111-222",
        provider: str = "키움증권",
        alias: str | None = None,
        account_type: str = "BROKERAGE",
        is_active: bool = True,
        user: User | None = None,
    ) -> Account:
        """계좌를 생성합니다."""
        owner = user or self._ensure_default_user()
        account = Account(
            user_id=owner.id,
            name=name,
            provider=provider,
            alias=alias,
            account_type=account_type,
            is_active=is_active,
        )
        self.db.add(account)
        self.db.flush()
        self.accounts.append(account)
        return account

    def with_asset(
        self,
        ticker: str,
        name: str | None = None,
        major_category: str = "주식",
        sub_category: str = "코어(지수)",
        country: str = "KR",
    ) -> Asset:
        """자산을 멱등하게 생성하거나 기존 동일 티커 자산을 반환합니다."""
        existing = self.db.query(Asset).filter_by(ticker=ticker).first()
        if existing is not None:
            self.assets[ticker] = existing
            return existing
        asset = Asset(
            ticker=ticker,
            name=name or ticker,
            major_category=major_category,
            sub_category=sub_category,
            country=country,
        )
        self.db.add(asset)
        self.db.flush()
        self.assets[ticker] = asset
        return asset

    def with_cash_asset(self, currency: str = "KRW") -> Asset:
        """KRW/USD 기본 현금 자산을 멱등하게 생성합니다."""
        if currency not in _DEFAULT_CASH_ASSETS:
            raise ValueError(f"지원하지 않는 현금 통화입니다: {currency}")
        name, major, sub, country = _DEFAULT_CASH_ASSETS[currency]
        return self.with_asset(
            ticker=currency,
            name=name,
            major_category=major,
            sub_category=sub,
            country=country,
        )

    def with_exchange_rate(
        self,
        rate: float = 1350.0,
        rate_date: datetime.date | None = None,
        currency: str = "USD",
    ) -> ExchangeRate:
        """특정 일자의 환율을 멱등하게 등록/갱신합니다."""
        target_date = rate_date or datetime.date.today()
        existing = self.db.query(ExchangeRate).filter_by(date=target_date).first()
        if existing is not None:
            existing.rate = rate
            existing.currency = currency
            self.db.flush()
            return existing
        fx = ExchangeRate(date=target_date, currency=currency, rate=rate)
        self.db.add(fx)
        self.db.flush()
        return fx

    def with_historical_price(
        self,
        ticker: str,
        close_price: float,
        price_date: datetime.date | None = None,
    ) -> HistoricalPrice:
        """특정 일자의 종가 캐시를 멱등하게 등록/갱신합니다."""
        target_date = price_date or datetime.date.today()
        existing = (
            self.db.query(HistoricalPrice)
            .filter_by(ticker=ticker, price_date=target_date)
            .first()
        )
        if existing is not None:
            existing.close_price = close_price
            self.db.flush()
            return existing
        hp = HistoricalPrice(ticker=ticker, price_date=target_date, close_price=close_price)
        self.db.add(hp)
        self.db.flush()
        return hp

    def with_transaction(
        self,
        account: Account,
        asset: Asset,
        tx_type: str,
        transaction_date: datetime.date | None = None,
        quantity: float = 0.0,
        price: float = 0.0,
        total_amount: float | None = None,
        currency: str = "KRW",
        exchange_rate: float | None = None,
        target_asset: Asset | None = None,
        memo: str | None = None,
        source: str = "MANUAL",
        external_id: str | None = None,
    ) -> Transaction:
        """거래 내역을 생성합니다."""
        resolved_amount = total_amount if total_amount is not None else quantity * price
        tx = Transaction(
            account_id=account.id,
            asset_id=asset.id,
            target_asset_id=target_asset.id if target_asset is not None else None,
            transaction_date=transaction_date or datetime.date.today(),
            type=tx_type,
            quantity=quantity,
            price=price,
            total_amount=resolved_amount,
            currency=currency,
            exchange_rate=exchange_rate,
            memo=memo,
            source=source,
            external_id=external_id,
        )
        self.db.add(tx)
        self.db.flush()
        self.transactions.append(tx)
        return tx

    def with_snapshot(
        self,
        account: Account,
        snapshot_date: datetime.date | None = None,
        period_deposit: float = 0.0,
        total_valuation: float = 0.0,
        total_profit: float = 0.0,
    ) -> AccountSnapshot:
        """계좌 스냅샷을 생성합니다."""
        snap = AccountSnapshot(
            account_id=account.id,
            snapshot_date=snapshot_date or datetime.date.today(),
            period_deposit=period_deposit,
            total_valuation=total_valuation,
            total_profit=total_profit,
        )
        self.db.add(snap)
        self.db.flush()
        self.snapshots.append(snap)
        return snap

    def commit(self) -> "PortfolioScenarioBuilder":
        """현재까지 조립된 엔티티를 DB에 커밋합니다."""
        self.db.commit()
        return self


class ExpenseScenarioBuilder:
    """지출(10개 기본 카테고리·결제수단·분류 규칙·지출 내역) 테스트 데이터를 조립하는 빌더입니다."""

    def __init__(self, db: Session) -> None:
        """빌더를 초기화합니다.

        Args:
            db: 테스트용 SQLAlchemy 세션.
        """
        self.db = db
        self.categories: dict[str, ExpenseCategory] = {}
        self.payment_methods: list[PaymentMethod] = []
        self.rules: list[ExpenseRule] = []
        self.expenses: list[Expense] = []

    def with_default_categories(self, names: Sequence[str] | None = None) -> dict[str, ExpenseCategory]:
        """기본 지출 카테고리를 멱등하게 시드하고 빌더에 캐싱합니다."""
        seeded = seed_expense_categories(self.db, names=names)
        self.categories.update(seeded)
        return seeded

    def with_payment_method(
        self,
        owner: str = "장준",
        institution: str = "현대카드",
        alias: str | None = None,
        account_number: str | None = None,
        is_active: bool = True,
    ) -> PaymentMethod:
        """결제수단을 생성합니다."""
        pm = PaymentMethod(
            owner=owner,
            institution=institution,
            alias=alias if alias is not None else f"{owner} {institution}",
            account_number=account_number,
            is_active=is_active,
        )
        self.db.add(pm)
        self.db.flush()
        self.payment_methods.append(pm)
        return pm

    def _resolve_category(
        self,
        category: ExpenseCategory | None = None,
        category_name: str | None = None,
        *,
        required: bool = False,
    ) -> ExpenseCategory | None:
        """카테고리 객체 또는 이름으로 ExpenseCategory를 조회합니다."""
        if category is not None:
            return category
        if category_name is None:
            return None
        resolved = (
            self.categories.get(category_name)
            or self.db.query(ExpenseCategory).filter_by(name=category_name).first()
        )
        if required and resolved is None:
            raise ValueError(f"지출 카테고리를 찾을 수 없습니다: {category_name}")
        return resolved

    def with_rule(
        self,
        keyword: str,
        category_name: str | None = None,
        category: ExpenseCategory | None = None,
        is_excluded: bool = False,
    ) -> ExpenseRule:
        """지출 자동분류 규칙을 생성합니다."""
        resolved_cat = self._resolve_category(category=category, category_name=category_name, required=True)

        rule = ExpenseRule(
            keyword=keyword,
            category_id=resolved_cat.id if resolved_cat is not None else None,
            is_excluded=is_excluded,
        )
        self.db.add(rule)
        self.db.flush()
        self.rules.append(rule)
        return rule

    def with_expense(
        self,
        merchant: str,
        amount: float,
        transaction_date: datetime.datetime | None = None,
        payment_method: PaymentMethod | None = None,
        category: ExpenseCategory | None = None,
        category_name: str | None = None,
        owner: str | None = None,
        institution: str | None = None,
        is_excluded: bool = False,
        memo: str | None = None,
        source_file: str | None = None,
    ) -> Expense:
        """지출 내역을 생성합니다."""
        tx_dt = transaction_date or datetime.datetime(2026, 8, 1, 12, 0)
        resolved_cat = self._resolve_category(category=category, category_name=category_name)
        resolved_owner = owner or (payment_method.owner if payment_method is not None else "장준")
        resolved_inst = institution or (payment_method.institution if payment_method is not None else "현대카드")

        expense = Expense(
            transaction_date=tx_dt,
            year_month=tx_dt.strftime("%Y-%m"),
            merchant=merchant,
            amount=amount,
            payment_method_id=payment_method.id if payment_method is not None else None,
            owner=resolved_owner,
            institution=resolved_inst,
            category_id=resolved_cat.id if resolved_cat is not None else None,
            is_excluded=is_excluded,
            memo=memo,
            source_file=source_file,
        )
        self.db.add(expense)
        self.db.flush()
        self.expenses.append(expense)
        return expense

    def commit(self) -> "ExpenseScenarioBuilder":
        """현재까지 조립된 엔티티를 DB에 커밋합니다."""
        self.db.commit()
        return self
