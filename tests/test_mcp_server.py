# -*- coding: utf-8 -*-
import pytest
import datetime
from unittest.mock import patch, AsyncMock

# 새로운 위치의 도구들을 임포트
from src.mcp.tools.assets import (
    get_asset_summary,
    get_asset_ratios,
    get_portfolio_status,
)
from src.mcp.tools.stats import (
    get_yearly_stats,
    get_monthly_stats,
    get_daily_stats,
    get_snapshots,
)
from src.mcp.tools.market import (
    get_watchlist_prices,
    get_market_history,
    get_stock_history,
    refresh_market_prices,
    check_market_holiday,
)
from src.mcp.tools.transactions import (
    get_transactions,
)
from src.mcp.tools.risk import get_portfolio_volatility

@pytest.fixture
def mock_api_client():
    """src.mcp.client.query_adapter의 get_json 및 post_json 메서드를 모킹하는 fixture입니다."""
    with patch("src.mcp.client.query_adapter.get_json", new_callable=AsyncMock) as mock_get, \
         patch("src.mcp.client.query_adapter.post_json", new_callable=AsyncMock) as mock_post:
        yield mock_get, mock_post

@pytest.mark.asyncio
async def test_get_asset_summary_mcp(mock_api_client):
    """총자산 요약 정보 MCP 도구 조회 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = {
        "total_valuation_krw": 1500000.0,
        "total_principal": 1200000.0,
        "total_profit": 300000.0,
        "profit_rate": 25.0
    }
    
    result = await get_asset_summary()
    assert "error" not in result
    assert "total_valuation_krw" in result
    assert result["total_valuation_krw"] == 1500000.0
    mock_get.assert_called_once_with("/api/dashboard/summary", params={"force_update": False})

@pytest.mark.asyncio
async def test_get_asset_ratios_mcp(mock_api_client):
    """자산 비중 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    async def mock_get_side_effect(url, params=None):
        if url == "/api/ratios/rebalancing":
            return {
                "total_valuation": 1500000.0,
                "total_target": 1500000.0,
                "additional_cash": 0.0,
                "major_results": [
                    {"category_name": "주식", "valuation": 1000000.0, "percentage": 66.7, "target_percentage": 70.0},
                    {"category_name": "현금", "valuation": 500000.0, "percentage": 33.3, "target_percentage": 30.0}
                ],
                "sub_results": []
            }
        elif url == "/api/v1/risk/volatility":
            assert params == {"period": "1Y"}
            return {
                "portfolio": {
                    "annualized_volatility": 14.82,
                    "daily_volatility_pct": 0.93,
                    "sp500_ratio": 1.09,
                }
            }
        return {}

    mock_get.side_effect = mock_get_side_effect
    
    result = await get_asset_ratios()
    assert "error" not in result
    assert "major_results" in result
    assert len(result["major_results"]) == 2
    assert result["portfolio_volatility"] == 14.82
    assert result["daily_volatility_pct"] == 0.93
    assert result["sp500_volatility_ratio"] == 1.09
    for legacy_key in ("sharpe_ratio", "sortino_ratio", "mdd", "max_mdd"):
        assert legacy_key not in result


