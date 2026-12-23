# -*- coding: utf-8 -*-
"""AssetManager MCP 서버의 진입점 파일입니다.
FastMCP 인스턴스를 관리하며, 세분화된 모듈들로부터 도구(Tool)들을 가져와
명시적으로 등록하고 서버를 기동합니다.
"""

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_http_request
from fastmcp.server.middleware import Middleware
from mcp.types import ToolAnnotations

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
from src.mcp.tools.fundamentals import get_stock_fundamentals
from src.mcp.tools.news import search_kr_news, search_us_news
from src.mcp.tools.risk import get_portfolio_volatility

MCP_SERVER_INSTRUCTIONS = (
    "AssetManager 개인 자산·포트폴리오·지출·시세 분석 MCP 서버입니다. "
    "refresh_market_prices를 제외한 모든 도구는 읽기 전용이며, 기본 기준은 KST·KRW입니다. "
    "자산 현황은 get_asset_summary/get_asset_ratios/get_portfolio_status, "
    "기간 통계는 get_yearly_stats/get_monthly_stats/get_daily_stats/get_snapshots, "
    "지출은 get_expense_categories/get_expense_summary/get_expenses, "
    "성과·리스크는 get_benchmark_attribution/get_portfolio_volatility, "
    "국내·미국 뉴스는 search_kr_news/search_us_news, "
    "종목 실적·재무·ETF 메타는 get_stock_fundamentals를 사용하세요. "
    "execute_db_query를 실행하기 전에는 반드시 get_db_tables와 get_db_schema로 테이블·컬럼 구조를 먼저 확인하세요. "
    "viewer 권한에서는 시스템 DB·로그 4종(get_db_tables, get_db_schema, execute_db_query, get_system_logs)을 호출할 수 없습니다."
)

READ_ONLY_TOOL_ANNOTATIONS = ToolAnnotations(readOnlyHint=True)
REFRESH_MARKET_TOOL_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=True,
)

# MCP 서버 객체 선언
mcp = FastMCP("AssetManager", instructions=MCP_SERVER_INSTRUCTIONS)

# 도구들을 명시적으로 등록
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_asset_summary)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_asset_ratios)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_portfolio_status)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_yearly_stats)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_monthly_stats)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_daily_stats)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_snapshots)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_watchlist_prices)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_market_history)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_stock_history)
mcp.tool(annotations=REFRESH_MARKET_TOOL_ANNOTATIONS)(refresh_market_prices)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_transactions)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(check_market_holiday)

# 시스템 DB 탐색 및 로그 조회를 위한 신규 MCP 도구 등록
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_db_tables)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_db_schema)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(execute_db_query)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_system_logs)

# 지출(Expense) 관리를 위한 신규 MCP 도구 등록
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_expense_categories)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_expense_summary)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_expenses)

# 벤치마크 다기간 성과 및 종목별 기여도 조회를 위한 신규 MCP 도구 등록
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_benchmark_attribution)

# 포트폴리오 내재 변동성 및 위험 기여도 조회를 위한 신규 MCP 도구 등록
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_portfolio_volatility)

# 국내·미국 뉴스 검색을 위한 신규 MCP 도구 등록
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(search_kr_news)
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(search_us_news)

# 종목 실적·재무·ETF 메타 조회를 위한 신규 MCP 도구 등록
mcp.tool(annotations=READ_ONLY_TOOL_ANNOTATIONS)(get_stock_fundamentals)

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
