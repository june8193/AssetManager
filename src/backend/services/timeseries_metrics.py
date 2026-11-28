# -*- coding: utf-8 -*-
"""순수 in-process 시계열 수식 및 성과 지표 계산 모듈입니다.

데이터베이스 세션이나 외부 API 호출 없이 메모리 내 시계열 데이터만으로
기간 문자열 변환, 낙폭(MDD), 직전 기말 종가 기준 수익률, 스냅샷 버킷 집계,
주간 다운샘플링을 계산합니다.
"""

from __future__ import annotations

import datetime
import math
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

import pandas as pd

PERIOD_LOOKBACK_DAYS: Dict[str, int] = {
    "1W": 7,
    "1M": 30,
    "3M": 90,
    "6M": 180,
    "1Y": 365,
}


def resolve_period_range(
    period: str,
    as_of: Optional[datetime.date] = None,
) -> Tuple[datetime.date, datetime.date]:
    """기간 문자열('YTD', '1W', '1M', '3M', '6M', '1Y')을 (시작일, 종료일) 튜플로 변환합니다.

    지원하지 않는 기간 문자열은 'YTD'(당해 1월 1일~기준일)로 폴백합니다.

    Args:
        period: 조회 기간 문자열.
        as_of: 기준 종료일. 생략 시 ``datetime.date.today()``를 사용합니다.

    Returns:
        ``(start_date, end_date)`` 튜플.
    """
    end_date = as_of or datetime.date.today()
    days = PERIOD_LOOKBACK_DAYS.get(period)
    if days is not None:
        return end_date - datetime.timedelta(days=days), end_date
    return datetime.date(end_date.year, 1, 1), end_date


def compute_drawdown_series(values: Sequence[float]) -> List[float]:
    """가격 또는 자산 평가액 시계열로부터 고점 대비 낙폭(Drawdown, %) 시계열을 계산합니다.

    Args:
        values: 시점별 가격/평가액 시퀀스.

    Returns:
        각 시점의 고점 대비 낙폭(%) 목록 (0.0 이하, 소수점 둘째 자리 반올림).
    """
    drawdowns: List[float] = []
    peak = 0.0
    for val in values:
        if val > peak:
            peak = val
        dd = ((val - peak) / peak) * 100.0 if peak > 0.0 else 0.0
        drawdowns.append(round(dd, 2))
    return drawdowns


def compute_drawdown_series_from_returns(return_series: Sequence[float]) -> List[float]:
    """일별 단순 수익률(소수) 시계열로부터 누적 지수 기준 낙폭(%) 시계열을 계산합니다.

    Args:
        return_series: 일별 단순 수익률(소수, 예: 0.015는 +1.5%) 시퀀스.

    Returns:
        각 시점의 누적 낙폭(%) 목록 (0.0 이하, 소수점 둘째 자리 반올림).
    """
    if not return_series:
        return []
    index_values: List[float] = []
    index_value = 100.0
    for ret in return_series:
        index_value = index_value * (1.0 + ret)
        index_values.append(index_value)
    return compute_drawdown_series(index_values)


def compute_max_drawdown(values: Sequence[float]) -> float:
    """가격 또는 자산 평가액 시계열의 최대 낙폭(MDD, %)을 계산합니다.

    Args:
        values: 시점별 가격/평가액 시퀀스.

    Returns:
        최대 낙폭(%) 값 (0.0 이하, 소수점 둘째 자리 반올림). 빈 시퀀스면 0.0.
    """
    drawdowns = compute_drawdown_series(values)
    return min(drawdowns) if drawdowns else 0.0


