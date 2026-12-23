# -*- coding: utf-8 -*-
"""한·미 개별 주식의 차기 실적발표 예정일, 최근 분기 4대 핵심 재무 및 ETF 메타 정보를 조회하는 서비스 모듈입니다."""

import asyncio
from datetime import date, datetime, timezone
import math
import re
from typing import Any

import pandas as pd
import yfinance as yf


_REVENUE_KEYS: tuple[str, ...] = ("Total Revenue", "Operating Revenue", "Revenue")
_OP_INCOME_KEYS: tuple[str, ...] = ("Operating Income", "Total Operating Income As Reported", "EBIT")
_NET_INCOME_KEYS: tuple[str, ...] = (
    "Net Income",
    "Net Income Common Stockholders",
    "Net Income Including Noncontrolling Interests",
)
_FCF_KEYS: tuple[str, ...] = ("Free Cash Flow",)
_OCF_KEYS: tuple[str, ...] = ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities")
_CAPEX_KEYS: tuple[str, ...] = ("Capital Expenditure", "Purchase Of PPE")


def _safe_getattr(obj: Any, attr: str, default: Any = None) -> Any:
    """객체 속성 조회 중 예외가 발생해도 기본값을 안전하게 반환합니다."""
    try:
        val = getattr(obj, attr, default)
        return default if val is None else val
    except Exception:
        return default


