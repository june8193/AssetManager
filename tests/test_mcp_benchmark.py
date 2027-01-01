# -*- coding: utf-8 -*-
"""벤치마크 성과 및 손익 기여도(Attribution) MCP 도구 ASGITransport 통합 테스트입니다."""

import datetime
import httpx
import pytest

from src.backend.models import HistoricalPrice
from src.mcp.tools.benchmark import get_benchmark_attribution


def _seed_attribution_scenario(db_session, portfolio_builder, as_of: datetime.date):
    """실제 /api/benchmark/attribution 계산에 필요한 포트폴리오·스냅샷·지수 시세를 시드합니다."""
    acc = portfolio_builder.with_account(name="Attribution Account", provider="Test Bank")
    krw = portfolio_builder.with_cash_asset("KRW")
    googl = portfolio_builder.with_asset(
        ticker="GOOGL",
        name="Alphabet Inc.",
        country="US",
        major_category="주식",
        sub_category="알파(성장)",
    )
    hynix = portfolio_builder.with_asset(
        ticker="000660",
        name="SK하이닉스",
        country="KR",
        major_category="주식",
        sub_category="알파(성장)",
    )
    portfolio_builder.with_exchange_rate(1350.0, currency="USD", rate_date=as_of)

    prev_year_end = datetime.date(as_of.year - 1, 12, 30)
    base_date = min(datetime.date(as_of.year, 1, 5), prev_year_end)
    portfolio_builder.with_transaction(
        account=acc,
        asset=krw,
        tx_type="INITIAL_BALANCE",
        quantity=10000000.0,
        price=1.0,
        total_amount=10000000.0,
        currency="KRW",
        transaction_date=base_date,
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=googl,
        tx_type="BUY",
        quantity=10.0,
        price=150.0,
        total_amount=1500.0,
        currency="USD",
        transaction_date=base_date,
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=hynix,
        tx_type="BUY",
        quantity=10.0,
        price=200000.0,
        total_amount=2000000.0,
        currency="KRW",
        transaction_date=base_date,
    )

    d_1m = as_of - datetime.timedelta(days=30)
    for d, val in [(prev_year_end, 14000000.0), (d_1m, 14500000.0), (as_of, 15000000.0)]:
        portfolio_builder.with_snapshot(
            account=acc,
            snapshot_date=d,
            period_deposit=0.0,
            total_valuation=val,
            total_profit=0.0,
        )

    for ticker, p_start, p_end in [
        ("GOOGL", 150.0, 180.0),
        ("000660", 200000.0, 180000.0),
        ("^KS11", 2500.0, 2600.0),
        ("^KQ11", 800.0, 820.0),
        ("^GSPC", 5000.0, 5200.0),
        ("^IXIC", 16000.0, 16800.0),
    ]:
        for d, p in [(prev_year_end, p_start), (d_1m, p_start), (as_of, p_end)]:
            db_session.add(HistoricalPrice(ticker=ticker, price_date=d, close_price=p))

    db_session.commit()


@pytest.mark.asyncio
async def test_get_benchmark_attribution_default(mcp_backend_context, db_session, portfolio_builder):
    """기준일(as_of_date) 생략 시 실제 /api/benchmark/attribution 응답 스키마 정합성을 검증합니다."""
    today = datetime.date.today()
    _seed_attribution_scenario(db_session, portfolio_builder, today)

    result = await get_benchmark_attribution()

    assert "error" not in result
    assert result["as_of_date"] == today.isoformat()
    assert "benchmarks" in result
    assert "YTD" in result["benchmarks"]
    assert "top_contributors_ytd" in result
    assert "top_detractors_ytd" in result
    assert "top_contributors_1m" in result
    assert "top_detractors_1m" in result
    assert "holdings_attribution" in result
    assert len(result["holdings_attribution"]) >= 2

    googl_item = next(h for h in result["holdings_attribution"] if h["ticker"] == "GOOGL")
    assert googl_item["currency"] == "USD"
    assert googl_item["status"] == "HOLDING"
    assert "total_pnl" in googl_item
    assert "returns" in googl_item
    assert "contributions" in googl_item


@pytest.mark.asyncio
async def test_get_benchmark_attribution_with_as_of_date(mcp_backend_context, db_session, portfolio_builder):
    """기준일(as_of_date) 지정 시 실제 백엔드 쿼리 파라미터 전달 및 해당 기준일 응답을 검증합니다."""
    target_date = datetime.date(2026, 6, 30)
    _seed_attribution_scenario(db_session, portfolio_builder, target_date)

    result = await get_benchmark_attribution(as_of_date="2026-06-30")

    assert "error" not in result
    assert result["as_of_date"] == "2026-06-30"
    assert "benchmarks" in result
    assert "holdings_attribution" in result


@pytest.mark.asyncio
async def test_get_benchmark_attribution_exception(mcp_backend_context, monkeypatch):
    """벤치마크 기여도 도메인 호출 중 예외 발생 시 에러 딕셔너리 반환을 테스트합니다."""
    from src.backend.services.benchmark_service import BenchmarkService

    async def _fail(_self, **_kwargs):
        raise RuntimeError("기여도 산출 실패")

    monkeypatch.setattr(BenchmarkService, "get_attribution_summary", _fail)

    result = await get_benchmark_attribution()

    assert "error" in result
    assert "기여도 산출 실패" in result["error"] or "오류" in result["error"]


@pytest.mark.asyncio
async def test_benchmark_tool_registered_in_fastmcp():
    """FastMCP 서버 인스턴스에 get_benchmark_attribution 도구가 올바르게 등록되어 있는지 검증합니다."""
    import src.mcp.main as mcp_main

    tools = await mcp_main.mcp._local_provider.list_tools()
    registered_tool_names = [t.name for t in tools]
    assert "get_benchmark_attribution" in registered_tool_names, (
        "get_benchmark_attribution 도구가 FastMCP 등록 도구 목록에 포함되어야 합니다."
    )