@pytest.mark.asyncio
async def test_get_portfolio_status_mcp(mock_api_client):
    """포트폴리오 상태 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    async def mock_get_side_effect(url, params=None):
        if url == "/api/portfolio/status":
            return {
                "total_valuation_krw": 1500000.0,
                "cash_balances": {"KRW": 500000.0},
                "exchange_rate": 1300.0,
                "holdings": [
                    {
                        "ticker": "005930",
                        "name": "삼성전자",
                        "major_category": "주식",
                        "sub_category": "알파(성장)",
                        "country": "KR",
                        "quantity": 10.0,
                        "current_price": 70000.0,
                        "valuation": 700000.0,
                        "valuation_krw": 700000.0
                    }
                ]
            }
        elif url == "/api/v1/risk/volatility":
            assert params == {"period": "1Y"}
            return {
                "portfolio": {
                    "annualized_volatility": 14.82,
                    "daily_volatility_pct": 0.93,
                    "sp500_ratio": 1.09,
                }
            }
        return {}

    mock_get.side_effect = mock_get_side_effect
    
    result = await get_portfolio_status()
    assert "error" not in result
    assert "cash_balances" in result
    assert "holdings" in result
    assert result["cash_balances"]["KRW"] == 500000.0
    assert result["portfolio_volatility"] == 14.82
    assert result["daily_volatility_pct"] == 0.93
    assert result["sp500_volatility_ratio"] == 1.09
    for legacy_key in ("sharpe_ratio", "sortino_ratio", "mdd", "max_mdd"):
        assert legacy_key not in result


@pytest.mark.asyncio
async def test_mcp_risk_volatility_api_error_fallback(mock_api_client):
    """리스크 변동성 API 호출이 실패해도 기존 자산·비중 응답을 정상 반환하는지 테스트합니다."""
    mock_get, _ = mock_api_client

    async def mock_get_side_effect(url, params=None):
        if url == "/api/ratios/rebalancing":
            return {"total_valuation": 1500000.0, "major_results": [], "sub_results": []}
        if url == "/api/portfolio/status":
            return {"total_valuation_krw": 1500000.0, "cash_balances": {"KRW": 500000.0}, "holdings": []}
        if url == "/api/v1/risk/volatility":
            raise RuntimeError("리스크 API 일시 장애")
        return {}

    mock_get.side_effect = mock_get_side_effect

    ratios_res = await get_asset_ratios()
    assert "error" not in ratios_res
    assert ratios_res["total_valuation"] == 1500000.0
    assert "portfolio_volatility" not in ratios_res

    status_res = await get_portfolio_status()
    assert "error" not in status_res
    assert status_res["total_valuation_krw"] == 1500000.0
    assert "portfolio_volatility" not in status_res


@pytest.mark.asyncio
async def test_get_yearly_stats_mcp(mock_api_client):
    """연도별 통계 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = [
        {"year": 2026, "principal": 1200000.0, "valuation": 1500000.0, "profit": 300000.0, "profit_rate": 25.0}
    ]
    
    result = await get_yearly_stats()
    assert "error" not in result
    assert "stats" in result
    assert result["stats"][0]["year"] == 2026
    mock_get.assert_called_once_with("/api/dashboard/yearly")

@pytest.mark.asyncio
async def test_get_monthly_stats_mcp(mock_api_client):
    """월별 통계 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = [
        {"month": "2026-07", "contribution": 100000.0, "profit": 50000.0, "roi": 5.0, "assets": 1500000.0, "increase": 150000.0}
    ]
    
    result = await get_monthly_stats()
    assert "error" not in result
    assert "stats" in result
    assert result["stats"][0]["month"] == "2026-07"
    mock_get.assert_called_once_with("/api/dashboard/monthly")

@pytest.mark.asyncio
async def test_get_daily_stats_mcp(mock_api_client):
    """일자별 통계 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = [
        {"date": "2026-07-18", "principal": 1200000.0, "valuation": 1500000.0, "profit": 300000.0, "profit_rate": 25.0}
    ]
    
    result = await get_daily_stats()
    assert "error" not in result
    assert "stats" in result
    assert result["stats"][0]["date"] == "2026-07-18"
    mock_get.assert_called_once_with("/api/dashboard/daily", params={"all": "false"})

@pytest.mark.asyncio
async def test_get_daily_stats_mcp_with_date_range(mock_api_client):
    """일자별 통계 조회 MCP 도구에 기간 필터를 적용하여 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = [
        {"date": "2026-07-18", "principal": 1200000.0, "valuation": 1500000.0, "profit": 300000.0, "profit_rate": 25.0}
    ]
    
    result = await get_daily_stats(start_date="2026-07-01", end_date="2026-07-18", all_data=True)
    assert "error" not in result
    assert "stats" in result
    mock_get.assert_called_once_with(
        "/api/dashboard/daily", 
        params={"all": "true", "start_date": "2026-07-01", "end_date": "2026-07-18"}
    )

@pytest.mark.asyncio
async def test_get_snapshots_mcp(mock_api_client):
    """계좌 스냅샷 이력 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = {
        "2026-07-18": {"KB Account": 1500000.0}
    }
    
    result = await get_snapshots()
    assert "error" not in result
    assert "2026-07-18" in result
    mock_get.assert_called_once_with("/api/dashboard/snapshots", params={"all": False})

