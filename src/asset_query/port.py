# -*- coding: utf-8 -*-
"""중립 자산 조회 포트(AssetQueryPort) 인터페이스 정의 모듈입니다.

인프로세스 어댑터(텔레그램 봇/스케줄러)와 원격 HTTP 어댑터(MCP 서버/원격 CLI)가
동일한 계약을 구현하도록 Protocol 기반 인터페이스를 제공합니다.
"""

from typing import Any, Protocol, runtime_checkable

from .models import (
    AssetRatiosResponse,
    AssetSummaryResponse,
    DailyStatsResponse,
    KiwoomSyncResponse,
    MarketHolidayResponse,
    MarketHistoryItem,
    MonthlyStatsResponse,
    PortfolioStatusResponse,
    SnapshotsResponse,
    StockPricesResponse,
    TransactionsResponse,
    WatchlistPricesResponse,
    YearlyStatsResponse,
)


@runtime_checkable
class AssetQueryPort(Protocol):
    """자산·통계·시장·지출·동기화 조회를 위한 중립 포트 인터페이스입니다."""

    async def get_asset_summary(self, force_update: bool = False) -> AssetSummaryResponse:
        """통합 자산 요약 정보를 조회합니다."""
        ...

    async def get_asset_ratios(self, additional_cash: float = 0.0) -> AssetRatiosResponse:
        """자산군별 비중 및 리밸런싱 정보를 조회합니다."""
        ...

    async def get_portfolio_status(self, date: str | None = None) -> PortfolioStatusResponse:
        """포트폴리오 보유 종목 및 현금 잔고 현황을 조회합니다."""
        ...

    async def get_transactions(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int | None = None,
    ) -> TransactionsResponse:
        """거래 내역 목록을 조회합니다."""
        ...

    async def get_yearly_stats(self) -> YearlyStatsResponse:
        """연도별 자산 현황 통계를 조회합니다."""
        ...

    async def get_monthly_stats(self) -> MonthlyStatsResponse:
        """연월별 자산 현황 통계를 조회합니다."""
        ...

    async def get_daily_stats(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        all_data: bool = False,
        days: int | None = None,
    ) -> DailyStatsResponse:
        """일자별 자산 현황 통계를 조회합니다."""
        ...

    async def get_account_snapshots(self) -> SnapshotsResponse:
        """계좌별 원시 스냅샷 목록(/api/db/snapshots)을 조회합니다."""
        ...

    async def get_snapshot_history(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        all_data: bool = False,
    ) -> dict[str, Any]:
        """대시보드 시계열 스냅샷 이력(/api/dashboard/snapshots)을 조회합니다."""
        ...

    async def sync_kiwoom_transactions(self, days: int = 7) -> KiwoomSyncResponse:
        """키움증권 거래내역을 동기화합니다."""
        ...

    async def get_watchlist_prices(self, country: str = "KR") -> WatchlistPricesResponse:
        """관심종목 시세 목록을 조회합니다."""
        ...

    async def get_market_history(
        self,
        tickers: list[str] | str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, list[MarketHistoryItem]]:
        """시장 지수 시계열 이력을 조회합니다."""
        ...

    async def get_stock_prices(
        self,
        ticker: str,
        start_date: str,
        end_date: str | None = None,
    ) -> StockPricesResponse:
        """개별 종목 시세 이력을 조회합니다."""
        ...

    async def refresh_market_prices(self) -> dict[str, Any]:
        """시장 지수 및 보유 종목 시세를 수동 최신화합니다."""
        ...

    async def check_market_holiday(
        self,
        date_str: str = "",
        country: str = "KR",
    ) -> MarketHolidayResponse:
        """특정 일자의 시장 휴장일 여부를 조회합니다."""
        ...

    async def get_portfolio_volatility(
        self,
        period: str = "1Y",
        top_n: int = 5,
    ) -> dict[str, Any]:
        """포트폴리오 내재 변동성 및 위험 기여도를 조회합니다."""
        ...

    async def get_benchmark_attribution(
        self,
        as_of_date: str | None = None,
    ) -> dict[str, Any]:
        """벤치마크 성과 및 종목별 손익 기여도를 조회합니다."""
        ...

    async def get_expense_categories(self) -> list[dict[str, Any]]:
        """지출 카테고리 마스터 목록을 조회합니다."""
        ...

    async def get_expense_summary(
        self,
        year_month: str | None = None,
        start_month: str | None = None,
        end_month: str | None = None,
        owner: str | None = None,
    ) -> dict[str, Any]:
        """지출 종합 통계를 조회합니다."""
        ...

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
        """지출 거래 내역 목록을 조회합니다."""
        ...

    async def get_db_tables(self) -> list[dict[str, Any]]:
        """데이터베이스 테이블 목록 및 레코드 수를 조회합니다."""
        ...

    async def get_db_schema(self, table_name: str) -> dict[str, Any]:
        """특정 데이터베이스 테이블의 상세 스키마를 조회합니다."""
        ...

    async def execute_db_query(self, query: str, limit: int = 500) -> dict[str, Any]:
        """Read-Only SELECT SQL 쿼리를 실행합니다."""
        ...

    async def get_system_logs(
        self,
        log_type: str = "error",
        lines: int = 100,
        level: str | None = None,
        keyword: str | None = None,
    ) -> dict[str, Any]:
        """시스템 로그 내용을 조회합니다."""
        ...

    async def aclose(self) -> None:
        """어댑터가 보유한 리소스를 정리합니다."""
        ...
