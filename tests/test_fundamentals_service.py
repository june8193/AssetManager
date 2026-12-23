# -*- coding: utf-8 -*-
"""src/backend/services/fundamentals_service.py 단위 테스트 모듈입니다."""

from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from src.backend.services.fundamentals_service import get_stock_fundamentals


@pytest.mark.asyncio
async def test_get_stock_fundamentals_rejects_empty_ticker() -> None:
    """빈 문자열 또는 공백 티커 입력 시 ValueError를 발생시킴을 검증합니다."""
    with pytest.raises(ValueError):
        await get_stock_fundamentals("   ")


@pytest.mark.asyncio
async def test_get_stock_fundamentals_us_equity_with_yoy() -> None:
    """미국 일반 주식(GOOGL)의 차기 실적발표일, 최근 분기 4대 재무 지표 및 YoY 증감률을 반환함을 검증합니다."""
    cols = pd.to_datetime(
        ["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"]
    )
    income_df = pd.DataFrame(
        {
            cols[0]: [88_268_000_000.0, 28_521_000_000.0, 26_301_000_000.0],
            cols[1]: [84_742_000_000.0, 27_425_000_000.0, 23_619_000_000.0],
            cols[2]: [80_539_000_000.0, 25_472_000_000.0, 23_662_000_000.0],
            cols[3]: [86_310_000_000.0, 23_697_000_000.0, 20_687_000_000.0],
            cols[4]: [76_693_000_000.0, 21_343_000_000.0, 19_689_000_000.0],
        },
        index=["Total Revenue", "Operating Income", "Net Income"],
    )
    cashflow_df = pd.DataFrame(
        {
            cols[0]: [17_637_000_000.0],
            cols[1]: [13_454_000_000.0],
            cols[2]: [16_836_000_000.0],
            cols[3]: [7_895_000_000.0],
            cols[4]: [22_602_000_000.0],
        },
        index=["Free Cash Flow"],
    )

    ticker_mock = MagicMock()
    ticker_mock.info = {
        "shortName": "Alphabet Inc.",
        "quoteType": "EQUITY",
        "financialCurrency": "USD",
    }
    ticker_mock.calendar = {"Earnings Date": [date(2027, 1, 28)]}
    ticker_mock.quarterly_income_stmt = income_df
    ticker_mock.quarterly_cashflow = cashflow_df

    with patch("src.backend.services.fundamentals_service.yf.Ticker", return_value=ticker_mock) as mock_cls:
        result = await get_stock_fundamentals("googl", today=date(2026, 12, 23))

    mock_cls.assert_called_once_with("GOOGL")
    assert result == {
        "symbol": "GOOGL",
        "name": "Alphabet Inc.",
        "quote_type": "EQUITY",
        "currency": "USD",
        "next_earnings_date": "2027-01-28",
        "latest_quarter": "2026-09-30",
        "metrics": {
            "revenue": {"value": 88_268_000_000.0, "formatted": "88.27B USD", "growth": "YoY +15.1%"},
            "operating_income": {"value": 28_521_000_000.0, "formatted": "28.52B USD", "growth": "YoY +33.6%"},
            "net_income": {"value": 26_301_000_000.0, "formatted": "26.30B USD", "growth": "YoY +33.6%"},
            "fcf": {"value": 17_637_000_000.0, "formatted": "17.64B USD", "growth": "YoY -22.0%"},
        },
    }


