# -*- coding: utf-8 -*-
"""AssetManager MCP 서버의 진입점 파일입니다.
FastMCP 인스턴스를 관리하며, 세분화된 모듈들로부터 도구(Tool)들을 가져와
명시적으로 등록하고 서버를 기동합니다.
"""

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_request
from fastmcp.server.middleware import Middleware

# 기능별 도구 함수 가져오기
from src.mcp.tools.assets import get_asset_summary, get_asset_ratios, get_portfolio_status
from src.mcp.tools.stats import get_yearly_stats, get_monthly_stats, get_daily_stats, get_snapshots
from src.mcp.tools.market import (
    get_watchlist_prices,
    get_market_history,
    get_stock_history,
    refresh_market_prices,
    check_market_holiday,
)
from src.mcp.tools.transactions import get_transactions
from src.mcp.tools.system import (
    get_db_tables,
    get_db_schema,
    execute_db_query,
    get_system_logs,
)
from src.mcp.tools.expenses import (
    get_expense_categories,
    get_expense_summary,
    get_expenses,
)
from src.mcp.tools.benchmark import get_benchmark_attribution
from src.mcp.tools.risk import get_portfolio_volatility

# MCP 서버 객체 선언
mcp = FastMCP("AssetManager")

# 도구들을 명시적으로 등록
mcp.tool()(get_asset_summary)
mcp.tool()(get_asset_ratios)
mcp.tool()(get_portfolio_status)
mcp.tool()(get_yearly_stats)
mcp.tool()(get_monthly_stats)
mcp.tool()(get_daily_stats)
mcp.tool()(get_snapshots)
mcp.tool()(get_watchlist_prices)
mcp.tool()(get_market_history)
mcp.tool()(get_stock_history)
mcp.tool()(refresh_market_prices)
mcp.tool()(get_transactions)
mcp.tool()(check_market_holiday)

# 시스템 DB 탐색 및 로그 조회를 위한 신규 MCP 도구 등록
mcp.tool()(get_db_tables)
mcp.tool()(get_db_schema)
mcp.tool()(execute_db_query)
mcp.tool()(get_system_logs)

# 지출(Expense) 관리를 위한 신규 MCP 도구 등록
mcp.tool()(get_expense_categories)
mcp.tool()(get_expense_summary)
mcp.tool()(get_expenses)

# 벤치마크 다기간 성과 및 종목별 기여도 조회를 위한 신규 MCP 도구 등록
mcp.tool()(get_benchmark_attribution)

# 포트폴리오 내재 변동성 및 위험 기여도 조회를 위한 신규 MCP 도구 등록
mcp.tool()(get_portfolio_volatility)

SYSTEM_ADMIN_ONLY_TOOLS: frozenset[str] = frozenset({
    "get_db_tables",
    "get_db_schema",
    "execute_db_query",
    "get_system_logs",
})


class RoleAccessControlMiddleware(Middleware):
    """요청 컨텍스트의 역할에 따라 viewer의 시스템 DB/로그 4종 도구 호출을 차단하는 미들웨어입니다."""

    async def on_call_tool(self, context, call_next):
        """viewer 역할이 시스템 DB/로그 도구를 호출하면 ToolError를 발생시킵니다."""
        role: str | None = None
        try:
            http_request = get_http_request()
            role = getattr(http_request.state, "mcp_auth_role", None)
        except RuntimeError:
            role = None

        if role == "viewer" and context.message.name in SYSTEM_ADMIN_ONLY_TOOLS:
            raise ToolError("뷰어(Viewer) 권한으로는 시스템 DB 및 로그 도구를 호출할 수 없습니다.")
        return await call_next(context)


mcp.add_middleware(RoleAccessControlMiddleware())