def _safe_float(val: Any) -> float | None:
    """값을 유한한 float로 변환합니다. 결측·NaN·무한대는 None을 반환합니다."""
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _format_amount(value: float | None, currency: str) -> str:
    """재무 금액을 통화 단위에 맞춰 가독성 있는 문자열로 포맷팅합니다.

    Args:
        value (float | None): 금액 수치 (None이면 결측 안내 반환)
        currency (str): 통화 코드 (예: 'USD', 'KRW')

    Returns:
        str: 포맷팅된 금액 문자열
    """
    if value is None:
        return "정보 없음"

    curr = (currency or "").strip().upper()
    sign = "-" if value < 0 else ""
    abs_val = abs(value)

    if curr == "KRW":
        if abs_val >= 1_000_000_000_000:
            jo = int(abs_val // 1_000_000_000_000)
            eok = round((abs_val % 1_000_000_000_000) / 100_000_000)
            return f"{sign}{jo:,}조 {eok:,}억 KRW" if eok else f"{sign}{jo:,}조 KRW"
        if abs_val >= 100_000_000:
            return f"{sign}{abs_val / 100_000_000:,.0f}억 KRW"
        return f"{sign}{abs_val:,.0f} KRW"

    suffix = f" {curr}" if curr else ""
    if abs_val >= 1_000_000_000:
        return f"{sign}{abs_val / 1_000_000_000:,.2f}B{suffix}"
    if abs_val >= 1_000_000:
        return f"{sign}{abs_val / 1_000_000:,.2f}M{suffix}"
    if abs_val >= 1_000:
        return f"{sign}{abs_val / 1_000:,.2f}K{suffix}"
    return f"{sign}{abs_val:,.2f}{suffix}"


def _format_growth(current: float | None, previous: float | None, label: str) -> str:
    """현재 분기와 비교 분기 값의 증감률 문자열을 생성합니다."""
    if current is None or previous is None or previous == 0:
        return ""
    pct = ((current - previous) / abs(previous)) * 100.0
    return f"{label} {pct:+.1f}%"


def _coerce_date(val: Any) -> date | None:
    """다양한 날짜 표현(date, datetime, Timestamp, str, epoch)을 date 객체로 변환합니다."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, (int, float)) and val > 0:
        try:
            return datetime.fromtimestamp(float(val), tz=timezone.utc).date()
        except (OSError, ValueError):
            return None
    if isinstance(val, str) and val.strip():
        try:
            return pd.to_datetime(val.strip()).date()
        except Exception:
            return None
    try:
        return pd.to_datetime(val).date()
    except Exception:
        return None


def _extract_next_earnings_date(ticker: Any, info: dict[str, Any], today: date) -> str:
    """티커의 calendar 및 info에서 차기 실적발표 예정일 문자열을 추출합니다."""
    candidates: list[date] = []
    cal = _safe_getattr(ticker, "calendar")

    raw_dates: list[Any] = []
    if isinstance(cal, dict):
        val = cal.get("Earnings Date")
        if isinstance(val, (list, tuple)):
            raw_dates.extend(val)
        elif val is not None:
            raw_dates.append(val)
    elif isinstance(cal, pd.DataFrame) and not cal.empty:
        if "Earnings Date" in cal.index:
            raw_dates.extend(cal.loc["Earnings Date"].tolist())
        elif "Earnings Date" in cal.columns:
            raw_dates.extend(cal["Earnings Date"].tolist())

    for key in ("earningsTimestamp", "earningsTimestampStart"):
        if info.get(key):
            raw_dates.append(info[key])

    for item in raw_dates:
        parsed = _coerce_date(item)
        if parsed is not None:
            candidates.append(parsed)

    future_dates = sorted({d for d in candidates if d >= today})
    if future_dates:
        if len(future_dates) >= 2 and (future_dates[1] - future_dates[0]).days <= 7:
            return f"{future_dates[0].isoformat()} ~ {future_dates[1].isoformat()}"
        return future_dates[0].isoformat()

    return "미정 (차기 실적발표 예정일 정보 없음)"


def _sorted_columns(df: pd.DataFrame | None) -> list[Any]:
    """DataFrame 컬럼을 최신 날짜 내림차순으로 정렬해 반환합니다."""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    cols = list(df.columns)
    try:
        cols.sort(key=lambda c: pd.to_datetime(c), reverse=True)
    except Exception:
        pass
    return cols


def _extract_row_series(
    df: pd.DataFrame | None,
    cols: list[Any],
    keys: tuple[str, ...],
) -> dict[Any, float | None]:
    """후보 행 키 목록 중 일치하는 첫 번째 행의 분기별 수치를 추출합니다."""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty or not cols:
        return {}
    for key in keys:
        if key in df.index:
            row = df.loc[key]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            return {col: _safe_float(row.get(col)) for col in cols}
    return {}


def _extract_fcf_series(df: pd.DataFrame | None, cols: list[Any]) -> dict[Any, float | None]:
    """현금흐름표에서 잉여현금흐름(FCF)을 직접 조회하거나 OCF/CapEx로 계산합니다."""
    direct = _extract_row_series(df, cols, _FCF_KEYS)
    if any(v is not None for v in direct.values()):
        return direct

    ocf = _extract_row_series(df, cols, _OCF_KEYS)
    capex = _extract_row_series(df, cols, _CAPEX_KEYS)
    if not ocf or not capex:
        return {}

    computed: dict[Any, float | None] = {}
    for col in cols:
        o_val = ocf.get(col)
        c_val = capex.get(col)
        if o_val is not None and c_val is not None:
            computed[col] = o_val - abs(c_val)
        else:
            computed[col] = None
    return computed


def _build_metric_entry(
    series: dict[Any, float | None],
    cols: list[Any],
    currency: str,
) -> dict[str, Any]:
    """단일 재무 지표의 구조화된 딕셔너리(value, formatted, growth)를 생성합니다."""
    if not cols or not series:
        return {"value": None, "formatted": "정보 없음", "growth": ""}

    curr_val = series.get(cols[0])
    if curr_val is None:
        return {"value": None, "formatted": "정보 없음", "growth": ""}

    growth = ""
    if len(cols) >= 5:
        growth = _format_growth(curr_val, series.get(cols[4]), "YoY")
    if not growth and len(cols) >= 2:
        growth = _format_growth(curr_val, series.get(cols[1]), "QoQ")

    return {
        "value": curr_val,
        "formatted": _format_amount(curr_val, currency),
        "growth": growth,
    }


def _has_ticker_data(ticker_obj: Any) -> bool:
    """yfinance Ticker 객체가 유효한 종목 데이터를 보유하는지 확인합니다."""
    info = _safe_getattr(ticker_obj, "info", {})
    if isinstance(info, dict) and (
        info.get("quoteType") or info.get("shortName") or info.get("longName") or info.get("symbol")
    ):
        return True
    fast = _safe_getattr(ticker_obj, "fast_info")
    return bool(fast and _safe_getattr(fast, "last_price") is not None)


def resolve_ticker_symbol(raw_symbol: str) -> tuple[str, Any]:
    """입력 티커를 정규화하고, 국내 6자리 종목코드인 경우 .KS/.KQ를 자동 해석합니다.

    Args:
        raw_symbol (str): 사용자 입력 티커 또는 6자리 종목코드 (예: 'GOOGL', '005930', '005930.KS')

    Returns:
        tuple[str, Any]: (해석된 심볼 문자열, yf.Ticker 인스턴스) 튜플
    """
    cleaned = raw_symbol.strip().upper()
    if re.fullmatch(r"\d{6}", cleaned):
        ks_symbol = f"{cleaned}.KS"
        ks_ticker = yf.Ticker(ks_symbol)
        if _has_ticker_data(ks_ticker):
            return ks_symbol, ks_ticker

        kq_symbol = f"{cleaned}.KQ"
        kq_ticker = yf.Ticker(kq_symbol)
        if _has_ticker_data(kq_ticker):
            return kq_symbol, kq_ticker

        return ks_symbol, ks_ticker

    return cleaned, yf.Ticker(cleaned)


def _fetch_stock_fundamentals_sync(
    raw_symbol: str,
    today: date | None = None,
) -> dict[str, Any]:
    """지정 종목의 차기 실적발표 예정일과 최근 분기 핵심 재무 또는 ETF 메타 정보를 동기 조회합니다."""
    ref_today = today or date.today()
    symbol, ticker_obj = resolve_ticker_symbol(raw_symbol)

    raw_info = _safe_getattr(ticker_obj, "info", {})
    info: dict[str, Any] = raw_info if isinstance(raw_info, dict) else {}

    name = info.get("longName") or info.get("shortName") or symbol
    quote_type = str(info.get("quoteType") or "UNKNOWN").upper()
    currency = str(info.get("financialCurrency") or info.get("currency") or "").upper()

    if quote_type == "ETF":
        expense_ratio = _safe_float(
            info.get("annualReportExpenseRatio") or info.get("netExpenseRatio")
        )
        total_assets = _safe_float(info.get("totalAssets"))
        dividend_yield = _safe_float(info.get("yield") or info.get("dividendYield"))

        expense_ratio_pct = round(expense_ratio * 100, 4) if expense_ratio is not None else None
        if dividend_yield is not None:
            dy_pct = dividend_yield * 100 if dividend_yield < 1 else dividend_yield
            dividend_yield_pct: float | None = round(dy_pct, 4)
        else:
            dividend_yield_pct = None

        return {
            "symbol": symbol,
            "name": name,
            "quote_type": "ETF",
            "currency": currency,
            "category": info.get("category") or "",
            "expense_ratio_pct": expense_ratio_pct,
            "total_assets": total_assets,
            "total_assets_formatted": _format_amount(total_assets, currency),
            "dividend_yield_pct": dividend_yield_pct,
        }

    next_earnings = _extract_next_earnings_date(ticker_obj, info, ref_today)

    income_df = _safe_getattr(ticker_obj, "quarterly_income_stmt")
    if income_df is None or (isinstance(income_df, pd.DataFrame) and income_df.empty):
        income_df = _safe_getattr(ticker_obj, "quarterly_financials")

    cashflow_df = _safe_getattr(ticker_obj, "quarterly_cashflow")

    income_cols = _sorted_columns(income_df)
    cashflow_cols = _sorted_columns(cashflow_df)
    latest_quarter = ""
    ref_cols = income_cols or cashflow_cols
    if ref_cols:
        parsed_q = _coerce_date(ref_cols[0])
        latest_quarter = parsed_q.isoformat() if parsed_q else str(ref_cols[0])

    revenue_series = _extract_row_series(income_df, income_cols, _REVENUE_KEYS)
    op_income_series = _extract_row_series(income_df, income_cols, _OP_INCOME_KEYS)
    net_income_series = _extract_row_series(income_df, income_cols, _NET_INCOME_KEYS)
    fcf_series = _extract_fcf_series(cashflow_df, cashflow_cols)

    return {
        "symbol": symbol,
        "name": name,
        "quote_type": quote_type,
        "currency": currency,
        "next_earnings_date": next_earnings,
        "latest_quarter": latest_quarter,
        "metrics": {
            "revenue": _build_metric_entry(revenue_series, income_cols, currency),
            "operating_income": _build_metric_entry(op_income_series, income_cols, currency),
            "net_income": _build_metric_entry(net_income_series, income_cols, currency),
            "fcf": _build_metric_entry(fcf_series, cashflow_cols, currency),
        },
    }


async def get_stock_fundamentals(
    ticker: str,
    today: date | None = None,
) -> dict[str, Any]:
    """한·미 개별 주식의 차기 실적발표 예정일·분기 재무 또는 ETF 메타 정보를 비동기로 조회합니다.

    동기 `yfinance` 호출은 워커 스레드(`asyncio.to_thread`)에서 격리 실행합니다.

    Args:
        ticker (str): 미국 티커 심볼 또는 국내 6자리 종목코드 (필수, 공백 불가)
        today (date | None): 기준 날짜 (테스트 주입용, 기본값: 오늘)

    Returns:
        dict[str, Any]: 일반 주식 4대 재무 지표 또는 ETF 메타 정보가 담긴 딕셔너리

    Raises:
        ValueError: 티커가 비어 있거나 공백만 있는 경우
    """
    if not isinstance(ticker, str) or not ticker.strip():
        raise ValueError("티커 심볼 또는 국내 6자리 종목코드를 입력해야 합니다.")

    return await asyncio.to_thread(_fetch_stock_fundamentals_sync, ticker, today)
