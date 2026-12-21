# -*- coding: utf-8 -*-
"""단일 원격 HTTP 어댑터(HttpAssetQueryAdapter) 구현 모듈입니다.

MCP 서버 및 원격 클라이언트가 FastAPI 백엔드 API와 통신할 때
커넥션 풀을 재사용하고 백엔드 응답 스키마를 공유하기 위해 사용합니다.
"""

import os
from typing import Any, Optional, Type, TypeVar
import httpx
from pydantic import BaseModel

from .models import (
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
    StockPriceItem,
    StockPricesResponse,
    TransactionsResponse,
    WatchlistPricesResponse,
    YearlyStatsResponse,
)
from .normalizers import (
    normalize_asset_ratios,
    normalize_asset_summary,
    normalize_daily_stats,
    normalize_portfolio_status,
    normalize_portfolio_volatility,
    normalize_transactions,
    normalize_watchlist_prices,
    normalize_yearly_stats,
)

T = TypeVar("T", bound=BaseModel)

DEFAULT_BACKEND_URL = "http://localhost:8000"


def resolve_backend_base_url(base_url: str | None = None) -> str:
    """설정 인자 또는 통합 환경변수로부터 백엔드 베이스 URL을 결정합니다.

    우선순위:
    1. 명시적 ``base_url`` 인자
    2. ``ASSET_MANAGER_API_URL`` 환경변수
    3. ``MCP_BACKEND_URL`` 환경변수 (하위 호환)
    4. 기본값 ``http://localhost:8000``

    Args:
        base_url: 명시적으로 전달된 베이스 URL

    Returns:
        트레일링 슬래시가 제거된 베이스 URL 문자열
    """
    raw = (
        base_url
        or os.getenv("ASSET_MANAGER_API_URL")
        or os.getenv("MCP_BACKEND_URL")
        or DEFAULT_BACKEND_URL
    )
    return raw.rstrip("/")


def resolve_backend_api_key(api_key: str | None = None) -> str | None:
    """설정 인자 또는 ASSET_MANAGER_API_KEY 환경변수로부터 MCP API Key를 결정합니다.

    Args:
        api_key: 명시적으로 전달된 API Key

    Returns:
        공백이 제거된 API Key 문자열 또는 미설정 시 None
    """
    raw = api_key if api_key is not None else os.getenv("ASSET_MANAGER_API_KEY")
    cleaned = (raw or "").strip()
    return cleaned or None