def compute_period_return_from_prices(
    all_prices: Sequence[Tuple[datetime.date, float]],
    start_date: datetime.date,
    end_date: datetime.date,
) -> float:
    """직전 기말 종가 기준가 공식으로 기간 수익률(%)을 계산합니다.

    ``all_prices``(날짜 오름차순 정렬, ``close_price > 0``)에서 ``[start_date, end_date]``
    구간의 종가들을 추출한 뒤, 해당 구간 첫 거래일 직전(``date < first_date``)의
    가장 마지막 종가를 기준가로 삼습니다. 직전 기말 종가가 없으면 구간 첫 거래일 종가를
    기준가로 사용합니다.

    Args:
        all_prices: ``(price_date, close_price)`` 튜플 시퀀스 (날짜 오름차순 정렬).
        start_date: 기간 시작일(포함).
        end_date: 기간 종료일(포함).

    Returns:
        기간 수익률(%, 소수점 둘째 자리 반올림). 기간 내 유효 데이터가 없으면 0.0.
    """
    period_prices = [
        (dt, price)
        for dt, price in all_prices
        if start_date <= dt <= end_date and price > 0.0
    ]
    if not period_prices:
        return 0.0

    first_date, first_price = period_prices[0]
    end_price = period_prices[-1][1]

    prev_close: Optional[float] = None
    for dt, price in reversed(all_prices):
        if dt < first_date and price > 0.0:
            prev_close = price
            break

    base_price = prev_close if prev_close is not None else first_price
    if base_price <= 0.0:
        return 0.0
    return round(((end_price - base_price) / base_price) * 100.0, 2)


def aggregate_snapshot_stats(
    snapshots: Sequence[Any],
    granularity: Literal["yearly", "monthly", "daily"],
) -> List[Dict[str, Any]]:
    """스냅샷 목록을 연/월/일 버킷으로 집계하여 자산·추가액·수익·ROI 통계를 최신순으로 반환합니다.

    Args:
        snapshots: ``snapshot_date``, ``total_valuation``, ``period_deposit`` 속성을 가진 객체 시퀀스.
        granularity: 집계 단위 (``"yearly"``, ``"monthly"``, ``"daily"``).

    Returns:
        최신순(내림차순)으로 정렬된 버킷별 통계 딕셔너리 목록.
    """
    if not snapshots:
        return []

    key_field_map = {"yearly": "year", "monthly": "month", "daily": "date"}
    if granularity not in key_field_map:
        raise ValueError(f"Unsupported granularity: {granularity}")
    key_field = key_field_map[granularity]

    bucket_valuations: Dict[Any, Dict[datetime.date, float]] = {}
    bucket_deposits: Dict[Any, Dict[datetime.date, float]] = {}

    for snap in snapshots:
        snap_date: datetime.date = snap.snapshot_date
        if granularity == "yearly":
            bucket_key: Any = snap_date.year
        elif granularity == "monthly":
            bucket_key = snap_date.strftime("%Y-%m")
        else:
            bucket_key = snap_date

        val_map = bucket_valuations.setdefault(bucket_key, {})
        dep_map = bucket_deposits.setdefault(bucket_key, {})
        val_map[snap_date] = val_map.get(snap_date, 0.0) + snap.total_valuation
        dep_map[snap_date] = dep_map.get(snap_date, 0.0) + snap.period_deposit

    sorted_keys = sorted(bucket_valuations.keys())
    results: List[Dict[str, Any]] = []
    prev_end_assets = 0.0

    for idx, bucket_key in enumerate(sorted_keys):
        date_vals = bucket_valuations[bucket_key]
        date_deps = bucket_deposits[bucket_key]
        sorted_dates = sorted(date_vals.keys())
        latest_date = sorted_dates[-1]

        assets = date_vals[latest_date]
        contribution = sum(date_deps.values())

        if idx == 0:
            if granularity == "yearly" and len(sorted_dates) <= 1:
                prev_assets = 0.0
            else:
                first_date = sorted_dates[0]
                prev_assets = date_vals[first_date] - date_deps[first_date]
        else:
            prev_assets = prev_end_assets

        increase = assets - prev_assets
        profit = increase - contribution
        base = prev_assets + contribution
        roi = (profit / base * 100.0) if base != 0 else 0.0

        results.append({
            key_field: bucket_key,
            "contribution": contribution,
            "profit": profit,
            "roi": round(roi, 2),
            "assets": assets,
            "increase": increase,
        })
        prev_end_assets = assets

    results.reverse()
    return results