@pytest.mark.asyncio
async def test_get_stock_fundamentals_kr_kq_fallback_ocf_fcf_and_qoq() -> None:
    """국내 6자리 종목코드(.KS 우선 후 .KQ 폴백), OCF-|CapEx| FCF 산출, QoQ 증감률 및 KRW 포맷을 검증합니다."""
    cols = pd.to_datetime(["2026-09-30", "2026-06-30"])
    income_df = pd.DataFrame(
        {
            cols[0]: [80_000_000_000_000.0, 12_000_000_000_000.0, 9_500_000_000_000.0],
            cols[1]: [75_000_000_000_000.0, 10_000_000_000_000.0, 8_000_000_000_000.0],
        },
        index=["Total Revenue", "Operating Income", "Net Income"],
    )
    cashflow_df = pd.DataFrame(
        {
            cols[0]: [15_000_000_000_000.0, -5_000_000_000_000.0],
            cols[1]: [12_000_000_000_000.0, -4_000_000_000_000.0],
        },
        index=["Operating Cash Flow", "Capital Expenditure"],
    )

    empty_ks = MagicMock()
    empty_ks.info = {}
    empty_ks.fast_info = None

    valid_kq = MagicMock()
    valid_kq.info = {
        "shortName": "코스닥성장주",
        "quoteType": "EQUITY",
        "financialCurrency": "KRW",
    }
    valid_kq.calendar = {}
    valid_kq.quarterly_income_stmt = income_df
    valid_kq.quarterly_cashflow = cashflow_df

    def fake_ticker(sym: str) -> MagicMock:
        return empty_ks if sym == "123456.KS" else valid_kq

    with patch("src.backend.services.fundamentals_service.yf.Ticker", side_effect=fake_ticker) as mock_cls:
        result = await get_stock_fundamentals("123456", today=date(2026, 12, 23))

    assert [call.args[0] for call in mock_cls.call_args_list] == ["123456.KS", "123456.KQ"]
    assert result["symbol"] == "123456.KQ"
    assert result["currency"] == "KRW"
    assert result["next_earnings_date"] == "미정 (차기 실적발표 예정일 정보 없음)"
    assert result["metrics"]["revenue"] == {
        "value": 80_000_000_000_000.0,
        "formatted": "80조 KRW",
        "growth": "QoQ +6.7%",
    }
    assert result["metrics"]["fcf"] == {
        "value": 10_000_000_000_000.0,
        "formatted": "10조 KRW",
        "growth": "QoQ +25.0%",
    }


@pytest.mark.asyncio
async def test_get_stock_fundamentals_etf_metadata() -> None:
    """ETF 입력 시 재무제표 조회 없이 카테고리·운용보수·순자산·배당수익률 메타 정보를 반환함을 검증합니다."""
    etf_mock = MagicMock()
    etf_mock.info = {
        "shortName": "Invesco PHLX Semiconductor ETF",
        "quoteType": "ETF",
        "currency": "USD",
        "category": "Technology",
        "annualReportExpenseRatio": 0.0019,
        "totalAssets": 512_000_000.0,
        "yield": 0.0065,
    }

    with patch("src.backend.services.fundamentals_service.yf.Ticker", return_value=etf_mock):
        result = await get_stock_fundamentals("SOXQ")

    assert result == {
        "symbol": "SOXQ",
        "name": "Invesco PHLX Semiconductor ETF",
        "quote_type": "ETF",
        "currency": "USD",
        "category": "Technology",
        "expense_ratio_pct": 0.19,
        "total_assets": 512_000_000.0,
        "total_assets_formatted": "512.00M USD",
        "dividend_yield_pct": 0.65,
    }


@pytest.mark.asyncio
async def test_get_stock_fundamentals_missing_nan_graceful_and_thread_isolated() -> None:
    """결측(NaN)·빈 DataFrame 시 크래시 없이 기본 안내값을 반환하고 asyncio.to_thread로 격리됨을 검증합니다."""
    cols = pd.to_datetime(["2026-09-30"])
    partial_income = pd.DataFrame(
        {cols[0]: [10_000_000.0, float("nan")]},
        index=["Total Revenue", "Operating Income"],
    )

    partial_mock = MagicMock()
    partial_mock.info = {"shortName": "Partial Corp", "quoteType": "EQUITY", "currency": "USD"}
    partial_mock.calendar = {}
    partial_mock.quarterly_income_stmt = partial_income
    partial_mock.quarterly_cashflow = pd.DataFrame()

    with (
        patch("src.backend.services.fundamentals_service.yf.Ticker", return_value=partial_mock),
        patch("src.backend.services.fundamentals_service.asyncio.to_thread", wraps=__import__("asyncio").to_thread) as mock_to_thread,
    ):
        result = await get_stock_fundamentals("PART", today=date(2026, 12, 23))

    mock_to_thread.assert_awaited_once()
    assert result["next_earnings_date"] == "미정 (차기 실적발표 예정일 정보 없음)"
    assert result["metrics"]["revenue"] == {
        "value": 10_000_000.0,
        "formatted": "10.00M USD",
        "growth": "",
    }
    for missing_key in ("operating_income", "net_income", "fcf"):
        assert result["metrics"][missing_key] == {
            "value": None,
            "formatted": "정보 없음",
            "growth": "",
        }