@pytest.mark.asyncio
async def test_get_snapshots_mcp_with_date_range(mock_api_client):
    """계좌 스냅샷 이력 조회 MCP 도구에 기간 필터를 적용하여 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = {
        "2026-07-18": {"KB Account": 1500000.0}
    }
    
    result = await get_snapshots(start_date="2026-07-01", end_date="2026-07-18", all_data=True)
    assert "error" not in result
    assert "2026-07-18" in result
    mock_get.assert_called_once_with(
        "/api/dashboard/snapshots", 
        params={"all": True, "start_date": "2026-07-01", "end_date": "2026-07-18"}
    )

@pytest.mark.asyncio
async def test_get_watchlist_prices_mcp(mock_api_client):
    """관심종목 시세 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    
    # 단일 GET 요청(/api/watchlist/prices)으로 stock_name 포함 시세 정보 수신
    mock_get.return_value = [
        {
            "stock_code": "005930",
            "stock_name": "삼성전자",
            "current_price": 72000.0,
            "change_rate": 2.8,
        }
    ]

    result = await get_watchlist_prices(country="KR")
    assert "error" not in result
    assert result["country"] == "KR"
    assert len(result["prices"]) > 0
    assert result["prices"][0]["stock_code"] == "005930"
    assert result["prices"][0]["stock_name"] == "삼성전자"
    assert result["prices"][0]["current_price"] == 72000.0

    mock_get.assert_called_once_with("/api/watchlist/prices", params={"country": "KR"})

@pytest.mark.asyncio
async def test_get_market_history_mcp(mock_api_client):
    """시장 지수 역사적 가격 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = {
        "^KS11": [{"date": "2026-07-18", "close_price": 2500.0}]
    }
    
    result = await get_market_history(tickers="^KS11")
    assert "error" not in result
    assert "^KS11" in result
    assert len(result["^KS11"]) == 1
    assert result["^KS11"][0]["close_price"] == 2500.0
    mock_get.assert_called_once_with("/api/market/history", params={"tickers": "^KS11"})

@pytest.mark.asyncio
async def test_get_market_history_mcp_multi_tickers_with_vix(mock_api_client):
    """시장 지수 역사적 가격 조회 MCP 도구에서 복수 지수 및 VIX(^VIX) 조회를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = {
        "^GSPC": [
            {"date": "2026-07-17", "close_price": 5500.0},
            {"date": "2026-07-18", "close_price": 5550.0},
        ],
        "^IXIC": [
            {"date": "2026-07-17", "close_price": 18000.0},
            {"date": "2026-07-18", "close_price": 18200.0},
        ],
        "^DJI": [
            {"date": "2026-07-17", "close_price": 40000.0},
            {"date": "2026-07-18", "close_price": 40200.0},
        ],
        "^VIX": [
            {"date": "2026-07-17", "close_price": 15.5},
            {"date": "2026-07-18", "close_price": 14.8},
        ],
    }

    tickers = "^GSPC,^IXIC,^DJI,^VIX"
    result = await get_market_history(tickers=tickers, start_date="2026-07-14", end_date="2026-07-18")
    assert "error" not in result
    assert "^GSPC" in result
    assert "^IXIC" in result
    assert "^DJI" in result
    assert "^VIX" in result
    assert len(result["^VIX"]) == 2
    assert result["^VIX"][-1]["close_price"] == 14.8
    mock_get.assert_called_once_with(
        "/api/market/history",
        params={"tickers": tickers, "start_date": "2026-07-14", "end_date": "2026-07-18"},
    )

