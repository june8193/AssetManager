# -*- coding: utf-8 -*-
"""순수 in-process 자산배분 백테스트 코어 및 기간 통계 계산 모듈입니다.

데이터베이스 세션 없이 날짜·종가·VIX 시계열만으로 거치식, 적립식, 동적 리밸런싱,
단순 보유 전략을 단일 파라미터화 루프로 실행하고 일관된 성과 지표와 기간별 통계를 산출합니다.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from src.backend.services.timeseries_metrics import (
    compute_annualized_volatility,
    compute_cagr,
    compute_max_drawdown,
)

RebalancingCycle = Literal["monthly", "yearly", "none"]
InvestmentMode = Literal["lump_sum", "recurring"]
StrategyType = Literal["regular", "dynamic", "buy_and_hold"]


@dataclass(frozen=True)
class BacktestConfig:
    """단일 백테스트 시나리오 실행에 필요한 입력 파라미터 묶음입니다."""

    dates: Sequence[datetime.date]
    close_prices: Sequence[float]
    base_stock_ratio: float
    rebalancing: RebalancingCycle = "monthly"
    mode: InvestmentMode = "lump_sum"
    strategy_type: StrategyType = "regular"
    annual_deposit: float = 0.0
    initial_capital: float = 100.0
    tiers: Optional[Sequence[Dict[str, Any]]] = None
    drawdowns: Optional[Sequence[float]] = None
    vix_series: Optional[Sequence[float]] = None


@dataclass
class BacktestResult:
    """단일 백테스트 코어 실행 결과를 담는 데이터 클래스입니다."""

    dates: List[datetime.date] = field(default_factory=list)
    portfolio_values: List[float] = field(default_factory=list)
    invested_values: List[float] = field(default_factory=list)
    rebalancing_events: List[Dict[str, Any]] = field(default_factory=list)


def _rebalance_position(
    total_value: float,
    target_stock_ratio: float,
    close_price: float,
) -> Tuple[float, float, float]:
    """총 평가액을 목표 주식 비중에 맞게 주식 평가액, 현금, 보유 수량으로 분할합니다.

    Args:
        total_value: 현재 포트폴리오 총 평가액.
        target_stock_ratio: 목표 주식 비중(0~100).
        close_price: 기준 거래일 종가.

    Returns:
        ``(주식 평가액, 현금, 보유 수량)`` 튜플.
    """
    stock_val = total_value * (target_stock_ratio / 100.0)
    cash = total_value - stock_val
    qty = stock_val / close_price if close_price > 0.0 else 0.0
    return stock_val, cash, qty


def is_scheduled_rebalance_day(
    dates: Sequence[datetime.date],
    index: int,
    rebalancing: RebalancingCycle,
) -> bool:
    """정기 리밸런싱 점검일 여부를 판정합니다(마지막 거래일 말일/금요일 보정 포함).

    Args:
        dates: 오름차순 정렬된 거래일 시퀀스.
        index: 현재 거래일 인덱스.
        rebalancing: 리밸런싱 주기 (``"monthly"``, ``"yearly"``, ``"none"``).

    Returns:
        정기 리밸런싱 점검일이면 ``True``, 아니면 ``False``.
    """
    if rebalancing not in ("monthly", "yearly") or not dates:
        return False

    curr_date = dates[index]
    if index < len(dates) - 1:
        next_date = dates[index + 1]
        if rebalancing == "monthly":
            return curr_date.month != next_date.month
        return curr_date.year != next_date.year

    # 마지막 거래일은 다음 거래일이 없으므로 달력상 말일 또는 월말/연말 직전 금요일을 보정합니다.
    next_day = curr_date + datetime.timedelta(days=1)
    is_friday = curr_date.weekday() == 4
    next_monday = curr_date + datetime.timedelta(days=3)

    if rebalancing == "monthly":
        return (next_day.month != curr_date.month) or (
            is_friday and next_monday.month != curr_date.month
        )
    return (next_day.year != curr_date.year) or (
        is_friday and next_monday.year != curr_date.year
    )


def compute_sp500_drawdowns(
    close_prices: Sequence[float],
    initial_peak: float = 0.0,
) -> List[float]:
    """초기 역사적 최고가(ATH)를 반영해 일별 고점 대비 낙폭(%) 시계열을 계산합니다.

    Args:
        close_prices: 일별 종가 시퀀스.
        initial_peak: 시뮬레이션 시작일 이전의 역사적 최고가.

    Returns:
        각 거래일의 고점 대비 낙폭(%) 목록.
    """
    peak = initial_peak
    drawdowns: List[float] = []
    for price in close_prices:
        if price > peak:
            peak = price
        dd = ((price - peak) / peak) * 100.0 if peak > 0.0 else 0.0
        drawdowns.append(dd)
    return drawdowns


def _match_fear_tier(
    sorted_tiers: Sequence[Dict[str, Any]],
    drawdown: float,
    vix: float,
) -> Optional[Dict[str, Any]]:
    """목표 비중 내림차순 티어 목록에서 현재 낙폭·VIX 조건에 맞는 최상위 티어를 찾습니다.

    Args:
        sorted_tiers: ``target_stock_ratio`` 내림차순으로 정렬된 티어 목록.
        drawdown: 현재 고점 대비 낙폭(%).
        vix: 현재 VIX 지수 값.

    Returns:
        조건을 만족하는 최상위 티어 딕셔너리 또는 ``None``.
    """
    for tier in sorted_tiers:
        if drawdown <= tier.get("dd_threshold", 0.0) and vix >= tier.get("vix_threshold", 0.0):
            return tier
    return None


def run_backtest_core(config: BacktestConfig) -> BacktestResult:
    """거치식·적립식·동적 리밸런싱·단순 보유를 단일 루프로 실행하는 백테스트 코어입니다.

    Args:
        config: 시계열·비중·리밸런싱·전략 설정을 담은 ``BacktestConfig``.

    Returns:
        일별 평가액·투자원금·리밸런싱 이벤트를 포함한 ``BacktestResult``.
    """
    if not config.dates or not config.close_prices:
        return BacktestResult()

    is_recurring = config.mode == "recurring"
    curr_target_ratio = (
        100.0 if config.strategy_type == "buy_and_hold" else float(config.base_stock_ratio)
    )
    sorted_tiers = (
        sorted(config.tiers, key=lambda x: x.get("target_stock_ratio", 0.0), reverse=True)
        if config.tiers
        else []
    )

    portfolio_values: List[float] = []
    invested_values: List[float] = []
    portfolio_dates: List[datetime.date] = []
    rebalancing_events: List[Dict[str, Any]] = []

    p_val = 0.0
    invested = 0.0
    qty = 0.0
    cash = 0.0

    for t, (curr_date, curr_price) in enumerate(zip(config.dates, config.close_prices)):
        is_deposit_day = t == 0 or (is_recurring and curr_date.year != config.dates[t - 1].year)

        if is_deposit_day:
            dep_amount = config.annual_deposit if is_recurring else config.initial_capital
            p_val += dep_amount
            invested += dep_amount
            stock_val, cash, qty = _rebalance_position(p_val, curr_target_ratio, curr_price)
        else:
            stock_val = qty * curr_price
            p_val = stock_val + cash

        is_scheduled_rebal = is_scheduled_rebalance_day(config.dates, t, config.rebalancing)

        if config.strategy_type == "dynamic":
            curr_dd = config.drawdowns[t] if config.drawdowns is not None else 0.0
            curr_vix = config.vix_series[t] if config.vix_series is not None else 20.0
            matching_tier = _match_fear_tier(sorted_tiers, curr_dd, curr_vix)

            if matching_tier is not None:
                tier_target = float(matching_tier.get("target_stock_ratio", curr_target_ratio))
                if tier_target > curr_target_ratio:
                    old_ratio = (stock_val / p_val * 100.0) if p_val > 0.0 else curr_target_ratio
                    curr_target_ratio = tier_target
                    stock_val, cash, qty = _rebalance_position(p_val, curr_target_ratio, curr_price)

                    tier_num = matching_tier.get("tier", 1)
                    rebalancing_events.append({
                        "date": curr_date.isoformat(),
                        "event_type": f"공포 단계 발동 (티어 {tier_num})",
                        "event_code": "PANIC_BUY",
                        "tier": tier_num,
                        "sp500_price": round(curr_price, 2),
                        "drawdown": round(curr_dd, 2),
                        "vix": round(curr_vix, 2),
                        "old_stock_ratio": round(old_ratio, 1),
                        "new_stock_ratio": round(curr_target_ratio, 1),
                    })
                elif is_scheduled_rebal:
                    stock_val, cash, qty = _rebalance_position(p_val, curr_target_ratio, curr_price)
            elif is_scheduled_rebal:
                old_ratio = (stock_val / p_val * 100.0) if p_val > 0.0 else curr_target_ratio
                had_expanded = curr_target_ratio != config.base_stock_ratio
                curr_target_ratio = float(config.base_stock_ratio)
                stock_val, cash, qty = _rebalance_position(p_val, curr_target_ratio, curr_price)

                if had_expanded:
                    rebalancing_events.append({
                        "date": curr_date.isoformat(),
                        "event_type": "정기 복귀",
                        "event_code": "RECOVERY",
                        "tier": None,
                        "sp500_price": round(curr_price, 2),
                        "drawdown": round(curr_dd, 2),
                        "vix": round(curr_vix, 2),
                        "old_stock_ratio": round(old_ratio, 1),
                        "new_stock_ratio": round(curr_target_ratio, 1),
                    })
        elif config.strategy_type == "regular" and is_scheduled_rebal:
            stock_val, cash, qty = _rebalance_position(p_val, curr_target_ratio, curr_price)

        portfolio_values.append(p_val)
        invested_values.append(invested)
        portfolio_dates.append(curr_date)

    return BacktestResult(
        dates=portfolio_dates,
        portfolio_values=portfolio_values,
        invested_values=invested_values,
        rebalancing_events=rebalancing_events,
    )


def summarize_backtest_result(
    name: str,
    result: BacktestResult,
    config: BacktestConfig,
) -> Dict[str, Any]:
    """백테스트 결과로부터 CAGR, MDD, 변동성 및 누적 수익률 요약을 일관되게 산출합니다.

    적립식 모드에서는 추가 입금 현금흐름의 왜곡을 배제하고 자산배분 자체의 기하 연평균
    수익률을 구하기 위해 동일 전략 파라미터의 거치식(``initial_capital=100.0``) 백테스트 코어를
    재사용해 CAGR을 계산합니다.

    Args:
        name: 시나리오 표시 이름.
        result: ``run_backtest_core`` 실행 결과.
        config: 시나리오 실행에 사용된 ``BacktestConfig``.

    Returns:
        CAGR, MDD, 변동성, 누적 수익률·평가액·투자원금·수익금 요약 딕셔너리.
    """
    final_val = result.portfolio_values[-1]
    total_invested = result.invested_values[-1]
    total_interest = final_val - total_invested
    final_return = (
        round(((final_val - total_invested) / total_invested) * 100.0, 2)
        if total_invested > 0.0
        else 0.0
    )

    is_recurring = config.mode == "recurring"
    if is_recurring:
        lump_config = replace(config, mode="lump_sum", annual_deposit=0.0, initial_capital=100.0)
        lump_result = run_backtest_core(lump_config)
        cagr_end_val = lump_result.portfolio_values[-1]
        cagr_start_val = 100.0
    else:
        cagr_end_val = final_val
        cagr_start_val = total_invested if total_invested > 0.0 else 100.0

    cagr = compute_cagr(
        start_value=cagr_start_val,
        end_value=cagr_end_val,
        start_date=result.dates[0],
        end_date=result.dates[-1],
    )
    mdd = compute_max_drawdown(result.portfolio_values)
    volatility = compute_annualized_volatility(
        result.portfolio_values,
        invested_values=result.invested_values if is_recurring else None,
    )

    return {
        "name": name,
        "stock_ratio": (
            100.0 if config.strategy_type == "buy_and_hold" else float(config.base_stock_ratio)
        ),
        "cagr": cagr,
        "mdd": mdd,
        "volatility": volatility,
        "final_return": final_return,
        "final_valuation": round(final_val, 2),
        "total_invested": round(total_invested, 2),
        "total_interest": round(total_interest, 2),
    }


def filter_chart_indices(dates: Sequence[datetime.date], period: str) -> List[int]:
    """차트 렌더링 성능을 위해 기간별로 주별(5Y) 또는 월별(10Y+) 샘플링 인덱스를 추출합니다.

    Args:
        dates: 오름차순 정렬된 거래일 시퀀스.
        period: 조회 기간 문자열 (``"5Y"``, ``"10Y"``, ``"20Y"``, ``"30Y"``, ``"ALL"``).

    Returns:
        차트에 포함할 거래일 인덱스 오름차순 목록.
    """
    if not dates:
        return []

    chart_indices: List[int] = []
    last_idx = len(dates) - 1
    for t, curr_date in enumerate(dates):
        if t == 0 or t == last_idx:
            chart_indices.append(t)
            continue

        next_date = dates[t + 1]
        if period == "5Y":
            if curr_date.isocalendar()[1] != next_date.isocalendar()[1]:
                chart_indices.append(t)
        elif curr_date.month != next_date.month:
            chart_indices.append(t)

    return sorted(set(chart_indices))


def _build_period_stat_rows(
    grouped: Dict[Any, List[Tuple[datetime.date, float, float]]],
    is_recurring: bool,
    is_monthly: bool,
) -> List[Dict[str, Any]]:
    """연도별 또는 월별 그룹 데이터로부터 기간별 수익률·MDD·평가액 통계를 최신순으로 생성합니다.

    Args:
        grouped: 연도 또는 ``(연, 월)`` 키로 묶인 ``(거래일, 평가액, 투자원금)`` 목록.
        is_recurring: 적립식 모드 여부.
        is_monthly: 월별 통계 생성 여부(``False``면 연도별).

    Returns:
        최신순(내림차순) 정렬된 기간별 통계 딕셔너리 목록.
    """
    stats: List[Dict[str, Any]] = []
    sorted_keys = sorted(grouped.keys())

    for idx, key in enumerate(sorted_keys):
        rows = grouped[key]
        end_val = rows[-1][1]
        end_inv = rows[-1][2]

        if idx > 0:
            prev_key = sorted_keys[idx - 1]
            start_val = grouped[prev_key][-1][1]
            start_inv = grouped[prev_key][-1][2]
        else:
            start_val = 0.0 if is_recurring else 100.0
            start_inv = 0.0 if is_recurring else 100.0

        if is_recurring:
            deposit = end_inv - start_inv
            period_interest = end_val - start_val - deposit
            denominator = start_val + deposit
            period_return = ((end_val - denominator) / denominator) * 100.0 if denominator > 0.0 else 0.0
            cum_interest = end_val - end_inv
            cum_return = (cum_interest / end_inv) * 100.0 if end_inv > 0.0 else 0.0
        else:
            period_interest = end_val - start_val
            period_return = ((end_val - start_val) / start_val) * 100.0 if start_val > 0.0 else 0.0
            cum_interest = end_val - 100.0
            cum_return = ((end_val - 100.0) / 100.0) * 100.0

        period_mdd = compute_max_drawdown([val for _, val, _ in rows])
        item: Dict[str, Any] = (
            {"year": key[0], "month": key[1], "month_return": round(period_return, 2)}
            if is_monthly
            else {"year": key, "year_return": round(period_return, 2)}
        )
        item.update({
            "cumulative_return": round(cum_return, 2),
            "mdd": period_mdd,
            "valuation": round(end_val, 2),
            "invested": round(end_inv, 2),
            "interest": round(cum_interest, 2),
            "annual_interest": round(period_interest, 2),
        })
        stats.append(item)

    stats.reverse()
    return stats


def calculate_period_stats(
    result: BacktestResult,
    is_recurring: bool,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """백테스트 결과로부터 연도별 및 월별 성과·MDD 통계를 계산합니다.

    Args:
        result: 일별 날짜·평가액·투자원금을 포함한 ``BacktestResult``.
        is_recurring: 적립식 모드 여부.

    Returns:
        ``(연도별 통계 목록, 월별 통계 목록)`` 튜플.
    """
    yearly_groups: Dict[int, List[Tuple[datetime.date, float, float]]] = {}
    monthly_groups: Dict[Tuple[int, int], List[Tuple[datetime.date, float, float]]] = {}

    for dt, val, inv in zip(result.dates, result.portfolio_values, result.invested_values):
        yearly_groups.setdefault(dt.year, []).append((dt, val, inv))
        monthly_groups.setdefault((dt.year, dt.month), []).append((dt, val, inv))

    yearly_stats = _build_period_stat_rows(yearly_groups, is_recurring=is_recurring, is_monthly=False)
    monthly_stats = _build_period_stat_rows(monthly_groups, is_recurring=is_recurring, is_monthly=True)
    return yearly_stats, monthly_stats
