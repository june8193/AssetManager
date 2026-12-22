# -*- coding: utf-8 -*-
"""동일 프로세스 내 텔레그램 봇과 스케줄러를 위한 인프로세스 AssetQueryPort 어댑터입니다.

자기 자신의 로컬 HTTP 엔드포인트(localhost:8000)로 루프백 요청을 보내는 대신,
SQLAlchemy 세션과 백엔드 도메인 서비스를 직접 호출합니다.
"""

from contextlib import contextmanager
import datetime
import logging
from typing import Any, Callable, Iterator
import zoneinfo
from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.asset_query import (
    AssetQueryError,
    AssetRatiosResponse,
    AssetSummaryResponse,
    DailyStatsResponse,
    KiwoomSyncResponse,
    MarketHistoryItem,
    MarketHolidayResponse,
    MonthlyStatItem,
    MonthlyStatsResponse,
    PortfolioStatusResponse,
    SnapshotItem,
    SnapshotsResponse,
    StockPricesResponse,
    TransactionItem,
    TransactionsResponse,
    WatchlistPricesResponse,
    YearlyStatsResponse,
    normalize_asset_ratios,
    normalize_asset_summary,
    normalize_daily_stats,
    normalize_portfolio_status,
    normalize_portfolio_volatility,
    normalize_watchlist_prices,
    normalize_yearly_stats,
)

from ..database import SessionLocal
from ..market import MarketCalendar, MarketDataProvider, create_default_market_provider
from ..models import Watchlist
from ..services import expense_service
from ..services.benchmark_service import BenchmarkService
from ..services.dashboard_service import DashboardService
from ..services.kiwoom_sync_service import KiwoomTransactionService
from ..services.portfolio_service import get_portfolio_status as domain_get_portfolio_status
from ..services.ratio_service import RatioService
from ..services.risk_service import RiskService
from ..services.snapshot_engine import SnapshotEngine
from ..services.stock_price_service import fetch_stock_prices_with_metadata
from ..services.transaction_service import TransactionService


logger = logging.getLogger(__name__)


def _parse_iso_date(
    value: str | None,
    *,
    field_name: str | None = None,
    required: bool = False,
) -> datetime.date | None:
    """ISO 날짜 문자열(YYYY-MM-DD)을 date 객체로 변환하고, 형식이 잘못되면 AssetQueryError를 발생시킵니다."""
    if not value:
        if required:
            if field_name:
                raise AssetQueryError(f"{field_name} 형식이 올바르지 않습니다 (YYYY-MM-DD).")
            raise AssetQueryError("날짜 형식이 잘못되었습니다. YYYY-MM-DD 형식을 사용해 주세요.")
        return None
    try:
        return datetime.date.fromisoformat(value)
    except ValueError as exc:
        if field_name:
            raise AssetQueryError(f"{field_name} 형식이 올바르지 않습니다 (YYYY-MM-DD).") from exc
        raise AssetQueryError("날짜 형식이 잘못되었습니다. YYYY-MM-DD 형식을 사용해 주세요.") from exc