@pytest.mark.asyncio
async def test_get_stock_history_mcp(mock_api_client):
    """개별 주가 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = {
        "ticker": "005930",
        "name": "삼성전자",
        "market": "KOSPI",
        "prices": [{"date": "2026-07-18", "close_price": 70000.0}]
    }
    
    today_str = datetime.date.today().strftime("%Y-%m-%d")
    result = await get_stock_history(ticker="005930", start_date=today_str)
    assert "error" not in result
    assert result["ticker"] == "005930"
    assert result["name"] == "삼성전자"
    assert len(result["prices"]) == 1
    mock_get.assert_called_once_with("/api/stocks/prices", params={"ticker": "005930", "start_date": today_str})

@pytest.mark.asyncio
async def test_get_transactions_mcp(mock_api_client):
    """거래 내역 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = [
        {
            "id": 1,
            "account_id": 1,
            "asset_id": 2,
            "transaction_date": "2026-07-18",
            "type": "BUY",
            "quantity": 10.0,
            "price": 70000.0,
            "total_amount": 700000.0,
            "currency": "KRW",
            "exchange_rate": 1.0,
            "memo": "삼성전자 매수",
            "asset_name": "삼성전자",
            "asset_ticker": "005930"
        }
    ]
    
    result = await get_transactions()
    assert "error" not in result
    assert "transactions" in result
    assert len(result["transactions"]) == 1
    assert result["transactions"][0]["asset_name"] == "삼성전자"
    mock_get.assert_called_once_with("/api/db/transactions", params=None)

@pytest.mark.asyncio
async def test_refresh_market_prices_mcp(mock_api_client):
    """수동 시세 최신화 MCP 도구 결과를 테스트합니다."""
    _, mock_post = mock_api_client
    mock_post.return_value = {
        "status": "success",
        "message": "성공적으로 모든 시장 지수 및 자산의 주가를 최신 상태로 동기화했습니다."
    }
    
    result = await refresh_market_prices()
    assert result["status"] == "success"
    mock_post.assert_called_once_with("/api/dashboard/refresh")

