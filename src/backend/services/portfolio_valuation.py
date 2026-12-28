"""일괄 원화/외화 포지션 평가 모듈(PortfolioValuation).

LedgerEngine의 계좌별 일괄 포지션 조회(get_positions_by_account)와 MarketDataProvider의
시세·환율 조회를 단일 파이프라인으로 결합하여 계좌별·티커별·카테고리별 평가액을 산출합니다.
"""

from __future__ import annotations

import datetime
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from src.backend.market import MarketDataProvider, create_default_market_provider
from src.backend.models import Account, Asset, ExchangeRate, HistoricalPrice
from src.backend.services.ledger_engine import LedgerEngine, LedgerState

logger = logging.getLogger(__name__)

DEFAULT_USD_KRW_RATE = 1350.0
DEFAULT_FX_CURRENCY = "USD"
CASH_CATEGORY = "현금"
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
class ExchangeRateInfo:
    """해석된 USD/KRW 환율과 출처 메타데이터."""

    rate: float
    date: datetime.date
    created_at: datetime.datetime
    currency: str = DEFAULT_FX_CURRENCY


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
    exchange_rate_info: Optional[ExchangeRateInfo] = None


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
        return asset.country == "US" or asset.ticker == DEFAULT_FX_CURRENCY

    @staticmethod
    def _is_cash_asset(asset: Asset) -> bool:
        """자산이 현금(KRW/USD 또는 대분류 '현금')인지 판별합니다."""
        return asset.major_category == CASH_CATEGORY or MarketDataProvider.is_cash_ticker(asset.ticker)

    @classmethod
    def _collect_non_cash_holding_tickers(
        cls,
        states_by_account: Dict[int, LedgerState],
        asset_by_ticker: Dict[str, Asset],
    ) -> List[str]:
        """원장 보유 수량이 양수인 비현금 종목 티커를 중복 없이 정렬해 반환합니다.

        Args:
            states_by_account (Dict[int, LedgerState]): 계좌별 원장 상태 맵
            asset_by_ticker (Dict[str, Asset]): 티커별 자산 마스터 맵

        Returns:
            List[str]: 정렬된 비현금 보유 티커 목록
        """
        return sorted({
            ticker
            for state in states_by_account.values()
            for ticker, qty in state.holdings.items()
            if qty > QTY_EPSILON
            and ticker in asset_by_ticker
            and not cls._is_cash_asset(asset_by_ticker[ticker])
        })

    def _load_last_known_prices(
        self,
        tickers: List[str],
        as_of: datetime.date,
    ) -> Dict[str, float]:
        """기준일 이하(price_date <= as_of)의 종목별 직전 유효 종가(close_price > 0)를 일괄 조회합니다.

        Args:
            tickers (List[str]): 조회 대상 티커 목록
            as_of (datetime.date): 조회 기준일

        Returns:
            Dict[str, float]: 종목별 직전 유효 종가 매핑 (이력 부재 종목은 제외)
        """
        if not tickers:
            return {}

        latest_dates_subq = (
            self.db.query(
                HistoricalPrice.ticker.label("ticker"),
                func.max(HistoricalPrice.price_date).label("max_date"),
            )
            .filter(
                HistoricalPrice.ticker.in_(tickers),
                HistoricalPrice.price_date <= as_of,
                HistoricalPrice.close_price > 0.0,
            )
            .group_by(HistoricalPrice.ticker)
            .subquery()
        )
        rows = (
            self.db.query(HistoricalPrice.ticker, HistoricalPrice.close_price)
            .join(
                latest_dates_subq,
                and_(
                    HistoricalPrice.ticker == latest_dates_subq.c.ticker,
                    HistoricalPrice.price_date == latest_dates_subq.c.max_date,
                ),
            )
            .all()
        )
        return {ticker: float(close_price) for ticker, close_price in rows}

    async def _resolve_holding_prices(
        self,
        holding_tickers: List[str],
        asset_by_ticker: Dict[str, Asset],
        effective_date: datetime.date,
        use_current_price: bool,
        force_update: bool,
        price_fetcher: Optional[Callable[[List[str]], Awaitable[Dict[str, float]]]],
    ) -> Dict[str, float]:
        """비현금 보유 종목 시세를 일괄 조회하고 실패·누락 종목은 직전 유효 종가로 폴백합니다.

        Args:
            holding_tickers (List[str]): 조회 대상 비현금 보유 티커 목록
            asset_by_ticker (Dict[str, Asset]): 티커별 자산 마스터 맵
            effective_date (datetime.date): 평가 기준일
            use_current_price (bool): 현재가 일괄 조회 모드 여부
            force_update (bool): 시세 강제 갱신 여부
            price_fetcher (Optional[Callable[[List[str]], Awaitable[Dict[str, float]]]]): 사용자 정의 비동기 시세 조회기

        Returns:
            Dict[str, float]: 티커별 해석 완료 시세 맵 (실패·이력 부재 시 0.0)
        """
        if not holding_tickers:
            return {}

        country_map = {
            t: asset_by_ticker[t].country
            for t in holding_tickers
            if asset_by_ticker[t].country
        }
        fetched: Dict[str, float] = {}
        is_today_or_future = effective_date >= datetime.date.today()
        if price_fetcher is not None or use_current_price or is_today_or_future:
            try:
                if price_fetcher is not None:
                    raw_fetched = await price_fetcher(holding_tickers)
                else:
                    raw_fetched = await self.provider.get_prices_on_date_bulk(
                        tickers=holding_tickers,
                        target_date=None if use_current_price else effective_date,
                        country_map=country_map,
                        force_update=force_update,
                    )
                fetched = dict(raw_fetched or {})
            except Exception as exc:
                logger.warning(
                    "보유 종목 일괄 시세 조회 실패, DB 직전 유효 종가로 폴백합니다 (tickers=%s): %s",
                    holding_tickers,
                    exc,
                )
        else:
            for ticker in holding_tickers:
                try:
                    fetched[ticker] = await self.provider.get_historical_price_on_date(
                        ticker=ticker,
                        target_date=effective_date,
                        country=country_map.get(ticker),
                        fill_missing=True,
                    )
                except Exception as exc:
                    logger.warning(
                        "과거 시세 조회 실패(%s, %s), DB 직전 유효 종가로 폴백합니다: %s",
                        ticker,
                        effective_date,
                        exc,
                    )

        resolved: Dict[str, float] = {}
        missing_tickers: List[str] = []
        for ticker in holding_tickers:
            price = float(fetched.get(ticker) or 0.0)
            if price > 0.0:
                resolved[ticker] = price
            else:
                missing_tickers.append(ticker)

        if missing_tickers:
            fallback_map = self._load_last_known_prices(missing_tickers, effective_date)
            for ticker in missing_tickers:
                resolved[ticker] = float(fallback_map.get(ticker, 0.0))

        return resolved

    def _query_db_exchange_rate_row(self, target_date: datetime.date) -> Optional[ExchangeRate]:
        """기준일 이하(date <= target_date)의 가장 최근 유효 USD/KRW 환율 레코드를 DB에서 조회합니다.

        Args:
            target_date (datetime.date): 조회 기준일

        Returns:
            Optional[ExchangeRate]: 유효 환율 레코드 또는 미존재 시 None
        """
        return (
            self.db.query(ExchangeRate)
            .filter(
                ExchangeRate.currency == DEFAULT_FX_CURRENCY,
                ExchangeRate.date <= target_date,
                ExchangeRate.rate > 0.0,
            )
            .order_by(ExchangeRate.date.desc(), ExchangeRate.id.desc())
            .first()
        )

    def _query_db_exchange_rate(self, target_date: datetime.date) -> Optional[float]:
        """기준일 이하(date <= target_date)의 가장 최근 유효 USD/KRW 환율을 DB에서 조회합니다.

        Args:
            target_date (datetime.date): 조회 기준일

        Returns:
            Optional[float]: 유효 환율 또는 미존재 시 None
        """
        row = self._query_db_exchange_rate_row(target_date)
        return float(row.rate) if row else None

    @staticmethod
    def _exchange_rate_info_from_row(row: ExchangeRate) -> ExchangeRateInfo:
        """DB ExchangeRate 레코드를 ExchangeRateInfo 메타데이터로 변환합니다."""
        return ExchangeRateInfo(
            rate=float(row.rate),
            date=row.date,
            created_at=row.created_at or datetime.datetime.now(),
            currency=row.currency,
        )

    async def _resolve_exchange_rate_info(
        self,
        target_date: datetime.date,
        use_current_price: bool,
        allow_fx_fallback: bool,
        default_exchange_rate: float,
        force_update: bool,
    ) -> ExchangeRateInfo:
        """기준일 USD/KRW 환율과 출처 메타데이터를 DB 우선 → 프로바이더 → 기본값 순으로 해석합니다.

        Args:
            target_date (datetime.date): 평가 기준일
            use_current_price (bool): 현재 시점(실시간 환율 조회) 여부
            allow_fx_fallback (bool): 실시간 프로바이더 폴백 허용 여부
            default_exchange_rate (float): 모든 조회 실패 시 사용할 기본 환율
            force_update (bool): 캐시 무시 및 프로바이더 우선 조회 여부

        Returns:
            ExchangeRateInfo: 해석된 환율과 출처 메타데이터
        """
        if not force_update:
            db_row = self._query_db_exchange_rate_row(target_date)
            if db_row is not None:
                return self._exchange_rate_info_from_row(db_row)

        if allow_fx_fallback:
            provider_target_date = None if use_current_price else target_date
            try:
                fetched = await self.provider.get_exchange_rate(
                    sell_currency=DEFAULT_FX_CURRENCY,
                    buy_currency="KRW",
                    target_date=provider_target_date,
                    force_update=force_update,
                )
                if fetched is not None and fetched > 0.0:
                    return ExchangeRateInfo(
                        rate=float(fetched),
                        date=target_date,
                        created_at=datetime.datetime.now(),
                        currency=DEFAULT_FX_CURRENCY,
                    )
            except Exception as exc:
                logger.warning(
                    "기준일(%s) USD/KRW 환율 조회 실패, DB/기본값(%s)으로 폴백합니다: %s",
                    target_date,
                    default_exchange_rate,
                    exc,
                )

        if force_update:
            db_row = self._query_db_exchange_rate_row(target_date)
            if db_row is not None:
                return self._exchange_rate_info_from_row(db_row)

        return ExchangeRateInfo(
            rate=float(default_exchange_rate),
            date=target_date,
            created_at=datetime.datetime.now(),
            currency=DEFAULT_FX_CURRENCY,
        )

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
        exchange_rate_info: Optional[ExchangeRateInfo] = None,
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
            exchange_rate_info=exchange_rate_info,
        )

    def resolve_exchange_rate_sync(
        self,
        target_date: datetime.date,
        default_exchange_rate: float = DEFAULT_USD_KRW_RATE,
    ) -> float:
        """기준일 이하 DB 유효 USD/KRW 환율을 동기 조회하고 없으면 기본 환율을 반환합니다.

        Args:
            target_date (datetime.date): 조회 기준일
            default_exchange_rate (float): 유효 DB 환율 부재 시 반환할 기본 환율

        Returns:
            float: 해석된 USD/KRW 환율
        """
        db_rate = self._query_db_exchange_rate(target_date)
        return db_rate if db_rate is not None else float(default_exchange_rate)

    def evaluate_sync(
        self,
        as_of: Optional[datetime.date] = None,
        account_id: Optional[int] = None,
        exchange_rate: Optional[float] = None,
        price_map: Optional[Dict[str, float]] = None,
        include_cash: bool = True,
        require_cash_asset: bool = False,
        default_exchange_rate: float = DEFAULT_USD_KRW_RATE,
    ) -> PortfolioValuationResult:
        """환율(명시값 또는 기준일 이하 DB→기본값)과 시세(명시값 또는 직전 유효 종가)로 동기 평가를 수행합니다."""
        effective_date = as_of or datetime.date.today()
        accounts, states_by_account, asset_by_ticker = self._load_accounts_states_and_assets(
            as_of=as_of,
            account_id=account_id,
        )
        resolved_rate = (
            float(exchange_rate)
            if exchange_rate is not None
            else self.resolve_exchange_rate_sync(effective_date, default_exchange_rate)
        )

        if price_map is None:
            holding_tickers = self._collect_non_cash_holding_tickers(
                states_by_account,
                asset_by_ticker,
            )
            resolved_prices = self._load_last_known_prices(holding_tickers, effective_date)
        else:
            resolved_prices = price_map

        return self.build_result_from_states(
            accounts=accounts,
            states_by_account=states_by_account,
            asset_by_ticker=asset_by_ticker,
            as_of=effective_date,
            exchange_rate=resolved_rate,
            price_map=resolved_prices,
            include_cash=include_cash,
            require_cash_asset=require_cash_asset,
        )

    async def evaluate_states(
        self,
        accounts: List[Account],
        states_by_account: Dict[int, LedgerState],
        asset_by_ticker: Dict[str, Asset],
        as_of: Optional[datetime.date] = None,
        exchange_rate: Optional[float] = None,
        price_map: Optional[Dict[str, float]] = None,
        force_update: bool = False,
        include_cash: bool = True,
        is_current: Optional[bool] = None,
        require_cash_asset: bool = False,
        price_fetcher: Optional[Callable[[List[str]], Awaitable[Dict[str, float]]]] = None,
        allow_fx_fallback: bool = True,
        default_exchange_rate: float = DEFAULT_USD_KRW_RATE,
    ) -> PortfolioValuationResult:
        """이미 산출된 원장 상태에 대해 환율·시세 해석(종가 폴백 포함)과 평가를 수행합니다.

        Args:
            accounts (List[Account]): 평가 대상 계좌 목록
            states_by_account (Dict[int, LedgerState]): 계좌별 원장 상태(또는 시뮬레이션 상태)
            asset_by_ticker (Dict[str, Asset]): 티커별 자산 마스터 맵
            as_of (Optional[datetime.date]): 평가 기준일 (None이면 현재 시점)
            exchange_rate (Optional[float]): 명시적 USD/KRW 환율 (생략 시 기준일 DB 우선→선택적 프로바이더→기본값)
            price_map (Optional[Dict[str, float]]): 명시적 티커->가격 맵 (생략 시 일괄 조회 및 종가 폴백)
            force_update (bool): 시세·환율 강제 갱신 여부
            include_cash (bool): 현금 자산 포함 여부
            is_current (Optional[bool]): 현재가 조회 모드 강제 여부 (기본값: as_of is None)
            require_cash_asset (bool): Asset 마스터에 현금(KRW/USD)이 등록된 경우에만 현금을 평가에 포함할지 여부
            price_fetcher (Optional[Callable[[List[str]], Awaitable[Dict[str, float]]]]): 사용자 정의 비동기 시세 조회기
            allow_fx_fallback (bool): DB 환율 부재 시 실시간 프로바이더 폴백 허용 여부 (기본값: True)
            default_exchange_rate (float): DB 및 프로바이더 환율 조회 실패 시 사용할 기본 USD/KRW 환율

        Returns:
            PortfolioValuationResult: 통합 포트폴리오 평가 결과
        """
        effective_date = as_of or datetime.date.today()
        use_current_price = (as_of is None) if is_current is None else is_current

        if exchange_rate is None:
            resolved_rate_info = await self._resolve_exchange_rate_info(
                target_date=effective_date,
                use_current_price=use_current_price,
                allow_fx_fallback=allow_fx_fallback,
                default_exchange_rate=default_exchange_rate,
                force_update=force_update,
            )
            resolved_rate = resolved_rate_info.rate
        else:
            resolved_rate = float(exchange_rate)
            resolved_rate_info = ExchangeRateInfo(
                rate=resolved_rate,
                date=effective_date,
                created_at=datetime.datetime.now(),
                currency=DEFAULT_FX_CURRENCY,
            )

        resolved_prices = price_map
        if resolved_prices is None:
            holding_tickers = self._collect_non_cash_holding_tickers(
                states_by_account,
                asset_by_ticker,
            )
            resolved_prices = await self._resolve_holding_prices(
                holding_tickers=holding_tickers,
                asset_by_ticker=asset_by_ticker,
                effective_date=effective_date,
                use_current_price=use_current_price,
                force_update=force_update,
                price_fetcher=price_fetcher,
            )

        return self.build_result_from_states(
            accounts=accounts,
            states_by_account=states_by_account,
            asset_by_ticker=asset_by_ticker,
            as_of=effective_date,
            exchange_rate=resolved_rate,
            price_map=resolved_prices,
            include_cash=include_cash,
            require_cash_asset=require_cash_asset,
            exchange_rate_info=resolved_rate_info,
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
        allow_fx_fallback: bool = True,
        default_exchange_rate: float = DEFAULT_USD_KRW_RATE,
    ) -> PortfolioValuationResult:
        """원장 포지션·시세·환율을 일괄 조회하여 계좌별·티커별·카테고리별 평가액을 산출합니다.

        Args:
            as_of (Optional[datetime.date]): 평가 기준일 (None이면 현재 시점)
            account_id (Optional[int]): 특정 계좌 ID (None이면 활성 계좌 전체)
            exchange_rate (Optional[float]): 명시적 USD/KRW 환율 (생략 시 기준일 DB 우선→선택적 프로바이더→기본값)
            price_map (Optional[Dict[str, float]]): 명시적 티커->가격 맵 (생략 시 비현금 보유 종목 일괄 조회)
            force_update (bool): 시세·환율 강제 갱신 여부
            include_cash (bool): 현금 자산 포함 여부
            is_current (Optional[bool]): 현재가 조회 모드 강제 여부 (기본값: as_of is None)
            require_cash_asset (bool): Asset 마스터에 현금(KRW/USD)이 등록된 경우에만 현금을 평가에 포함할지 여부
            price_fetcher (Optional[Callable[[List[str]], Awaitable[Dict[str, float]]]]): 사용자 정의 비동기 시세 조회기
            allow_fx_fallback (bool): DB 환율 부재 시 실시간 프로바이더 폴백 허용 여부 (기본값: True)
            default_exchange_rate (float): DB 및 프로바이더 환율 조회 실패 시 사용할 기본 USD/KRW 환율

        Returns:
            PortfolioValuationResult: 통합 포트폴리오 평가 결과
        """
        accounts, states_by_account, asset_by_ticker = self._load_accounts_states_and_assets(
            as_of=as_of,
            account_id=account_id,
        )
        return await self.evaluate_states(
            accounts=accounts,
            states_by_account=states_by_account,
            asset_by_ticker=asset_by_ticker,
            as_of=as_of,
            exchange_rate=exchange_rate,
            price_map=price_map,
            force_update=force_update,
            include_cash=include_cash,
            is_current=is_current,
            require_cash_asset=require_cash_asset,
            price_fetcher=price_fetcher,
            allow_fx_fallback=allow_fx_fallback,
            default_exchange_rate=default_exchange_rate,
        )
