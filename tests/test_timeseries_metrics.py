# -*- coding: utf-8 -*-
"""순수 in-process 시계열 수식 모듈(timeseries_metrics) 단위 테스트."""

import datetime
import pytest

from src.backend.services.timeseries_metrics import (
    aggregate_snapshot_stats,
    compute_annualized_volatility,
    compute_cagr,
    compute_drawdown_series,
    compute_drawdown_series_from_returns,
    compute_max_drawdown,
    compute_period_return_from_prices,
    downsample_weekly,
    resolve_period_range,
)


def test_resolve_period_range_supported_periods():
    """기간 문자열(YTD, 1W, 1M, 3M, 6M, 1Y)과 알 수 없는 기간의 시작/종료일을 반환한다."""
    as_of = datetime.date(2026, 6, 15)

    assert resolve_period_range("YTD", as_of=as_of) == (datetime.date(2026, 1, 1), as_of)
    assert resolve_period_range("1W", as_of=as_of) == (datetime.date(2026, 6, 8), as_of)
    assert resolve_period_range("1M", as_of=as_of) == (datetime.date(2026, 5, 16), as_of)
    assert resolve_period_range("3M", as_of=as_of) == (datetime.date(2026, 3, 17), as_of)
    assert resolve_period_range("6M", as_of=as_of) == (datetime.date(2025, 12, 17), as_of)
    assert resolve_period_range("1Y", as_of=as_of) == (datetime.date(2025, 6, 15), as_of)
    # 미지원 문자열은 YTD로 폴백
    assert resolve_period_range("UNKNOWN", as_of=as_of) == (datetime.date(2026, 1, 1), as_of)


def test_compute_drawdown_series_and_max_drawdown():
    """가격 시계열로부터 낙폭(%) 시계열과 최대 낙폭(MDD)을 정확히 계산한다."""
    prices = [1000.0, 1200.0, 900.0, 1020.0, 1050.0, 1300.0, 1170.0]
    # 1000 -> peak 1000, dd 0.0
    # 1200 -> peak 1200, dd 0.0
    # 900  -> peak 1200, dd -25.0
    # 1020 -> peak 1200, dd -15.0
    # 1050 -> peak 1200, dd -12.5
    # 1300 -> peak 1300, dd 0.0
    # 1170 -> peak 1300, dd -10.0
    assert compute_drawdown_series(prices) == [0.0, 0.0, -25.0, -15.0, -12.5, 0.0, -10.0]
    assert compute_max_drawdown(prices) == -25.0
    assert compute_drawdown_series([]) == []
    assert compute_max_drawdown([]) == 0.0


def test_compute_drawdown_series_from_returns():
    """일별 단순 수익률(소수) 시계열로부터 누적 지수 기준 낙폭(%) 시계열을 계산한다."""
    # 100 -> +20% (120) -> -25% (90) -> +10% (99)
    returns = [0.20, -0.25, 0.10]
    assert compute_drawdown_series_from_returns(returns) == [0.0, -25.0, -17.5]
    assert compute_drawdown_series_from_returns([]) == []


def test_compute_period_return_from_prices_uses_prev_period_close():
    """직전 기말 종가가 존재하면 당기 첫 거래일 종가가 아닌 직전 기말 종가를 기준가로 사용한다."""
    prices = [
        (datetime.date(2024, 12, 30), 100.0),  # 직전 기말 종가
        (datetime.date(2025, 1, 2), 110.0),    # 당기 첫 거래일 (기준가가 아님!)
        (datetime.date(2025, 1, 31), 120.0),   # 당기 말 종가
    ]
    # (120 - 100) / 100 * 100 = 20.0% (당기 첫날 110 기준이면 9.09%로 틀림)
    assert compute_period_return_from_prices(
        prices,
        start_date=datetime.date(2025, 1, 1),
        end_date=datetime.date(2025, 1, 31),
    ) == 20.0

    # 직전 기말 종가가 없으면 당기 첫 거래일 종가를 기준가로 사용
    assert compute_period_return_from_prices(
        prices[1:],
        start_date=datetime.date(2025, 1, 1),
        end_date=datetime.date(2025, 1, 31),
    ) == 9.09

    # 기간 내 데이터가 없으면 0.0
    assert compute_period_return_from_prices(
        prices,
        start_date=datetime.date(2025, 2, 1),
        end_date=datetime.date(2025, 2, 28),
    ) == 0.0