def downsample_weekly(
    rows: Sequence[Dict[str, Any]],
    start_date: datetime.date,
    end_date: datetime.date,
    date_key: str = "date",
    dropna_col: Optional[str] = None,
    min_days: int = 1095,
    min_points: int = 200,
) -> Tuple[List[Dict[str, Any]], bool]:
    """조회 기간이 3년(1095일)과 200건을 초과할 때 주간(W) 마지막 유효값으로 다운샘플링합니다.

    Args:
        rows: ``date_key``(``datetime.date``)를 포함한 딕셔너리 시퀀스.
        start_date: 조회 시작일.
        end_date: 조회 종료일.
        date_key: 날짜 필드명 (기본 ``"date"``).
        dropna_col: ``dropna(subset=[dropna_col])``에 사용할 컬럼명. ``None``이면 전체 컬럼 기준 dropna.
        min_days: 주간 다운샘플링 발동 최소 일수 (기본 1095일).
        min_points: 주간 다운샘플링 발동 최소 데이터 건수 (기본 200건).

    Returns:
        ``(sampled_rows, is_weekly)`` 튜플. 각 row의 ``date_key``는 ``datetime.date``이며 NaN은 ``None``으로 정규화됩니다.
    """
    total_days = (end_date - start_date).days
    if not rows or total_days <= min_days or len(rows) <= min_points:
        return [dict(r) for r in rows], False

    df = pd.DataFrame(list(rows))
    df[date_key] = pd.to_datetime(df[date_key])
    df.set_index(date_key, inplace=True)

    df_resampled = df.resample("W").last()
    if dropna_col is not None:
        df_resampled = df_resampled.dropna(subset=[dropna_col])
    else:
        df_resampled = df_resampled.dropna()

    sampled: List[Dict[str, Any]] = []
    for idx, row in df_resampled.iterrows():
        item: Dict[str, Any] = {date_key: idx.date()}
        for col in df_resampled.columns:
            val = row[col]
            item[col] = None if pd.isna(val) else val
        sampled.append(item)
    return sampled, True


def compute_cagr(
    start_value: float,
    end_value: float,
    start_date: datetime.date,
    end_date: datetime.date,
) -> float:
    """시작 가치와 종료 가치, 기간으로부터 기하 연평균 수익률(CAGR, %)을 계산합니다.

    Args:
        start_value: 초기 평가액 (양수).
        end_value: 최종 평가액 (양수).
        start_date: 시작일.
        end_date: 종료일.

    Returns:
        연평균 복리 수익률(%, 소수점 둘째 자리 반올림). 기간이 0일 이하이거나 값이 0 이하이면 0.0.
    """
    total_days = (end_date - start_date).days
    if total_days <= 0 or start_value <= 0.0 or end_value <= 0.0:
        return 0.0
    cagr = ((end_value / start_value) ** (365.25 / total_days) - 1.0) * 100.0
    return round(cagr, 2)


def compute_annualized_volatility(
    portfolio_values: Sequence[float],
    invested_values: Optional[Sequence[float]] = None,
    trading_days_per_year: int = 252,
) -> float:
    """일별 평가액 시계열로부터 연율화 변동성(%)을 계산합니다.

    ``invested_values``가 주어지면 일별 추가 입금(``invested[i] - invested[i-1]``)을
    제외한 순수 일별 수익률로 변동성을 계산합니다.

    Args:
        portfolio_values: 일별 포트폴리오 평가액 시퀀스.
        invested_values: 일별 누적 투자원금 시퀀스. ``None``이면 입금 보정 없이 계산합니다.
        trading_days_per_year: 연율화 계수(기본 252거래일).

    Returns:
        연율화 변동성(%, 소수점 둘째 자리 반올림). 유효 수익률이 2개 미만이면 0.0.
    """
    if len(portfolio_values) < 2:
        return 0.0

    daily_returns: List[float] = []
    for idx in range(1, len(portfolio_values)):
        prev_val = portfolio_values[idx - 1]
        curr_val = portfolio_values[idx]
        if prev_val <= 0.0:
            continue
        deposit = 0.0
        if invested_values is not None:
            deposit = invested_values[idx] - invested_values[idx - 1]
        daily_returns.append((curr_val - prev_val - deposit) / prev_val)

    if len(daily_returns) < 2:
        return 0.0

    mean_ret = sum(daily_returns) / len(daily_returns)
    variance = sum((r - mean_ret) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
    return round(math.sqrt(variance * trading_days_per_year) * 100.0, 2)
