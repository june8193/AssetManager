# -*- coding: utf-8 -*-
"""yfinance를 사용하여 한·미 종목의 차기 실적발표 예정일과 최근 분기 핵심 재무를 마크다운으로 출력하는 CLI 스크립트입니다."""

import argparse
from datetime import date, datetime, timezone
import io
import math
import re
import sys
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
        value: 금액 수치 (None이면 결측 안내 반환)
        currency: 통화 코드 (예: 'USD', 'KRW')

    Returns:
        포맷팅된 금액 문자열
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


def _sorted_columns(df: pd.DataFrame) -> list[Any]:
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


def _format_metric_line(
    label: str,
    series: dict[Any, float | None],
    cols: list[Any],
    currency: str,
) -> str:
    """단일 재무 지표의 마크다운 불릿 라인을 생성합니다."""
    if not cols or not series:
        return f"  - {label}: 정보 없음"

    curr_val = series.get(cols[0])
    amount_str = _format_amount(curr_val, currency)
    if curr_val is None:
        return f"  - {label}: 정보 없음"

    growth = ""
    if len(cols) >= 5:
        growth = _format_growth(curr_val, series.get(cols[4]), "YoY")
    if not growth and len(cols) >= 2:
        growth = _format_growth(curr_val, series.get(cols[1]), "QoQ")

    if growth:
        return f"  - {label}: {amount_str} ({growth})"
    return f"  - {label}: {amount_str}"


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
        raw_symbol: 사용자 입력 티커 또는 6자리 종목코드 (예: 'GOOGL', '005930', '005930.KS')

    Returns:
        (해석된 심볼 문자열, yf.Ticker 인스턴스) 튜플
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


def fetch_stock_fundamentals(
    raw_symbol: str,
    today: date | None = None,
) -> dict[str, Any]:
    """지정 종목의 차기 실적발표 예정일과 최근 분기 핵심 재무 지표를 수집합니다.

    Args:
        raw_symbol: 미국 티커 또는 국내 6자리 종목코드
        today: 기준 날짜 (테스트 주입용, 기본값: 오늘)

    Returns:
        종목 메타 정보, 차기 실적발표일, 최근 분기 지표가 담긴 딕셔너리
    """
    ref_today = today or date.today()
    symbol, ticker_obj = resolve_ticker_symbol(raw_symbol)

    raw_info = _safe_getattr(ticker_obj, "info", {})
    info: dict[str, Any] = raw_info if isinstance(raw_info, dict) else {}

    name = info.get("longName") or info.get("shortName") or symbol
    quote_type = str(info.get("quoteType") or "UNKNOWN").upper()
    currency = str(info.get("financialCurrency") or info.get("currency") or "").upper()

    if quote_type == "ETF":
        return {
            "symbol": symbol,
            "name": name,
            "quote_type": "ETF",
            "currency": currency,
            "category": info.get("category") or "",
            "expense_ratio": _safe_float(
                info.get("annualReportExpenseRatio") or info.get("netExpenseRatio")
            ),
            "total_assets": _safe_float(info.get("totalAssets")),
            "dividend_yield": _safe_float(info.get("yield") or info.get("dividendYield")),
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

    return {
        "symbol": symbol,
        "name": name,
        "quote_type": quote_type,
        "currency": currency,
        "next_earnings_date": next_earnings,
        "latest_quarter": latest_quarter,
        "income_cols": income_cols,
        "cashflow_cols": cashflow_cols,
        "revenue": _extract_row_series(income_df, income_cols, _REVENUE_KEYS),
        "operating_income": _extract_row_series(income_df, income_cols, _OP_INCOME_KEYS),
        "net_income": _extract_row_series(income_df, income_cols, _NET_INCOME_KEYS),
        "fcf": _extract_fcf_series(cashflow_df, cashflow_cols),
    }


def format_stock_fundamentals(data: dict[str, Any]) -> str:
    """수집된 종목 펀더멘털 데이터를 표 서식 없는 마크다운 불릿 리스트로 포맷팅합니다.

    Args:
        data: fetch_stock_fundamentals 반환 딕셔너리

    Returns:
        마크다운 불릿 리스트 문자열
    """
    symbol = data["symbol"]
    name = data["name"]
    quote_type = data["quote_type"]
    currency = data.get("currency") or "미확인"

    if quote_type == "ETF":
        lines = [
            f"- 종목: {name} (`{symbol}`) (자산유형: ETF, 통화: {currency})",
            "- 안내: ETF는 기업 재무제표 및 실적발표 일정 비대상 자산입니다.",
        ]
        if data.get("category"):
            lines.append(f"  - 카테고리: {data['category']}")
        if data.get("expense_ratio") is not None:
            lines.append(f"  - 운용보수: {data['expense_ratio'] * 100:.2f}%")
        if data.get("total_assets") is not None:
            lines.append(
                f"  - 순자산(AUM): {_format_amount(data['total_assets'], data.get('currency', ''))}"
            )
        if data.get("dividend_yield") is not None:
            dy = data["dividend_yield"]
            dy_pct = dy * 100 if dy < 1 else dy
            lines.append(f"  - 배당수익률: {dy_pct:.2f}%")
        return "\n".join(lines)

    quarter_label = data["latest_quarter"] or "최근 분기 정보 없음"
    lines = [
        f"- 종목: {name} (`{symbol}`) (자산유형: {quote_type}, 통화: {currency})",
        f"- 차기 실적발표 예정일: {data['next_earnings_date']}",
        f"- 최근 분기 핵심 실적 ({quarter_label} 기준)",
        _format_metric_line("매출액", data["revenue"], data["income_cols"], data["currency"]),
        _format_metric_line(
            "영업이익", data["operating_income"], data["income_cols"], data["currency"]
        ),
        _format_metric_line("순이익", data["net_income"], data["income_cols"], data["currency"]),
        _format_metric_line(
            "잉여현금흐름(FCF)", data["fcf"], data["cashflow_cols"], data["currency"]
        ),
    ]
    return "\n".join(lines)


def run_query_stock_fundamentals(
    symbol: str,
    today: date | None = None,
) -> None:
    """종목 펀더멘털 스냅샷을 조회하여 표준 출력에 마크다운 불릿으로 출력합니다.

    Args:
        symbol: 미국 티커 또는 국내 6자리 종목코드
        today: 기준 날짜 (테스트 주입용)
    """
    try:
        data = fetch_stock_fundamentals(symbol, today=today)
        print(format_stock_fundamentals(data))
    except Exception as err:
        print(f"Error querying stock fundamentals ({symbol}): {err}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    """CLI 메인 진입점 함수입니다."""
    if sys.platform == "win32" and "pytest" not in sys.modules:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Query next earnings date and latest quarterly fundamentals for a US or KR stock."
    )
    parser.add_argument("symbol_pos", nargs="?", help="Target ticker symbol or 6-digit KR code")
    parser.add_argument("--ticker", "-t", dest="symbol_opt", help="Target ticker symbol or 6-digit KR code")
    args = parser.parse_args()

    target_symbol = args.symbol_opt or args.symbol_pos
    if not target_symbol:
        parser.error("티커 심볼 또는 국내 6자리 종목코드를 지정해야 합니다.")

    run_query_stock_fundamentals(target_symbol)


if __name__ == "__main__":
    main()