@pytest.mark.asyncio
async def test_market_analysis_and_benchmark_comparison_match(db_session):
    """시장분석 비교표와 벤치마크 비교표가 동일 연도·월에서 같은 직전 기말 종가 기준 지수 수익률을 반환한다."""
    from src.backend.models import Account, AccountSnapshot, HistoricalPrice, User
    from src.backend.market import FakeMarketAdapter, MarketCalendar, MarketDataProvider
    from src.backend.services.benchmark_service import BenchmarkService
    from src.backend.services.market_analysis_service import MarketAnalysisService

    user = User(name="Compare User")
    db_session.add(user)
    db_session.commit()
    acc = Account(user_id=user.id, name="Main", provider="Test")
    db_session.add(acc)
    db_session.commit()

    # 2024년 말과 2025년 1~2월 스냅샷
    db_session.add_all([
        AccountSnapshot(account_id=acc.id, snapshot_date=datetime.date(2024, 12, 30), period_deposit=1000.0, total_valuation=1000.0),
        AccountSnapshot(account_id=acc.id, snapshot_date=datetime.date(2025, 1, 31), period_deposit=0.0, total_valuation=1100.0),
        AccountSnapshot(account_id=acc.id, snapshot_date=datetime.date(2025, 2, 28), period_deposit=0.0, total_valuation=1150.0),
    ])

    # 4대 지수 시세: 2024-12-30(100), 2025-01-02(105 - 연초 첫날 점프), 2025-01-31(120), 2025-02-28(108)
    for ticker in ["^KS11", "^KQ11", "^GSPC", "^IXIC"]:
        db_session.add_all([
            HistoricalPrice(ticker=ticker, price_date=datetime.date(2024, 12, 30), close_price=100.0),
            HistoricalPrice(ticker=ticker, price_date=datetime.date(2025, 1, 2), close_price=105.0),
            HistoricalPrice(ticker=ticker, price_date=datetime.date(2025, 1, 31), close_price=120.0),
            HistoricalPrice(ticker=ticker, price_date=datetime.date(2025, 2, 28), close_price=108.0),
        ])
    db_session.commit()

    provider = MarketDataProvider(
        db=db_session,
        calendar=MarketCalendar(),
        kr_adapter=FakeMarketAdapter(),
        us_adapter=FakeMarketAdapter(),
    )
    bench_svc = BenchmarkService(db_session, provider=provider)
    market_svc = MarketAnalysisService(db_session)
    market_svc.benchmark_service = bench_svc

    bench_tables = await bench_svc.get_comparison_tables()
    market_table = await market_svc.get_index_comparison_table()
    market_stats = await market_svc.get_monthly_and_yearly_stats(
        "^KS11", datetime.date(2025, 1, 1), datetime.date(2025, 2, 28)
    )

    # 2025년 연간 수익률: (108 - 100) / 100 = 8.0% (양쪽 모두 일치해야 함)
    bench_2025 = next(r for r in bench_tables["yearly"] if r["year"] == 2025)
    market_2025 = next(r for r in market_table if r["year"] == 2025)
    assert bench_2025["kospi"] == 8.0
    assert market_2025["kospi"] == 8.0

    # 2025-01 월간 수익률: (120 - 100) / 100 = 20.0%
    bench_jan = next(r for r in bench_tables["monthly"] if r["month"] == "2025-01")
    market_jan = next(m for m in market_stats["monthly"] if m["year"] == 2025 and m["month"] == 1)
    assert bench_jan["kospi"] == 20.0
    assert market_jan["return_rate"] == 20.0

    # 2025-02 월간 수익률: (108 - 120) / 120 = -10.0%
    bench_feb = next(r for r in bench_tables["monthly"] if r["month"] == "2025-02")
    market_feb = next(m for m in market_stats["monthly"] if m["year"] == 2025 and m["month"] == 2)
    assert bench_feb["kospi"] == -10.0
    assert market_feb["return_rate"] == -10.0


