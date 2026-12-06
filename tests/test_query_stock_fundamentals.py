# -*- coding: utf-8 -*-
"""scripts/query_stock_fundamentals.py 단위 테스트 모듈입니다."""

from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from scripts import query_stock_fundamentals


def test_fetch_stock_fundamentals_us_equity_and_markdown_format(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """미국 일반 주식(GOOGL)의 차기 실적발표 예정일과 최근 분기 핵심 재무/증감률을 마크다운 불릿으로 출력함을 검증합니다."""
    cols = pd.to_datetime(
        ["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"]
    )
    income_df = pd.DataFrame(
        {
            cols[0]: [100_000_000_000.0, 30_000_000_000.0, 25_000_000_000.0],
            cols[1]: [95_000_000_000.0, 28_000_000_000.0, 23_000_000_000.0],
            cols[2]: [90_000_000_000.0, 26_000_000_000.0, 22_000_000_000.0],
            cols[3]: [88_000_000_000.0, 25_000_000_000.0, 21_000_000_000.0],
            cols[4]: [80_000_000_000.0, 24_000_000_000.0, 20_000_000_000.0],
        },
        index=["Total Revenue", "Operating Income", "Net Income"],
    )
    cashflow_df = pd.DataFrame(
        {
            cols[0]: [22_000_000_000.0],
            cols[1]: [21_000_000_000.0],
            cols[2]: [19_000_000_000.0],
            cols[3]: [18_000_000_000.0],
            cols[4]: [20_000_000_000.0],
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

    with patch(
        "scripts.query_stock_fundamentals.yf.Ticker", return_value=ticker_mock
    ) as mock_cls:
        query_stock_fundamentals.run_query_stock_fundamentals(
            "GOOGL", today=date(2026, 12, 6)
        )

    mock_cls.assert_called_once_with("GOOGL")
    out = capsys.readouterr().out
    assert "|" not in out  # 마크다운 표 서식 금지
    assert "Alphabet Inc." in out
    assert "GOOGL" in out
    assert "2027-01-28" in out
    assert "매출액" in out
    assert "100.00B USD" in out
    assert "YoY +25.0%" in out
    assert "영업이익" in out
    assert "30.00B USD" in out
    assert "순이익" in out
    assert "25.00B USD" in out
    assert "잉여현금흐름(FCF)" in out
    assert "22.00B USD" in out
    assert "YoY +10.0%" in out


def test_resolve_kr_stock_ks_and_kq_fallback(capsys: pytest.CaptureFixture[str]) -> None:
    """국내 6자리 종목코드 입력 시 .KS 우선 조회 및 .KQ 자동 폴백과 KRW 포맷을 검증합니다."""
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

    with patch("scripts.query_stock_fundamentals.yf.Ticker", side_effect=fake_ticker) as mock_cls:
        query_stock_fundamentals.run_query_stock_fundamentals(
            "123456", today=date(2026, 12, 6)
        )

    assert [call.args[0] for call in mock_cls.call_args_list] == ["123456.KS", "123456.KQ"]
    out = capsys.readouterr().out
    assert "123456.KQ" in out
    assert "미정 (차기 실적발표 예정일 정보 없음)" in out
    assert "80조 KRW (QoQ +6.7%)" in out
    assert "10조 KRW (QoQ +25.0%)" in out  # OCF(15조) - |CapEx|(5조) = 10조


def test_fetch_stock_fundamentals_etf_safe_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """섹터 ETF(SOXQ) 입력 시 크래시 없이 ETF 자산유형과 가용 메타 정보를 출력함을 검증합니다."""
    etf_mock = MagicMock()
    etf_mock.info = {
        "shortName": "Invesco PHLX Semiconductor ETF",
        "quoteType": "ETF",
        "currency": "USD",
        "category": "Technology",
        "annualReportExpenseRatio": 0.0019,
        "totalAssets": 500_000_000.0,
        "yield": 0.0065,
    }

    with patch("scripts.query_stock_fundamentals.yf.Ticker", return_value=etf_mock):
        query_stock_fundamentals.run_query_stock_fundamentals("SOXQ")

    out = capsys.readouterr().out
    assert "자산유형: ETF" in out
    assert "비대상 자산" in out
    assert "Technology" in out
    assert "0.19%" in out
    assert "500.00M USD" in out
    assert "0.65%" in out


def test_fetch_stock_fundamentals_missing_metrics_graceful(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """일부 재무 항목이 결측(NaN/빈 DataFrame)되어도 비정상 종료 없이 결측 안내를 출력함을 검증합니다."""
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

    with patch("scripts.query_stock_fundamentals.yf.Ticker", return_value=partial_mock):
        query_stock_fundamentals.run_query_stock_fundamentals("PART")

    out = capsys.readouterr().out
    assert "매출액: 10.00M USD" in out
    assert "영업이익: 정보 없음" in out
    assert "순이익: 정보 없음" in out
    assert "잉여현금흐름(FCF): 정보 없음" in out
