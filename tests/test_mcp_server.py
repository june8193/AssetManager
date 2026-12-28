# -*- coding: utf-8 -*-
"""MCP 서버 도구 함수 ASGITransport 관통 통합 테스트 모듈입니다."""

import datetime
import httpx
import pytest

from src.backend.models import HistoricalPrice, TargetRatio, Watchlist
from src.mcp.tools.assets import (
    get_asset_ratios,
    get_asset_summary,
    get_portfolio_status,
)
from src.mcp.tools.market import (
    check_market_holiday,
    get_market_history,
    get_stock_history,
    get_watchlist_prices,
    refresh_market_prices,
)
from src.mcp.tools.risk import get_portfolio_volatility
from src.mcp.tools.stats import (
    get_daily_stats,
    get_monthly_stats,
    get_snapshots,
    get_yearly_stats,
)
from src.mcp.tools.transactions import get_transactions


def _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter):
    """MCP 도구 통합 검증에 필요한 계좌·자산·거래·스냅샷·과거시세·관심종목을 시드합니다."""
    today = datetime.date.today()
    d_prev_year = datetime.date(today.year - 1, 12, 30)
    d_start = today - datetime.timedelta(days=30)

    acc = portfolio_builder.with_account(name="KB Account", provider="키움증권")
    krw = portfolio_builder.with_cash_asset("KRW")
    samsung = portfolio_builder.with_asset(
        ticker="005930",
        name="삼성전자",
        country="KR",
        major_category="주식",
        sub_category="코어(지수)",
    )
    hynix = portfolio_builder.with_asset(
        ticker="000660",
        name="SK하이닉스",
        country="KR",
        major_category="주식",
        sub_category="알파(성장)",
    )
    portfolio_builder.with_exchange_rate(1350.0, currency="USD", rate_date=today)

    portfolio_builder.with_transaction(
        account=acc,
        asset=krw,
        tx_type="INITIAL_BALANCE",
        quantity=2100000.0,
        price=1.0,
        total_amount=2100000.0,
        currency="KRW",
        transaction_date=d_start,
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=samsung,
        tx_type="BUY",
        quantity=10.0,
        price=70000.0,
        total_amount=700000.0,
        currency="KRW",
        transaction_date=d_start,
        memo="삼성전자 매수",
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=hynix,
        tx_type="BUY",
        quantity=5.0,
        price=180000.0,
        total_amount=900000.0,
        currency="KRW",
        transaction_date=d_start,
    )

    portfolio_builder.with_snapshot(
        account=acc,
        snapshot_date=d_prev_year,
        period_deposit=1000000.0,
        total_valuation=1200000.0,
        total_profit=200000.0,
    )
    portfolio_builder.with_snapshot(
        account=acc,
        snapshot_date=today,
        period_deposit=500000.0,
        total_valuation=2170000.0,
        total_profit=470000.0,
    )

    db_session.add(Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"))
    db_session.add_all([
        TargetRatio(category_name="주식", category_type="major", target_percentage=70.0),
        TargetRatio(category_name="현금", category_type="major", target_percentage=30.0),
    ])

    # 리스크 변동성·벤치마크 계산용 시계열 (최소 5일치 평일 데이터)
    for offset in range(10):
        dt = today - datetime.timedelta(days=offset)
        db_session.add_all([
            HistoricalPrice(ticker="005930", price_date=dt, close_price=70000.0 + (10 - offset) * 200.0),
            HistoricalPrice(ticker="000660", price_date=dt, close_price=180000.0 + (10 - offset) * 1000.0),
            HistoricalPrice(ticker="^KS11", price_date=dt, close_price=2500.0 + (10 - offset) * 5.0),
            HistoricalPrice(ticker="^GSPC", price_date=dt, close_price=5000.0 + (10 - offset) * 10.0),
            HistoricalPrice(ticker="^IXIC", price_date=dt, close_price=16000.0 + (10 - offset) * 30.0),
        ])

    db_session.commit()

    fake_market_adapter.set_current_price("005930", 72000.0, 2.8)
    fake_market_adapter.set_current_price("000660", 190000.0, 1.5)
    return today


@pytest.mark.asyncio
async def test_get_asset_summary_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """총자산 요약 정보 MCP 도구가 실제 백엔드 /api/dashboard/summary를 통과하는지 검증합니다."""
    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_asset_summary()

    assert "error" not in result
    assert "total_valuation_krw" in result
    assert result["total_valuation_krw"] > 0
    assert "total_profit" in result
    assert "cumulative_roi" in result


@pytest.mark.asyncio
async def test_get_asset_ratios_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """자산 비중 조회 MCP 도구가 리밸런싱·변동성 엔드포인트를 관통해 정상 응답을 반환하는지 검증합니다."""
    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_asset_ratios()

    assert "error" not in result
    assert "major_results" in result
    assert len(result["major_results"]) > 0
    for item in result["major_results"]:
        assert "parent_category" in item
        assert item["parent_category"] is None
    for legacy_key in ("sharpe_ratio", "sortino_ratio", "mdd", "max_mdd"):
        assert legacy_key not in result


@pytest.mark.asyncio
async def test_get_portfolio_status_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """포트폴리오 상태 조회 MCP 도구가 실제 /api/portfolio/status를 통과하는지 검증합니다."""
    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_portfolio_status()

    assert "error" not in result
    assert "cash_balances" in result
    assert "holdings" in result
    assert result["cash_balances"]["KRW"] == 500000.0
    tickers = {h["ticker"] for h in result["holdings"]}
    assert {"005930", "000660"}.issubset(tickers)
    for legacy_key in ("sharpe_ratio", "sortino_ratio", "mdd", "max_mdd"):
        assert legacy_key not in result


@pytest.mark.asyncio
async def test_mcp_risk_volatility_api_error_fallback(
    mcp_backend_context, db_session, portfolio_builder, fake_market_adapter, monkeypatch
):
    """리스크 변동성 진단 호출만 실패해도 기존 자산·비중 응답을 정상 반환하는지 검증합니다."""
    from src.backend.services.risk_service import RiskService

    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    async def _fail_diagnosis(_self, **_kwargs):
        raise RuntimeError("리스크 도메인 일시 장애")

    monkeypatch.setattr(RiskService, "get_volatility_diagnosis", _fail_diagnosis)

    ratios_res = await get_asset_ratios()
    assert "error" not in ratios_res
    assert "major_results" in ratios_res
    assert "portfolio_volatility" not in ratios_res

    status_res = await get_portfolio_status()
    assert "error" not in status_res
    assert status_res["cash_balances"]["KRW"] == 500000.0
    assert "portfolio_volatility" not in status_res


@pytest.mark.asyncio
async def test_get_yearly_stats_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """연도별 통계 조회 MCP 도구가 실제 /api/dashboard/yearly를 통과하는지 검증합니다."""
    today = _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_yearly_stats()

    assert "error" not in result
    assert "stats" in result
    years = {s["year"] for s in result["stats"]}
    assert today.year in years


@pytest.mark.asyncio
async def test_get_monthly_stats_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """월별 통계 조회 MCP 도구가 실제 /api/dashboard/monthly를 통과하는지 검증합니다."""
    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_monthly_stats()

    assert "error" not in result
    assert "stats" in result
    assert len(result["stats"]) >= 1
    assert "month" in result["stats"][0]


@pytest.mark.asyncio
async def test_get_daily_stats_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """일자별 통계 조회 MCP 도구가 실제 /api/dashboard/daily를 통과하는지 검증합니다."""
    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_daily_stats()

    assert "error" not in result
    assert "stats" in result
    assert len(result["stats"]) >= 1
    assert "date" in result["stats"][0]
    assert isinstance(result["stats"][0]["date"], str)


@pytest.mark.asyncio
async def test_get_daily_stats_mcp_with_date_range(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """일자별 통계 조회 MCP 도구에 기간 필터를 적용해 실제 백엔드 응답을 검증합니다."""
    today = _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)
    start_str = (today - datetime.timedelta(days=5)).isoformat()
    end_str = today.isoformat()

    result = await get_daily_stats(start_date=start_str, end_date=end_str, all_data=True)

    assert "error" not in result
    assert "stats" in result
    assert len(result["stats"]) >= 1


@pytest.mark.asyncio
async def test_get_snapshots_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """계좌 스냅샷 이력 조회 MCP 도구가 실제 /api/dashboard/snapshots를 통과하는지 검증합니다."""
    today = _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_snapshots()

    assert "error" not in result
    assert "accounts" in result
    assert "history" in result
    assert any(row["date"] == today.isoformat() for row in result["history"])


@pytest.mark.asyncio
async def test_get_snapshots_mcp_with_date_range(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """계좌 스냅샷 이력 조회 MCP 도구에 기간 필터를 적용해 실제 백엔드 응답을 검증합니다."""
    today = _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)
    start_str = (today - datetime.timedelta(days=5)).isoformat()
    end_str = today.isoformat()

    result = await get_snapshots(start_date=start_str, end_date=end_str, all_data=True)

    assert "error" not in result
    assert "accounts" in result
    assert "history" in result
    assert any(row["date"] == today.isoformat() for row in result["history"])


@pytest.mark.asyncio
async def test_get_watchlist_prices_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """관심종목 시세 조회 MCP 도구가 실제 /api/watchlist/prices를 통과해 종목명과 시세를 반환하는지 검증합니다."""
    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_watchlist_prices(country="KR")

    assert "error" not in result
    assert result["country"] == "KR"
    assert len(result["prices"]) == 1
    assert result["prices"][0]["stock_code"] == "005930"
    assert result["prices"][0]["stock_name"] == "삼성전자"
    assert result["prices"][0]["current_price"] == 72000.0


@pytest.mark.asyncio
async def test_get_market_history_mcp(mcp_backend_context, db_session):
    """시장 지수 역사적 가격 조회 MCP 도구가 실제 /api/market/history를 통과하는지 검증합니다."""
    d1 = datetime.date(2026, 7, 17)
    db_session.add(HistoricalPrice(ticker="^KS11", price_date=d1, close_price=2500.0))
    db_session.commit()

    result = await get_market_history(tickers="^KS11", start_date="2026-07-16", end_date="2026-07-17")

    assert "error" not in result
    assert "^KS11" in result
    assert len(result["^KS11"]) == 1
    assert result["^KS11"][0]["close_price"] == 2500.0


@pytest.mark.asyncio
async def test_get_market_history_mcp_multi_tickers_with_vix(mcp_backend_context, db_session):
    """시장 지수 역사적 가격 조회 MCP 도구에서 복수 지수 및 ^VIX 조회가 실제 백엔드를 통과하는지 검증합니다."""
    d1 = datetime.date(2026, 7, 16)
    d2 = datetime.date(2026, 7, 17)
    for ticker, p1, p2 in [
        ("^GSPC", 5500.0, 5550.0),
        ("^IXIC", 18000.0, 18200.0),
        ("^DJI", 40000.0, 40200.0),
        ("^VIX", 15.5, 14.8),
    ]:
        db_session.add(HistoricalPrice(ticker=ticker, price_date=d1, close_price=p1))
        db_session.add(HistoricalPrice(ticker=ticker, price_date=d2, close_price=p2))
    db_session.commit()

    result = await get_market_history(
        tickers="^GSPC,^IXIC,^DJI,^VIX",
        start_date="2026-07-14",
        end_date="2026-07-17",
    )

    assert "error" not in result
    assert {"^GSPC", "^IXIC", "^DJI", "^VIX"}.issubset(result.keys())
    assert len(result["^VIX"]) == 2
    assert result["^VIX"][-1]["close_price"] == 14.8


@pytest.mark.asyncio
async def test_get_stock_history_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """개별 주가 조회 MCP 도구가 실제 /api/stocks/prices를 통과하는지 검증합니다."""
    today = datetime.date.today()
    portfolio_builder.with_asset(ticker="005930", name="삼성전자", country="KR")
    db_session.add(HistoricalPrice(ticker="005930", price_date=today, close_price=70000.0))
    db_session.commit()
    fake_market_adapter.set_current_price("005930", 70000.0)

    today_str = today.strftime("%Y-%m-%d")
    result = await get_stock_history(ticker="005930", start_date=today_str)

    assert "error" not in result
    assert result["ticker"] == "005930"
    assert result["name"] == "삼성전자"
    assert len(result["prices"]) >= 1


@pytest.mark.asyncio
async def test_get_transactions_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """거래 내역 조회 MCP 도구가 실제 /api/db/transactions를 통과하는지 검증합니다."""
    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_transactions()

    assert "error" not in result
    assert "transactions" in result
    assert len(result["transactions"]) >= 3
    names = {t["asset_name"] for t in result["transactions"]}
    assert "삼성전자" in names


@pytest.mark.asyncio
async def test_refresh_market_prices_mcp(
    mcp_backend_context, db_session, portfolio_builder, fake_market_adapter, monkeypatch
):
    """수동 시세 최신화 MCP 도구가 실제 POST /api/dashboard/refresh를 통과하는지 검증합니다."""
    from src.backend.services.market_query_service import manual_refresh_cooldown

    monkeypatch.setattr(manual_refresh_cooldown, "last_refresh_time", None)
    _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await refresh_market_prices()

    assert "error" not in result
    assert result["status"] == "success"


@pytest.mark.asyncio
async def test_check_market_holiday_mcp(mcp_backend_context):
    """시장 휴장일 조회 MCP 도구가 실제 /api/market/holiday를 통과하는지 검증합니다."""
    result = await check_market_holiday(date="2026-07-18", country="KR")

    assert "error" not in result
    assert result["is_holiday"] is True
    assert result["description"] == "주말"


@pytest.mark.asyncio
async def test_get_market_indices_mcp_retired():
    """get_market_indices 도구가 mcp tools 및 FastMCP 인스턴스에서 안전하게 제거되었는지 검증합니다."""
    import src.mcp.tools.market as market_tools
    import src.mcp.main as mcp_main

    assert not hasattr(market_tools, "get_market_indices"), (
        "get_market_indices 함수가 src/mcp/tools/market.py에서 제거되어야 합니다."
    )

    tools = await mcp_main.mcp._local_provider.list_tools()
    registered_tool_names = [t.name for t in tools]
    assert "get_market_indices" not in registered_tool_names, (
        "get_market_indices 도구가 FastMCP 등록 도구 목록에서 제거되어야 합니다."
    )


@pytest.mark.asyncio
async def test_get_portfolio_volatility_mcp(mcp_backend_context, db_session, portfolio_builder, fake_market_adapter):
    """포트폴리오 내재 변동성 및 위험 기여도 MCP 도구가 실제 /api/v1/risk/volatility를 통과하고 대용량 필드를 제거하는지 검증합니다."""
    today = _seed_portfolio_scenario(db_session, portfolio_builder, fake_market_adapter)

    result = await get_portfolio_volatility(period="1Y", top_n=2)

    assert "error" not in result
    assert result["period"] == "1Y"
    assert result["as_of_date"] == today.isoformat()
    assert result["total_valuation_krw"] > 0
    assert "portfolio" in result
    assert "benchmarks" in result and "sp500" in result["benchmarks"]

    top_risk = result["top_risk_contributors"]
    assert len(top_risk) <= 2
    assert all(not item.get("is_cash") for item in top_risk)

    # 원본 시계열/행렬 제외 검증
    assert "covariance_matrix" not in result
    assert "drawdown_comparison" not in result


@pytest.mark.asyncio
async def test_get_portfolio_volatility_mcp_invalid_period(mcp_backend_context):
    """허용되지 않은 period 전달 시 API 호출 없이 오류를 반환하는지 검증합니다."""
    result = await get_portfolio_volatility(period="5Y")
    assert "error" in result


@pytest.mark.asyncio
async def test_get_portfolio_volatility_mcp_api_error(mcp_backend_context, monkeypatch):
    """리스크 진단 도메인 호출 실패 시 오류 딕셔너리를 반환하는지 검증합니다."""
    from src.backend.services.risk_service import RiskService

    async def _fail_diagnosis(_self, **_kwargs):
        raise RuntimeError("도메인 장애")

    monkeypatch.setattr(RiskService, "get_volatility_diagnosis", _fail_diagnosis)

    result = await get_portfolio_volatility(period="1Y")
    assert "error" in result
    assert "도메인 장애" in result["error"] or "오류" in result["error"]