class HttpAssetQueryAdapter:
    """FastAPI 백엔드와 단일 커넥션 풀로 통신하는 원격 HTTP 어댑터입니다."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
        api_key: str | None = None,
    ):
        """HttpAssetQueryAdapter를 초기화합니다.

        Args:
            base_url: 백엔드 API 베이스 URL (생략 시 환경변수/기본값 사용)
            timeout: HTTP 요청 타임아웃(초)
            transport: 테스트용 커스텀 httpx 트랜스포트 (예: ``httpx.ASGITransport``)
            api_key: X-API-Key 헤더로 전송할 API Key (생략 시 ``ASSET_MANAGER_API_KEY`` 사용)
        """
        self._base_url = base_url
        self.timeout = timeout
        self._transport = transport
        self._api_key = api_key
        self._client: httpx.AsyncClient | None = None

    @property
    def base_url(self) -> str:
        """현재 적용되는 백엔드 베이스 URL을 반환합니다."""
        return resolve_backend_base_url(self._base_url)

    @property
    def api_key(self) -> str | None:
        """현재 적용되는 MCP API Key를 반환합니다."""
        return resolve_backend_api_key(self._api_key)

    def _build_headers(self) -> dict[str, str] | None:
        """설정된 API Key가 존재하면 X-API-Key 요청 헤더를 생성합니다."""
        key = self.api_key
        return {"X-API-Key": key} if key else None

    def _get_client(self) -> httpx.AsyncClient:
        """재사용 가능한 AsyncClient 커넥션 풀을 반환합니다."""
        if self._client is None or self._client.is_closed:
            kwargs: dict[str, Any] = {"timeout": self.timeout}
            if self._transport is not None:
                kwargs["transport"] = self._transport
            self._client = httpx.AsyncClient(**kwargs)
        return self._client

    async def aclose(self) -> None:
        """내부 AsyncClient 커넥션 풀을 안전하게 종료합니다."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    def _handle_exception(self, exc: Exception) -> None:
        if isinstance(exc, AssetQueryError):
            raise exc
        if isinstance(exc, httpx.HTTPStatusError):
            raise AssetQueryError(
                f"AssetManager API 호출 실패 (HTTP 오류 코드: {exc.response.status_code})"
            ) from exc
        if isinstance(exc, httpx.RequestError):
            raise AssetQueryError(
                f"AssetManager API 서버 연결 네트워크 오류: {exc}"
            ) from exc
        raise AssetQueryError(f"알 수 없는 오류 발생: {exc}") from exc

    async def _request_json(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        json_data: dict[str, Any] | None = None,
        response_model: Optional[Type[T]] = None,
    ) -> Any:
        """공통 HTTP JSON 요청을 수행하고 응답을 검증·반환합니다."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        client = self._get_client()
        try:
            response = await client.request(
                method,
                url,
                params=params,
                json=json_data,
                headers=self._build_headers(),
            )
            response.raise_for_status()
            data = response.json()
            if response_model is not None:
                return response_model.model_validate(data)
            return data
        except Exception as exc:
            self._handle_exception(exc)

    async def get_json(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
        response_model: Optional[Type[T]] = None,
    ) -> Any:
        """HTTP GET 요청을 수행하고 JSON 또는 Pydantic 모델로 반환합니다."""
        return await self._request_json(
            "GET", endpoint, params=params, response_model=response_model
        )

    async def post_json(
        self,
        endpoint: str,
        params: dict[str, Any] | None = None,
        json_data: dict[str, Any] | None = None,
        response_model: Optional[Type[T]] = None,
    ) -> Any:
        """HTTP POST 요청을 수행하고 JSON 또는 Pydantic 모델로 반환합니다."""
        return await self._request_json(
            "POST", endpoint, params=params, json_data=json_data, response_model=response_model
        )

    # ------------------------------------------------------------------
    # AssetQueryPort 구현 메서드
    # ------------------------------------------------------------------

    async def get_asset_summary(self, force_update: bool = False) -> AssetSummaryResponse:
        params = {"force_update": force_update} if force_update is not None else None
        data = await self.get_json("/api/dashboard/summary", params=params)
        return normalize_asset_summary(data)

    async def get_asset_ratios(self, additional_cash: float = 0.0) -> AssetRatiosResponse:
        data = await self.get_json(
            "/api/ratios/rebalancing", params={"additional_cash": additional_cash}
        )
        return normalize_asset_ratios(data)

    async def get_portfolio_status(self, date: str | None = None) -> PortfolioStatusResponse:
        params = {"date": date} if date else None
        data = await self.get_json("/api/portfolio/status", params=params)
        return normalize_portfolio_status(data)

    async def get_transactions(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int | None = None,
    ) -> TransactionsResponse:
        params: dict[str, str] = {}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        data = await self.get_json("/api/db/transactions", params=params or None)
        raw_txs = data.get("transactions", []) if isinstance(data, dict) else data
        return normalize_transactions(raw_txs, limit=limit)

    async def get_yearly_stats(self) -> YearlyStatsResponse:
        data = await self.get_json("/api/dashboard/yearly")
        raw_stats = data.get("stats", []) if isinstance(data, dict) else data
        return normalize_yearly_stats(raw_stats)

    async def get_monthly_stats(self) -> MonthlyStatsResponse:
        data = await self.get_json("/api/dashboard/monthly")
        raw_stats = data.get("stats", []) if isinstance(data, dict) else data
        stats = [MonthlyStatItem.model_validate(item) for item in raw_stats]
        return MonthlyStatsResponse(stats=stats)

    async def get_daily_stats(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        all_data: bool = False,
        days: int | None = None,
    ) -> DailyStatsResponse:
        params: dict[str, Any] = {"all": str(all_data).lower()}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        data = await self.get_json("/api/dashboard/daily", params=params)
        raw_stats = data.get("stats", []) if isinstance(data, dict) else data
        return normalize_daily_stats(raw_stats, days=days)

    async def get_account_snapshots(self) -> SnapshotsResponse:
        data = await self.get_json("/api/db/snapshots")
        raw_snapshots = data.get("snapshots", []) if isinstance(data, dict) else data
        snapshots = [
            SnapshotItem(
                id=item.get("id", 0),
                account_id=item.get("account_id", 0),
                snapshot_date=str(item.get("snapshot_date", "")),
                period_deposit=float(item.get("period_deposit", 0.0) or 0.0),
                total_valuation=float(item.get("total_valuation", 0.0) or 0.0),
                total_profit=float(item.get("total_profit", 0.0) or 0.0),
            )
            for item in raw_snapshots
        ]
        return SnapshotsResponse(snapshots=snapshots)

    async def get_snapshot_history(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
        all_data: bool = False,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"all": all_data}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        return await self.get_json("/api/dashboard/snapshots", params=params)

    async def sync_kiwoom_transactions(self, days: int = 7) -> KiwoomSyncResponse:
        return await self.post_json(
            "/api/kiwoom/sync-transactions",
            params={"days": days},
            response_model=KiwoomSyncResponse,
        )

    async def get_watchlist_prices(self, country: str = "KR") -> WatchlistPricesResponse:
        upper_country = country.upper()
        data = await self.get_json("/api/watchlist/prices", params={"country": upper_country})
        return normalize_watchlist_prices(data or [], country=upper_country)

    async def get_market_history(
        self,
        tickers: list[str] | str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, list[MarketHistoryItem]]:
        ticker_str = ",".join(tickers) if isinstance(tickers, list) else tickers
        params: dict[str, Any] = {"tickers": ticker_str}
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        data = await self.get_json("/api/market/history", params=params)
        results: dict[str, list[MarketHistoryItem]] = {}
        for ticker, items in (data or {}).items():
            results[ticker] = [
                MarketHistoryItem(
                    date=item.get("date", ""),
                    close_price=float(item.get("close_price", 0.0) or 0.0),
                )
                for item in items
            ]
        return results

    async def get_stock_prices(
        self,
        ticker: str,
        start_date: str,
        end_date: str | None = None,
    ) -> StockPricesResponse:
        params: dict[str, Any] = {"ticker": ticker, "start_date": start_date}
        if end_date:
            params["end_date"] = end_date
        data = await self.get_json("/api/stocks/prices", params=params)
        prices = [
            StockPriceItem(
                date=item.get("date", ""),
                close_price=float(item.get("close_price", 0.0) or 0.0),
            )
            for item in data.get("prices", [])
        ]
        return StockPricesResponse(
            ticker=data.get("ticker", ticker),
            name=data.get("name", ""),
            market=data.get("market", ""),
            prices=prices,
        )

    async def refresh_market_prices(self) -> dict[str, Any]:
        return await self.post_json("/api/dashboard/refresh")

    async def check_market_holiday(
        self,
        date_str: str = "",
        country: str = "KR",
    ) -> MarketHolidayResponse:
        params: dict[str, Any] = {"country": country.upper()}
        if date_str:
            params["date"] = date_str
        data = await self.get_json("/api/market/holiday", params=params)
        return MarketHolidayResponse(
            date=data.get("date", date_str),
            country=data.get("country", country.upper()),
            is_holiday=bool(data.get("is_holiday", False)),
            description=data.get("description", "영업일"),
        )

    async def get_portfolio_volatility(
        self,
        period: str = "1Y",
        top_n: int = 5,
    ) -> dict[str, Any]:
        raw = await self.get_json(
            "/api/v1/risk/volatility",
            params={"period": period},
        )
        return normalize_portfolio_volatility(raw, period=period, top_n=top_n)

    async def get_benchmark_attribution(
        self,
        as_of_date: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if as_of_date:
            params["as_of_date"] = as_of_date
        return await self.get_json("/api/benchmark/attribution", params=params or None)

    async def get_expense_categories(self) -> list[dict[str, Any]]:
        return await self.get_json("/api/expenses/categories")

    async def get_expense_summary(
        self,
        year_month: str | None = None,
        start_month: str | None = None,
        end_month: str | None = None,
        owner: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if year_month:
            params["year_month"] = year_month
        if start_month:
            params["start_month"] = start_month
        if end_month:
            params["end_month"] = end_month
        if owner:
            params["owner"] = owner
        return await self.get_json("/api/expenses/stats", params=params or None)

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
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        if year_month:
            params["year_month"] = year_month
        if start_month:
            params["start_month"] = start_month
        if end_month:
            params["end_month"] = end_month
        if owner:
            params["owner"] = owner
        if category_id is not None:
            params["category_id"] = category_id
        elif category_name is not None:
            params["category_name"] = category_name
        if search:
            params["search"] = search
        return await self.get_json("/api/expenses", params=params)

    async def get_db_tables(self) -> list[dict[str, Any]]:
        return await self.get_json("/api/v1/system/db/tables")

    async def get_db_schema(self, table_name: str) -> dict[str, Any]:
        return await self.get_json(f"/api/v1/system/db/schema/{table_name}")

    async def execute_db_query(self, query: str, limit: int = 500) -> dict[str, Any]:
        return await self.post_json(
            "/api/v1/system/db/query",
            json_data={"query": query, "limit": limit},
        )

    async def get_system_logs(
        self,
        log_type: str = "error",
        lines: int = 100,
        level: str | None = None,
        keyword: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"log_type": log_type, "lines": lines}
        if level:
            params["level"] = level
        if keyword:
            params["keyword"] = keyword
        return await self.get_json("/api/v1/system/logs/content", params=params)
