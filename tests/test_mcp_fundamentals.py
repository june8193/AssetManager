# -*- coding: utf-8 -*-
"""MCP 종목 펀더멘털 도구(get_stock_fundamentals) 단위 및 권한 테스트 모듈입니다."""

from unittest.mock import AsyncMock, patch

import pytest

from src.mcp.main import SYSTEM_ADMIN_ONLY_TOOLS, mcp
from src.mcp.tools.fundamentals import get_stock_fundamentals


@pytest.mark.asyncio
async def test_mcp_get_stock_fundamentals_returns_result_and_handles_error() -> None:
    """get_stock_fundamentals MCP 도구가 서비스 결과를 반환하고 예외 시 error 딕셔너리를 반환합니다."""
    expected = {
        "symbol": "GOOGL",
        "name": "Alphabet Inc.",
        "quote_type": "EQUITY",
        "currency": "USD",
        "next_earnings_date": "2027-01-28",
        "latest_quarter": "2026-09-30",
        "metrics": {},
    }
    with patch(
        "src.mcp.tools.fundamentals.svc_get_stock_fundamentals",
        new_callable=AsyncMock,
        return_value=expected,
    ) as mock_svc:
        res = await get_stock_fundamentals(ticker="GOOGL")

    mock_svc.assert_awaited_once_with(ticker="GOOGL")
    assert res == expected

    with patch(
        "src.mcp.tools.fundamentals.svc_get_stock_fundamentals",
        new_callable=AsyncMock,
        side_effect=ValueError("티커 심볼을 입력해야 합니다."),
    ):
        err_res = await get_stock_fundamentals(ticker="")

    assert "error" in err_res
    assert "티커 심볼" in err_res["error"]


@pytest.mark.asyncio
async def test_mcp_get_stock_fundamentals_registered_readonly_and_viewer_allowed() -> None:
    """get_stock_fundamentals가 readOnlyHint=True로 등록되고 viewer 제한 목록에서 제외됨을 검증합니다."""
    tools = {t.name: t for t in await mcp.list_tools()}
    assert "get_stock_fundamentals" in tools
    assert tools["get_stock_fundamentals"].annotations is not None
    assert tools["get_stock_fundamentals"].annotations.readOnlyHint is True
    assert "get_stock_fundamentals" not in SYSTEM_ADMIN_ONLY_TOOLS
