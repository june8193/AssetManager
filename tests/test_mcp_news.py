# -*- coding: utf-8 -*-
"""MCP 뉴스 도구(search_kr_news, search_us_news) 단위 및 권한 테스트 모듈입니다."""

from unittest.mock import AsyncMock, patch

import pytest

from src.mcp.main import SYSTEM_ADMIN_ONLY_TOOLS, mcp
from src.mcp.tools.news import search_kr_news, search_us_news


@pytest.mark.asyncio
async def test_mcp_search_kr_news_returns_result_and_handles_error() -> None:
    """search_kr_news MCP 도구가 서비스 결과를 반환하고 예외 시 error 딕셔너리를 반환합니다."""
    expected = {
        "query": "코스피",
        "date_range": {"start_date": None, "end_date": None},
        "count": 1,
        "items": [{"title": "코스피 상승", "link": "https://n.news.naver.com/1", "originallink": "", "pub_date": "2026-12-23", "description": "요약", "body": "본문"}],
    }
    with patch("src.mcp.tools.news.svc_search_kr_news", new_callable=AsyncMock, return_value=expected) as mock_svc:
        res = await search_kr_news(query="코스피", display=5, sort="date", date=None, days=None, fetch_body=True, max_chars=1500)
    mock_svc.assert_awaited_once_with(
        query="코스피",
        display=5,
        sort="date",
        date=None,
        days=None,
        fetch_body=True,
        max_chars=1500,
    )
    assert res == expected

    with patch("src.mcp.tools.news.svc_search_kr_news", new_callable=AsyncMock, side_effect=RuntimeError("API 오류")):
        err_res = await search_kr_news(query="코스피")
    assert "error" in err_res
    assert "API 오류" in err_res["error"]


@pytest.mark.asyncio
async def test_mcp_search_us_news_returns_result_and_handles_error() -> None:
    """search_us_news MCP 도구가 서비스 결과를 반환하고 예외 시 error 딕셔너리를 반환합니다."""
    expected = {
        "ticker": "^GSPC",
        "count": 1,
        "items": [{"title": "S&P 500", "link": "https://finance.yahoo.com/1", "publisher": "Reuters", "pub_date": "2026-12-22", "summary": "요약", "body": "본문"}],
    }
    with patch("src.mcp.tools.news.svc_search_us_news", new_callable=AsyncMock, return_value=expected) as mock_svc:
        res = await search_us_news(ticker="^GSPC", limit=5, days=2, fetch_body=True, max_chars=1500)
    mock_svc.assert_awaited_once_with(
        ticker="^GSPC",
        limit=5,
        days=2,
        fetch_body=True,
        max_chars=1500,
    )
    assert res == expected

    with patch("src.mcp.tools.news.svc_search_us_news", new_callable=AsyncMock, side_effect=RuntimeError("yfinance 오류")):
        err_res = await search_us_news(ticker="NVDA")
    assert "error" in err_res
    assert "yfinance 오류" in err_res["error"]


@pytest.mark.asyncio
async def test_mcp_news_tools_registered_readonly_and_viewer_allowed() -> None:
    """신규 뉴스 도구 2종이 readOnlyHint=True로 등록되고 viewer 제한 목록에서 제외됨을 검증합니다."""
    tools = {t.name: t for t in await mcp.list_tools()}
    for name in ("search_kr_news", "search_us_news"):
        assert name in tools
        assert tools[name].annotations is not None
        assert tools[name].annotations.readOnlyHint is True
        assert name not in SYSTEM_ADMIN_ONLY_TOOLS