class InProcessAssetQueryAdapter:
    """백엔드 도메인 서비스와 직접 통신하는 인프로세스 AssetQueryPort 구현체입니다."""

    def __init__(
        self,
        session_factory: Callable[[], Session] = SessionLocal,
        provider_factory: Callable[[Session], MarketDataProvider] | None = None,
    ):
        """InProcessAssetQueryAdapter를 초기화합니다.

        Args:
            session_factory: SQLAlchemy Session 생성 팩토리 (기본값: SessionLocal)
            provider_factory: 세션 기반 MarketDataProvider 생성 팩토리 (선택 사항)
        """
        self._session_factory = session_factory
        self._provider_factory = provider_factory

    @contextmanager
    def _session_scope(self) -> Iterator[Session]:
        """요청 단위로 독립적인 DB 세션을 열고 종료합니다."""
        db = self._session_factory()
        try:
            yield db
        finally:
            db.close()

    def _create_provider(self, db: Session) -> MarketDataProvider:
        """세션 스코프의 MarketDataProvider를 생성합니다."""
        if self._provider_factory is not None:
            return self._provider_factory(db)
        return create_default_market_provider(db)

    async def aclose(self) -> None:
        """인프로세스 어댑터는 상주 커넥션 풀이 없으므로 별도 정리가 필요하지 않습니다."""
        return None

    async def get_asset_summary(self, force_update: bool = False) -> AssetSummaryResponse:
        with self._session_scope() as db:
            provider = self._create_provider(db)
            data = await DashboardService(db, provider=provider).get_dashboard_summary(
                force_update=force_update
            )
            return normalize_asset_summary(data)

    async def get_asset_ratios(self, additional_cash: float = 0.0) -> AssetRatiosResponse:
        with self._session_scope() as db:
            provider = self._create_provider(db)
            data = await RatioService(db, provider=provider).calculate_rebalancing(additional_cash)
            return normalize_asset_ratios(data)

    async def get_portfolio_status(self, date: str | None = None) -> PortfolioStatusResponse:
        with self._session_scope() as db:
            provider = self._create_provider(db)
            data = await domain_get_portfolio_status(db, date_str=date, provider=provider)
            return normalize_portfolio_status(data)

    async def get_transactions(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int | None = None,
    ) -> TransactionsResponse:
        with self._session_scope() as db:
            rows = TransactionService(db).get_transactions(
                start_date=_parse_iso_date(start_date),
                end_date=_parse_iso_date(end_date),
            )
            items: list[TransactionItem] = []
            for tx in rows:
                asset_name = tx.asset.name if getattr(tx, "asset", None) else None
                asset_ticker = tx.asset.ticker if getattr(tx, "asset", None) else None
                account_display = None
                if getattr(tx, "account", None):
                    alias = getattr(tx.account, "alias", None)
                    name = getattr(tx.account, "name", "")
                    account_display = f"{name} {alias}".strip() if alias else name
                items.append(
                    TransactionItem(
                        id=tx.id,
                        account_id=tx.account_id,
                        asset_id=tx.asset_id,
                        transaction_date=tx.transaction_date.isoformat(),
                        type=tx.type,
                        quantity=float(tx.quantity or 0.0),
                        price=float(tx.price or 0.0),
                        total_amount=float(tx.total_amount or 0.0),
                        currency=tx.currency or "KRW",
                        exchange_rate=tx.exchange_rate,
                        memo=tx.memo,
                        asset_name=asset_name,
                        asset_ticker=asset_ticker,
                        account_display_name=account_display,
                    )
                )
            if limit is not None and limit > 0:
                items = items[:limit]
            return TransactionsResponse(transactions=items)

    async def get_yearly_stats(self) -> YearlyStatsResponse:
        with self._session_scope() as db:
            raw_stats = DashboardService(db).get_yearly_stats()
            return normalize_yearly_stats(raw_stats)

    async def get_monthly_stats(self) -> MonthlyStatsResponse:
        with self._session_scope() as db:
            raw_stats = DashboardService(db).get_monthly_stats()
            return MonthlyStatsResponse(
                stats=[MonthlyStatItem.model_validate(item) for item in raw_stats]
            )

    async def get_daily_stats(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        all_data: bool = False,
        days: int | None = None,
    ) -> DailyStatsResponse:
        with self._session_scope() as db:
            raw_stats = DashboardService(db).get_daily_stats(
                start_date=_parse_iso_date(start_date),
                end_date=_parse_iso_date(end_date),
                all_data=all_data,
            )
            return normalize_daily_stats(raw_stats, days=days)

    async def get_account_snapshots(self) -> SnapshotsResponse:
        with self._session_scope() as db:
            rows = SnapshotEngine(db).get_snapshots()
            snapshots = [
                SnapshotItem(
                    id=s.id,
                    account_id=s.account_id,
                    snapshot_date=s.snapshot_date.isoformat(),
                    period_deposit=float(s.period_deposit or 0.0),
                    total_valuation=float(s.total_valuation or 0.0),
                    total_profit=float(s.total_profit or 0.0),
                )
                for s in rows
            ]
            return SnapshotsResponse(snapshots=snapshots)

    async def get_snapshot_history(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        all_data: bool = False,
    ) -> dict[str, Any]:
        with self._session_scope() as db:
            return DashboardService(db).get_snapshots(
                start_date=_parse_iso_date(start_date),
                end_date=_parse_iso_date(end_date),
                all_data=all_data,
            )

    async def sync_kiwoom_transactions(self, days: int = 7) -> KiwoomSyncResponse:
        if days < 1:
            raise AssetQueryError("조회 일수는 1 이상이어야 합니다.")
        with self._session_scope() as db:
            result = await KiwoomTransactionService().sync_transactions(db, days=days)
            if isinstance(result, dict) and result.get("status") == "error":
                raise AssetQueryError(result.get("message") or "키움증권 거래내역 동기화 실패")
            return KiwoomSyncResponse.model_validate(result)

    async def get_watchlist_prices(self, country: str = "KR") -> WatchlistPricesResponse:
        upper_country = country.upper()
        with self._session_scope() as db:
            items = db.query(Watchlist).filter(Watchlist.country == upper_country).all()
            if not items:
                return WatchlistPricesResponse(country=upper_country, prices=[])
            name_map = {item.stock_code: item.stock_name for item in items}
            codes = [item.stock_code for item in items]
            provider = self._create_provider(db)
            prices = await provider.get_current_prices_bulk(codes, country=upper_country)
            return normalize_watchlist_prices(prices, country=upper_country, name_map=name_map)

    async def get_market_history(
        self,
        tickers: list[str] | str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, list[MarketHistoryItem]]:
        raw_tickers = tickers.split(",") if isinstance(tickers, str) else tickers
        ticker_list = [t.strip() for t in raw_tickers if t.strip()]
        if not ticker_list:
            raise AssetQueryError("유효한 티커가 입력되지 않았습니다.")

        today = datetime.date.today()
        end_dt = _parse_iso_date(end_date) or today
        start_dt = _parse_iso_date(start_date) or (today - datetime.timedelta(days=30))

        with self._session_scope() as db:
            provider = self._create_provider(db)
            benchmark_service = BenchmarkService(db, provider=provider)
            results: dict[str, list[MarketHistoryItem]] = {}

            for ticker in ticker_list:
                db_prices = await benchmark_service.get_historical_prices(ticker, start_dt, end_dt)
                valid_prices = [p for p in db_prices if p.close_price > 0.0]
                history_items = [
                    MarketHistoryItem(
                        date=p.price_date.strftime("%Y-%m-%d"),
                        close_price=float(p.close_price),
                    )
                    for p in valid_prices
                ]

                has_today_data = any(p.price_date == today for p in valid_prices)
                if start_dt <= today <= end_dt and not has_today_data:
                    try:
                        live_price_data = await provider.get_current_price(ticker, force_update=True)
                        last_price = float(live_price_data.get("current_price", 0.0))
                        if last_price > 0.0:
                            history_items.append(
                                MarketHistoryItem(
                                    date=today.strftime("%Y-%m-%d"),
                                    close_price=last_price,
                                )
                            )
                    except Exception as exc:
                        logger.warning("%s 실시간 가격 조회 실패: %s", ticker, exc)

                results[ticker] = history_items

            return results

    async def get_stock_prices(
        self,
        ticker: str,
        start_date: str,
        end_date: str | None = None,
    ) -> StockPricesResponse:
        start_dt = _parse_iso_date(start_date, field_name="start_date", required=True)
        assert start_dt is not None
        end_dt = _parse_iso_date(end_date, field_name="end_date") or datetime.date.today()

        if start_dt > end_dt:
            raise AssetQueryError("start_date가 end_date보다 늦을 수 없습니다.")

        with self._session_scope() as db:
            provider = self._create_provider(db)
            data = await fetch_stock_prices_with_metadata(
                db=db,
                provider=provider,
                ticker=ticker,
                start_date=start_dt,
                end_date=end_dt,
            )
            return StockPricesResponse.model_validate(data)

    async def refresh_market_prices(self) -> dict[str, Any]:
        with self._session_scope() as db:
            provider = self._create_provider(db)
            await provider.refresh_all_market_prices(is_manual=True)
            return {
                "status": "success",
                "message": "모든 지수, 보유 자산, 관심 종목의 시세가 최신화되었습니다.",
            }

    async def check_market_holiday(
        self,
        date_str: str = "",
        country: str = "KR",
    ) -> MarketHolidayResponse:
        upper_country = country.upper()
        if upper_country not in MarketCalendar.COUNTRY_TIMEZONES:
            raise AssetQueryError("지원하지 않는 국가 코드입니다. KR 또는 US를 입력해 주세요.")

        if date_str:
            target_date = _parse_iso_date(date_str, required=True)
            if target_date is None:
                raise AssetQueryError("날짜 형식이 잘못되었습니다. YYYY-MM-DD 형식을 사용해 주세요.")
        else:
            tz_name = MarketCalendar.COUNTRY_TIMEZONES[upper_country]
            target_date = datetime.datetime.now(zoneinfo.ZoneInfo(tz_name)).date()

        holiday_reason = MarketCalendar.get_market_holiday_info(target_date, country=upper_country)
        return MarketHolidayResponse(
            date=target_date.isoformat(),
            country=upper_country,
            is_holiday=bool(holiday_reason),
            description=holiday_reason or "영업일",
        )

    async def get_portfolio_volatility(
        self,
        period: str = "1Y",
        top_n: int = 5,
    ) -> dict[str, Any]:
        with self._session_scope() as db:
            provider = self._create_provider(db)
            raw = await RiskService(db=db, provider=provider).get_volatility_diagnosis(period=period)
            return normalize_portfolio_volatility(raw, period=period, top_n=top_n)

    async def get_benchmark_attribution(
        self,
        as_of_date: str | None = None,
    ) -> dict[str, Any]:
        with self._session_scope() as db:
            provider = self._create_provider(db)
            return await BenchmarkService(db, provider=provider).get_attribution_summary(
                as_of_date=_parse_iso_date(as_of_date)
            )

    async def get_expense_categories(self) -> list[dict[str, Any]]:
        with self._session_scope() as db:
            cats = expense_service.list_expense_categories(db)
            return [
                {
                    "id": c.id,
                    "name": c.name,
                    "color": c.color,
                    "is_default": c.is_default,
                }
                for c in cats
            ]

    async def get_expense_summary(
        self,
        year_month: str | None = None,
        start_month: str | None = None,
        end_month: str | None = None,
        owner: str | None = None,
    ) -> dict[str, Any]:
        with self._session_scope() as db:
            stats = expense_service.get_expense_stats(
                db,
                year_month=year_month,
                start_month=start_month,
                end_month=end_month,
                owner=owner,
            )
            return stats.model_dump()

    async def get_expenses(
        self,
        year_month: str | None = None,
        start_month: str | None = None,
        end_month: str | None = None,
        owner: str | None = None,
        category_name: str | None = None,
        category_id: int | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        with self._session_scope() as db:
            result = expense_service.list_expenses(
                db,
                year_month=year_month,
                start_month=start_month,
                end_month=end_month,
                owner=owner,
                category_name=category_name,
                category_id=category_id,
                search=search,
                limit=limit,
                offset=offset,
            )
            return result.model_dump(mode="json")

    @staticmethod
    def _call_system_endpoint(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """시스템 라우터 핸들러 호출 시 발생하는 HTTPException을 AssetQueryError로 변환합니다."""
        try:
            return fn(*args, **kwargs)
        except HTTPException as exc:
            raise AssetQueryError(str(exc.detail)) from exc

    async def get_db_tables(self) -> list[dict[str, Any]]:
        from ..routers import system as system_router

        with self._session_scope() as db:
            rows = self._call_system_endpoint(system_router.get_db_tables, db=db)
            return [row.model_dump() for row in rows]

    async def get_db_schema(self, table_name: str) -> dict[str, Any]:
        from ..routers import system as system_router

        with self._session_scope() as db:
            schema = self._call_system_endpoint(
                system_router.get_table_schema,
                table_name=table_name,
                db=db,
            )
            return schema.model_dump()

    async def execute_db_query(self, query: str, limit: int = 500) -> dict[str, Any]:
        from ..routers import system as system_router

        with self._session_scope() as db:
            req = system_router.QueryRequest(query=query, limit=limit)
            result = self._call_system_endpoint(system_router.execute_db_query, req=req, db=db)
            return result.model_dump()

    async def get_system_logs(
        self,
        log_type: str = "error",
        lines: int = 100,
        level: str | None = None,
        keyword: str | None = None,
    ) -> dict[str, Any]:
        from ..routers import system as system_router

        result = self._call_system_endpoint(
            system_router.get_log_content,
            filename=None,
            log_type=log_type,
            lines=lines,
            level=level,
            keyword=keyword,
        )
        return result.model_dump()
