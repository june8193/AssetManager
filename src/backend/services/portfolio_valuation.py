"""일괄 원화/외화 포지션 평가 모듈(PortfolioValuation).

LedgerEngine의 계좌별 일괄 포지션 조회(get_positions_by_account)와 MarketDataProvider의
시세·환율 조회를 단일 파이프라인으로 결합하여 계좌별·티커별·카테고리별 평가액을 산출합니다.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from src.backend.market import MarketDataProvider, create_default_market_provider
from src.backend.models import Account, Asset
from src.backend.services.ledger_engine import LedgerEngine, LedgerState

DEFAULT_USD_KRW_RATE = 1350.0
QTY_EPSILON = 1e-6


@dataclass
class EvaluatedPosition:
    """개별 계좌-자산 포지션의 원화/외화 평가 결과."""

    account_id: int
    account_name: str
    account_provider: str
    account_alias: Optional[str]
    ticker: str
    name: str
    major_category: str
    sub_category: str
    country: str
    is_cash: bool
    quantity: float
    price: float
    valuation: float
    valuation_krw: float


@dataclass
class TickerValuation:
    """티커 단위로 합산된 포지션 평가 결과."""

    ticker: str
    name: str
    major_category: str
    sub_category: str
    country: str
    is_cash: bool
    quantity: float
    price: float
    valuation: float
    valuation_krw: float
    accounts: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class AccountValuation:
    """계좌 단위로 집계된 평가 결과."""

    account_id: int
    account_name: str
    provider: str
    alias: Optional[str]
    cash_krw: float
    cash_usd: float
    cash_valuation_krw: float
    non_cash_valuation_krw: float
    total_valuation_krw: float
    positions: List[EvaluatedPosition] = field(default_factory=list)


@dataclass
class CategoryValuation:
    """대분류/중분류 카테고리별 원화 평가액 집계."""

    category: str
    value_krw: float = 0.0
    sub_categories: Dict[str, float] = field(default_factory=dict)


@dataclass
class PortfolioValuationResult:
    """일괄 포트폴리오 평가 결과."""

    as_of: datetime.date
    exchange_rate: float
    total_valuation_krw: float
    cash_balances: Dict[str, float]
    positions: List[EvaluatedPosition]
    by_account: Dict[int, AccountValuation]
    by_ticker: Dict[str, TickerValuation]
    by_category: Dict[str, CategoryValuation]


class PortfolioValuation:
    """계좌별·티커별·카테고리별 원화/외화 포지션 평가를 일괄 수행하는 Deep 모듈."""

    def __init__(self, db: Session, provider: Optional[MarketDataProvider] = None):
        """PortfolioValuation 인스턴스를 초기화합니다.

        Args:
            db (Session): SQLAlchemy 데이터베이스 세션
            provider (Optional[MarketDataProvider]): 마켓 데이터 프로바이더 (생략 시 기본 생성)
        """
        self.db = db
        self.provider = provider or create_default_market_provider(db)

    @staticmethod
    def is_usd_asset(asset: Asset) -> bool:
        """자산이 USD 환산 대상(미국 상장 또는 USD 현금)인지 판별합니다."""
        return asset.country == "US" or asset.ticker == "USD"

    def _load_accounts_states_and_assets(
        self,
        as_of: Optional[datetime.date],
        account_id: Optional[int],
    ) -> tuple[List[Account], Dict[int, LedgerState], Dict[str, Asset]]:
        """대상 계좌 목록, 계좌별 원장 상태, 자산 마스터 맵을 일괄 조회합니다."""
        if account_id is not None:
            accounts = self.db.query(Account).filter(Account.id == account_id).all()
        else:
            accounts = self.db.query(Account).filter(Account.is_active == True).all()

        account_ids = [acc.id for acc in accounts]
        states_by_account = LedgerEngine.get_positions_by_account(
            self.db,
            account_ids=account_ids,
            as_of=as_of,
        )
        all_assets = self.db.query(Asset).all()
        asset_by_ticker = {asset.ticker: asset for asset in all_assets}
        return accounts, states_by_account, asset_by_ticker

    @classmethod
    def build_result_from_states(
        cls,
        accounts: List[Account],
        states_by_account: Dict[int, LedgerState],
        asset_by_ticker: Dict[str, Asset],
        as_of: datetime.date,
        exchange_rate: float,
        price_map: Dict[str, float],
        include_cash: bool = True,
        require_cash_asset: bool = False,
    ) -> PortfolioValuationResult:
        """조회된 원장 상태와 시세·환율 맵으로부터 계좌별·티커별·카테고리별 평가 결과를 조립합니다."""
        krw_asset = asset_by_ticker.get("KRW")
        usd_asset = asset_by_ticker.get("USD")

        positions: List[EvaluatedPosition] = []
        by_account: Dict[int, AccountValuation] = {}
        by_ticker: Dict[str, TickerValuation] = {}
        by_category: Dict[str, CategoryValuation] = {}

        total_cash_krw = 0.0
        total_cash_usd = 0.0
        total_valuation_krw = 0.0

        def _record_position(acc: Account, asset: Asset, qty: float, price: float, is_cash: bool) -> EvaluatedPosition:
            valuation = qty * price
            valuation_krw = valuation * exchange_rate if cls.is_usd_asset(asset) else valuation
            major_cat = asset.major_category or ("현금" if is_cash else "기타")
            sub_cat = asset.sub_category or ""

            pos = EvaluatedPosition(
                account_id=acc.id,
                account_name=acc.name,
                account_provider=acc.provider,
                account_alias=acc.alias,
                ticker=asset.ticker,
                name=asset.name,
                major_category=major_cat,
                sub_category=sub_cat,
                country=asset.country or ("US" if is_cash and asset.ticker == "USD" else "KR"),
                is_cash=is_cash,
                quantity=qty,
                price=price,
                valuation=valuation,
                valuation_krw=valuation_krw,
            )
            positions.append(pos)

            acc_entry = {
                "account_id": acc.id,
                "account_name": acc.name,
                "provider": acc.provider,
                "alias": acc.alias,
                "quantity": qty,
                "valuation_krw": valuation_krw,
            }
            if asset.ticker not in by_ticker:
                by_ticker[asset.ticker] = TickerValuation(
                    ticker=asset.ticker,
                    name=asset.name,
                    major_category=major_cat,
                    sub_category=sub_cat,
                    country=pos.country,
                    is_cash=is_cash,
                    quantity=qty,
                    price=price,
                    valuation=valuation,
                    valuation_krw=valuation_krw,
                    accounts=[acc_entry],
                )
            else:
                tv = by_ticker[asset.ticker]
                tv.quantity += qty
                tv.valuation += valuation
                tv.valuation_krw += valuation_krw
                tv.accounts.append(acc_entry)

            if major_cat not in by_category:
                by_category[major_cat] = CategoryValuation(category=major_cat)
            cat_val = by_category[major_cat]
            cat_val.value_krw += valuation_krw
            cat_val.sub_categories[sub_cat] = cat_val.sub_categories.get(sub_cat, 0.0) + valuation_krw

            return pos

        for acc in accounts:
            state = states_by_account.get(acc.id, LedgerState())
            acc_positions: List[EvaluatedPosition] = []
            acc_non_cash_krw = 0.0
            acc_cash_krw = float(state.cash_krw)
            acc_cash_usd = float(state.cash_usd)
            total_cash_krw += acc_cash_krw
            total_cash_usd += acc_cash_usd

            acc_cash_val_krw = 0.0
            if include_cash:
                if abs(acc_cash_krw) > QTY_EPSILON and krw_asset is not None:
                    pos = _record_position(acc, krw_asset, acc_cash_krw, 1.0, is_cash=True)
                    acc_positions.append(pos)
                    acc_cash_val_krw += pos.valuation_krw
                elif abs(acc_cash_krw) > QTY_EPSILON and not require_cash_asset:
                    acc_cash_val_krw += acc_cash_krw

                if abs(acc_cash_usd) > QTY_EPSILON and usd_asset is not None:
                    pos = _record_position(acc, usd_asset, acc_cash_usd, 1.0, is_cash=True)
                    acc_positions.append(pos)
                    acc_cash_val_krw += pos.valuation_krw
                elif abs(acc_cash_usd) > QTY_EPSILON and not require_cash_asset:
                    acc_cash_val_krw += acc_cash_usd * exchange_rate

            for ticker, qty in state.holdings.items():
                if qty <= QTY_EPSILON:
                    continue
                asset = asset_by_ticker.get(ticker)
                if asset is None:
                    continue
                price = float(price_map.get(ticker, 0.0))
                pos = _record_position(acc, asset, float(qty), price, is_cash=False)
                acc_positions.append(pos)
                acc_non_cash_krw += pos.valuation_krw

            acc_total_krw = acc_cash_val_krw + acc_non_cash_krw
            total_valuation_krw += acc_total_krw

            by_account[acc.id] = AccountValuation(
                account_id=acc.id,
                account_name=acc.name,
                provider=acc.provider,
                alias=acc.alias,
                cash_krw=acc_cash_krw,
                cash_usd=acc_cash_usd,
                cash_valuation_krw=acc_cash_val_krw,
                non_cash_valuation_krw=acc_non_cash_krw,
                total_valuation_krw=acc_total_krw,
                positions=acc_positions,
            )

        return PortfolioValuationResult(
            as_of=as_of,
            exchange_rate=exchange_rate,
            total_valuation_krw=total_valuation_krw,
            cash_balances={"KRW": total_cash_krw, "USD": total_cash_usd},
            positions=positions,
            by_account=by_account,
            by_ticker=by_ticker,
            by_category=by_category,
        )

    def evaluate_sync(
        self,
        as_of: Optional[datetime.date] = None,
        account_id: Optional[int] = None,
        exchange_rate: float = DEFAULT_USD_KRW_RATE,
        price_map: Optional[Dict[str, float]] = None,
        include_cash: bool = True,
        require_cash_asset: bool = False,
    ) -> PortfolioValuationResult:
        """사전 조회된 환율과 시세 맵을 사용해 동기 방식으로 포지션을 일괄 평가합니다."""
        effective_date = as_of or datetime.date.today()
        accounts, states_by_account, asset_by_ticker = self._load_accounts_states_and_assets(
            as_of=as_of,
            account_id=account_id,
        )
        return self.build_result_from_states(
            accounts=accounts,
            states_by_account=states_by_account,
            asset_by_ticker=asset_by_ticker,
            as_of=effective_date,
            exchange_rate=float(exchange_rate),
            price_map=price_map or {},
            include_cash=include_cash,
            require_cash_asset=require_cash_asset,
        )

    async def evaluate(
        self,
        as_of: Optional[datetime.date] = None,
        account_id: Optional[int] = None,
        exchange_rate: Optional[float] = None,
        price_map: Optional[Dict[str, float]] = None,
        force_update: bool = False,
        include_cash: bool = True,
        is_current: Optional[bool] = None,
        require_cash_asset: bool = False,
        price_fetcher: Optional[Callable[[List[str]], Awaitable[Dict[str, float]]]] = None,
    ) -> PortfolioValuationResult:
        """원장 포지션·시세·환율을 일괄 조회하여 계좌별·티커별·카테고리별 평가액을 산출합니다.

        Args:
            as_of (Optional[datetime.date]): 평가 기준일 (None이면 현재 시점)
            account_id (Optional[int]): 특정 계좌 ID (None이면 활성 계좌 전체)
            exchange_rate (Optional[float]): 명시적 USD/KRW 환율 (생략 시 provider로 조회)
            price_map (Optional[Dict[str, float]]): 명시적 티커->가격 맵 (생략 시 provider로 일괄 조회)
            force_update (bool): 시세 강제 갱신 여부
            include_cash (bool): 현금 자산 포함 여부
            is_current (Optional[bool]): 현재가 조회 모드 강제 여부 (기본값: as_of is None)
            require_cash_asset (bool): Asset 마스터에 현금(KRW/USD)이 등록된 경우에만 현금을 평가에 포함할지 여부
            price_fetcher (Optional[Callable[[List[str]], Awaitable[Dict[str, float]]]]): 사용자 정의 비동기 시세 조회기

        Returns:
            PortfolioValuationResult: 통합 포트폴리오 평가 결과
        """
        effective_date = as_of or datetime.date.today()
        use_current_price = (as_of is None) if is_current is None else is_current

        accounts, states_by_account, asset_by_ticker = self._load_accounts_states_and_assets(
            as_of=as_of,
            account_id=account_id,
        )

        resolved_rate = exchange_rate
        if resolved_rate is None:
            resolved_rate = await self.provider.get_effective_exchange_rate(
                sell_currency="USD",
                buy_currency="KRW",
                target_date=None if use_current_price else effective_date,
                default_rate=DEFAULT_USD_KRW_RATE,
                force_update=force_update,
            )

        resolved_prices = price_map
        if resolved_prices is None:
            holding_tickers = sorted({
                ticker
                for state in states_by_account.values()
                for ticker, qty in state.holdings.items()
                if qty > QTY_EPSILON and ticker in asset_by_ticker
            })
            if holding_tickers:
                if price_fetcher is not None:
                    resolved_prices = await price_fetcher(holding_tickers)
                else:
                    country_map = {
                        t: asset_by_ticker[t].country
                        for t in holding_tickers
                        if asset_by_ticker[t].country
                    }
                    resolved_prices = await self.provider.get_prices_on_date_bulk(
                        tickers=holding_tickers,
                        target_date=None if use_current_price else effective_date,
                        country_map=country_map,
                        force_update=force_update,
                    )
            else:
                resolved_prices = {}

        return self.build_result_from_states(
            accounts=accounts,
            states_by_account=states_by_account,
            asset_by_ticker=asset_by_ticker,
            as_of=effective_date,
            exchange_rate=float(resolved_rate),
            price_map=resolved_prices,
            include_cash=include_cash,
            require_cash_asset=require_cash_asset,
        )
