# -*- coding: utf-8 -*-
"""순수 in-process 백테스트 코어(simulation_backtest) 단위 테스트."""

import datetime
import pytest

from src.backend.services.simulation_backtest import (
    BacktestConfig,
    calculate_period_stats,
    compute_sp500_drawdowns,
    filter_chart_indices,
    is_scheduled_rebalance_day,
    run_backtest_core,
    summarize_backtest_result,
)


def test_is_scheduled_rebalance_day_includes_last_trading_day_correction():
    """중간 거래일과 마지막 거래일 말일/금요일 보정 규칙이 일관되게 적용된다."""
    dates = [
        datetime.date(2025, 1, 2),
        datetime.date(2025, 1, 31),  # 월 경계
        datetime.date(2025, 2, 3),
        datetime.date(2025, 2, 10),  # 같은 달
        datetime.date(2025, 5, 30),  # 마지막 날: 금요일, 다음 월요일 2025-06-02 (월말)
    ]

    assert is_scheduled_rebalance_day(dates, 0, "monthly") is False
    assert is_scheduled_rebalance_day(dates, 1, "monthly") is True
    assert is_scheduled_rebalance_day(dates, 2, "monthly") is False
    assert is_scheduled_rebalance_day(dates, 4, "monthly") is True
    assert is_scheduled_rebalance_day(dates, 4, "none") is False

    # 연말 금요일 보정 (2023-12-29 금요일 -> 다음 월요일 2024-01-01)
    year_end_dates = [
        datetime.date(2023, 12, 28),
        datetime.date(2023, 12, 29),
    ]
    assert is_scheduled_rebalance_day(year_end_dates, 1, "yearly") is True

    # 월 중간 마지막 날은 보정 대상 아님
    mid_month_dates = [
        datetime.date(2025, 1, 14),
        datetime.date(2025, 1, 15),
    ]
    assert is_scheduled_rebalance_day(mid_month_dates, 1, "monthly") is False


def test_run_backtest_core_lump_sum_and_recurring_consistency():
    """거치식과 적립식이 단일 백테스트 코어에서 일관된 규칙으로 실행된다."""
    dates = [
        datetime.date(2025, 1, 1),
        datetime.date(2025, 12, 31),
        datetime.date(2026, 1, 1),
        datetime.date(2026, 12, 31),
    ]
    prices = [100.0, 110.0, 110.0, 121.0]

    # 거치식: 100 -> 110 -> 121 (21% 수익)
    lump_cfg = BacktestConfig(
        dates=dates,
        close_prices=prices,
        base_stock_ratio=100.0,
        rebalancing="yearly",
        mode="lump_sum",
        strategy_type="regular",
    )
    lump = run_backtest_core(lump_cfg)
    assert lump.portfolio_values[-1] == pytest.approx(121.0)
    assert lump.invested_values[-1] == pytest.approx(100.0)

    # 적립식: 매년 20,000,000원 -> 46,200,000원 (원금 40,000,000원)
    rec_cfg = BacktestConfig(
        dates=dates,
        close_prices=prices,
        base_stock_ratio=100.0,
        rebalancing="yearly",
        mode="recurring",
        strategy_type="regular",
        annual_deposit=20000000.0,
    )
    rec = run_backtest_core(rec_cfg)
    assert rec.invested_values[-1] == pytest.approx(40000000.0)
    assert rec.portfolio_values[-1] == pytest.approx(46200000.0)

    summary = summarize_backtest_result(name="주식 100%", result=rec, config=rec_cfg)
    lump_summary = summarize_backtest_result(name="주식 100%", result=lump, config=lump_cfg)
    # 적립식 CAGR은 동일 전략 거치식 CAGR과 정확히 일치해야 함
    assert summary["cagr"] == lump_summary["cagr"]
    assert summary["final_valuation"] == 46200000.0
    assert summary["total_invested"] == 40000000.0
    assert summary["total_interest"] == 6200000.0


def test_run_backtest_core_dynamic_strategy_events_and_period_stats():
    """동적 리밸런싱 코어가 공포 티어 발동 및 마지막 날 정기 복귀 이벤트를 기록한다."""
    dates = [
        datetime.date(2025, 1, 2),
        datetime.date(2025, 1, 3),
        datetime.date(2025, 1, 6),
        datetime.date(2025, 1, 31),
    ]
    prices = [100.0, 88.0, 78.0, 95.0]
    vix = [15.0, 26.0, 32.0, 18.0]
    tiers = [
        {"tier": 1, "dd_threshold": -10.0, "vix_threshold": 25.0, "target_stock_ratio": 75.0},
        {"tier": 2, "dd_threshold": -20.0, "vix_threshold": 30.0, "target_stock_ratio": 90.0},
    ]

    drawdowns = compute_sp500_drawdowns(prices, initial_peak=100.0)
    assert drawdowns == [0.0, -12.0, -22.0, -5.0]

    dyn = run_backtest_core(
        BacktestConfig(
            dates=dates,
            close_prices=prices,
            base_stock_ratio=60.0,
            rebalancing="monthly",
            mode="lump_sum",
            strategy_type="dynamic",
            tiers=tiers,
            drawdowns=drawdowns,
            vix_series=vix,
        )
    )
    assert len(dyn.rebalancing_events) == 3
    assert [e["event_code"] for e in dyn.rebalancing_events] == ["PANIC_BUY", "PANIC_BUY", "RECOVERY"]
    assert dyn.rebalancing_events[-1]["date"] == "2025-01-31"

    yearly, monthly = calculate_period_stats(dyn, is_recurring=False)
    assert len(yearly) == 1
    assert len(monthly) == 1
    assert filter_chart_indices(dates, "5Y") == [0, 1, 2, 3]
    assert filter_chart_indices(dates, "10Y") == [0, 3]