def test_aggregate_snapshot_stats_yearly_monthly_daily():
    """연/월/일 스냅샷 수익률 버킷 집계가 일관된 순수 함수로 동작한다."""
    from types import SimpleNamespace

    snapshots = [
        SimpleNamespace(snapshot_date=datetime.date(2024, 1, 1), total_valuation=1000.0, period_deposit=1000.0),
        SimpleNamespace(snapshot_date=datetime.date(2024, 1, 15), total_valuation=1200.0, period_deposit=0.0),
        SimpleNamespace(snapshot_date=datetime.date(2024, 2, 10), total_valuation=1500.0, period_deposit=200.0),
        SimpleNamespace(snapshot_date=datetime.date(2025, 1, 5), total_valuation=1800.0, period_deposit=100.0),
    ]

    yearly = aggregate_snapshot_stats(snapshots, "yearly")
    assert [r["year"] for r in yearly] == [2025, 2024]
    # 2024: prev=1000-1000=0, assets=1500, contribution=1200, profit=300, roi=300/1200=25.0
    assert yearly[1]["assets"] == 1500.0
    assert yearly[1]["contribution"] == 1200.0
    assert yearly[1]["profit"] == 300.0
    assert yearly[1]["roi"] == 25.0
    # 2025: prev=1500, assets=1800, contribution=100, profit=200, roi=200/1600=12.5
    assert yearly[0]["profit"] == 200.0
    assert yearly[0]["roi"] == 12.5

    monthly = aggregate_snapshot_stats(snapshots, "monthly")
    assert [r["month"] for r in monthly] == ["2025-01", "2024-02", "2024-01"]
    assert monthly[2]["assets"] == 1200.0
    assert monthly[2]["roi"] == 20.0

    daily = aggregate_snapshot_stats(snapshots, "daily")
    assert [r["date"] for r in daily] == [
        datetime.date(2025, 1, 5),
        datetime.date(2024, 2, 10),
        datetime.date(2024, 1, 15),
        datetime.date(2024, 1, 1),
    ]
    assert daily[0]["roi"] == 12.5
    assert aggregate_snapshot_stats([], "yearly") == []


def test_downsample_weekly():
    """3년(1095일) 초과 및 200건 초과 시에만 주간 마지막 값으로 다운샘플링한다."""
    start = datetime.date(2020, 1, 1)
    rows = [
        {"date": start + datetime.timedelta(days=i), "price": float(100 + i)}
        for i in range(0, 1500, 5)  # 300건, ~4년
    ]

    # 짧은 기간(1095일 이하)이면 원본 유지
    short_rows, is_weekly_short = downsample_weekly(
        rows[:10], start_date=start, end_date=start + datetime.timedelta(days=50)
    )
    assert is_weekly_short is False
    assert len(short_rows) == 10

    # 3년 초과 & 200건 초과이면 주간 다운샘플링
    weekly_rows, is_weekly_long = downsample_weekly(
        rows, start_date=start, end_date=start + datetime.timedelta(days=1500), dropna_col="price"
    )
    assert is_weekly_long is True
    assert len(weekly_rows) < len(rows)
    assert len(weekly_rows) > 150


def test_compute_cagr_and_annualized_volatility():
    """CAGR과 연율화 변동성(현금흐름 보정 포함)이 정확히 계산된다."""
    # 365.25일 동안 100 -> 121 => 연 21.0% (정확히 2년: 730.5일이면 10.0%)
    start = datetime.date(2024, 1, 1)
    end_2y = datetime.date(2026, 1, 1)  # 731일 (2024 윤년)
    cagr = compute_cagr(100.0, 121.0, start, end_2y)
    # (1.21 ** (365.25 / 731) - 1) * 100 = 9.99... -> 9.99
    assert cagr == round(((121.0 / 100.0) ** (365.25 / 731.0) - 1.0) * 100.0, 2)
    assert compute_cagr(100.0, 121.0, start, start) == 0.0
    assert compute_cagr(0.0, 121.0, start, end_2y) == 0.0
    assert compute_cagr(100.0, 0.0, start, end_2y) == 0.0

    # 변동성: 매일 0% 변동이면 0.0
    assert compute_annualized_volatility([100.0, 100.0, 100.0]) == 0.0
    # 적립식 입금(100 -> 200, 입금 100)을 현금흐름 보정하면 수익률 0% -> 변동성 0.0
    assert compute_annualized_volatility([100.0, 200.0, 200.0], invested_values=[100.0, 200.0, 200.0]) == 0.0
    # +10%, -10% 교차 변동 시 양수 변동성
    vol = compute_annualized_volatility([100.0, 110.0, 99.0])
    assert vol > 0.0