@pytest.mark.asyncio
async def test_check_market_holiday_mcp(mock_api_client):
    """시장 휴장일 조회 MCP 도구 결과를 테스트합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = {
        "date": "2026-07-18",
        "country": "KR",
        "is_holiday": True,
        "description": "주말"
    }
    
    result = await check_market_holiday(date="2026-07-18", country="KR")
    assert "error" not in result
    assert result["is_holiday"] is True
    assert result["description"] == "주말"
    mock_get.assert_called_once_with("/api/market/holiday", params={"country": "KR", "date": "2026-07-18"})

@pytest.mark.asyncio
async def test_get_market_indices_mcp_retired():
    """get_market_indices 도구가 mcp tools 및 FastMCP 인스턴스에서 안전하게 제거되었는지 검증합니다."""
    import src.mcp.tools.market as market_tools
    import src.mcp.main as mcp_main

    # 1. tools.market 모듈에서 get_market_indices 함수 제거 확인
    assert not hasattr(market_tools, "get_market_indices"), (
        "get_market_indices 함수가 src/mcp/tools/market.py에서 제거되어야 합니다."
    )

    # 2. FastMCP 인스턴스에 등록된 도구 목록에서 get_market_indices 부재 확인
    tools = await mcp_main.mcp._local_provider.list_tools()
    registered_tool_names = [t.name for t in tools]
    assert "get_market_indices" not in registered_tool_names, (
        "get_market_indices 도구가 FastMCP 등록 도구 목록에서 제거되어야 합니다."
    )


@pytest.mark.asyncio
async def test_get_portfolio_volatility_mcp(mock_api_client):
    """포트폴리오 내재 변동성 및 위험 기여도 MCP 도구의 요약/정렬/토큰 최적화 결과를 검증합니다."""
    mock_get, _ = mock_api_client
    mock_get.return_value = {
        "period": "1Y",
        "as_of_date": "2026-11-22",
        "total_valuation_krw": 100000000.0,
        "portfolio": {
            "annualized_volatility": 14.82,
            "daily_volatility_pct": 0.93,
            "daily_volatility_krw": 930000.0,
            "max_mdd": -9.85,
            "sp500_ratio": 1.09,
            "nasdaq_ratio": 0.85,
            "kospi_ratio": 0.72,
        },
        "benchmarks": {
            "sp500": {"annualized_volatility": 13.6, "max_mdd": -8.5},
            "nasdaq": {"annualized_volatility": 17.4, "max_mdd": -12.1},
            "kospi": {"annualized_volatility": 20.5, "max_mdd": -18.2},
        },
        "top_risk_contributors": [
            {
                "ticker": "000660",
                "name": "SK하이닉스",
                "category_label": "알파(성장)",
                "is_cash": False,
                "is_added": False,
                "valuation_krw": 40000000.0,
                "weight": 40.0,
                "annualized_volatility": 42.0,
                "component_volatility": 0.09,
                "volatility_share": 60.0,
                "risk_weight_ratio": 1.5,
            },
            {
                "ticker": "VOO",
                "name": "Vanguard S&P 500 ETF",
                "category_label": "코어(지수)",
                "is_cash": False,
                "is_added": False,
                "valuation_krw": 50000000.0,
                "weight": 50.0,
                "annualized_volatility": 13.6,
                "component_volatility": 0.06,
                "volatility_share": 40.0,
                "risk_weight_ratio": 0.8,
            },
        ],
        "assets": [
            {
                "ticker": "CASH",
                "name": "현금",
                "category_label": "현금",
                "is_cash": True,
                "is_added": False,
                "valuation_krw": 10000000.0,
                "weight": 10.0,
                "annualized_volatility": 0.0,
                "component_volatility": 0.0,
                "volatility_share": 0.0,
                "risk_weight_ratio": 0.0,
            },
            {
                "ticker": "VOO",
                "name": "Vanguard S&P 500 ETF",
                "category_label": "코어(지수)",
                "is_cash": False,
                "is_added": False,
                "valuation_krw": 50000000.0,
                "weight": 50.0,
                "annualized_volatility": 13.6,
                "component_volatility": 0.06,
                "volatility_share": 40.0,
                "risk_weight_ratio": 0.8,
            },
            {
                "ticker": "000660",
                "name": "SK하이닉스",
                "category_label": "알파(성장)",
                "is_cash": False,
                "is_added": False,
                "valuation_krw": 40000000.0,
                "weight": 40.0,
                "annualized_volatility": 42.0,
                "component_volatility": 0.09,
                "volatility_share": 60.0,
                "risk_weight_ratio": 1.5,
            },
        ],
        "covariance_matrix": [[0.0, 0.0, 0.0], [0.0, 0.018, 0.012], [0.0, 0.012, 0.176]],
        "drawdown_comparison": {
            "dates": ["2026-11-20", "2026-11-21"],
            "benchmarks": {"sp500": [-1.2, -3.5]},
            "portfolio_current": [-2.1, -9.85],
        },
    }

    result = await get_portfolio_volatility(period="1Y", top_n=2)
    mock_get.assert_called_once_with("/api/v1/risk/volatility", params={"period": "1Y"})

    assert "error" not in result
    assert result["period"] == "1Y"
    assert result["as_of_date"] == "2026-11-22"
    assert result["total_valuation_krw"] == 100000000.0
    assert result["portfolio"]["max_mdd"] == -9.85
    assert "benchmarks" in result and "sp500" in result["benchmarks"]

    # 현금 제외, volatility_share 내림차순 상위 2개 및 risk_weight_ratio 검증
    top_risk = result["top_risk_contributors"]
    assert len(top_risk) == 2
    assert [item["ticker"] for item in top_risk] == ["000660", "VOO"]
    assert top_risk[0]["risk_weight_ratio"] == 1.5
    assert top_risk[1]["risk_weight_ratio"] == 0.8

    # 원본 시계열/행렬 제외 검증
    assert "covariance_matrix" not in result
    assert "drawdown_comparison" not in result


@pytest.mark.asyncio
async def test_get_portfolio_volatility_mcp_invalid_period(mock_api_client):
    """허용되지 않은 period 전달 시 API 호출 없이 오류를 반환하는지 검증합니다."""
    mock_get, _ = mock_api_client
    result = await get_portfolio_volatility(period="5Y")
    assert "error" in result
    mock_get.assert_not_called()


@pytest.mark.asyncio
async def test_get_portfolio_volatility_mcp_api_error(mock_api_client):
    """리스크 API 호출 실패 시 오류 딕셔너리를 반환하는지 검증합니다."""
    mock_get, _ = mock_api_client
    mock_get.side_effect = RuntimeError("API 장애")
    result = await get_portfolio_volatility(period="1Y")
    assert "error" in result
    assert "API 장애" in result["error"]
