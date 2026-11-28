# -*- coding: utf-8 -*-
import datetime
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.models import HistoricalPrice
from src.backend.services.simulation_backtest import (
    BacktestConfig,
    InvestmentMode,
    RebalancingCycle,
    StrategyType,
    calculate_period_stats,
    compute_sp500_drawdowns,
    filter_chart_indices,
    run_backtest_core,
    summarize_backtest_result,
)


class SimulationService:
    """S&P500 지수와 현금을 활용한 자산배분 백테스트 시뮬레이션 서비스입니다.

    모든 백테스트 연산은 단일 순수 백테스트 코어(``simulation_backtest``)와
    공통 시계열 통계 모듈(``timeseries_metrics``)을 통해 수행합니다.
    """

    def __init__(self, db: Session):
        """SimulationService를 초기화합니다.

        Args:
            db (Session): 데이터베이스 세션 객체
        """
        self.db = db

    async def get_date_range(self, period: str) -> Tuple[datetime.date, datetime.date]:
        """선택한 프리셋 기간에 따라 백테스트 시작일과 종료일을 계산합니다.

        Args:
            period (str): '5Y', '10Y', '20Y', '30Y', 'ALL'

        Returns:
            Tuple[datetime.date, datetime.date]: (시작일, 종료일)
        """
        max_date_row = (
            self.db.query(func.max(HistoricalPrice.price_date))
            .filter(HistoricalPrice.ticker == "^GSPC")
            .first()
        )
        min_date_row = (
            self.db.query(func.min(HistoricalPrice.price_date))
            .filter(HistoricalPrice.ticker == "^GSPC")
            .first()
        )

        end_date = max_date_row[0] if max_date_row and max_date_row[0] else datetime.date.today()
        min_date = min_date_row[0] if min_date_row and min_date_row[0] else datetime.date(1989, 1, 26)

        period_years = {"5Y": 5, "10Y": 10, "20Y": 20, "30Y": 30}
        if period in period_years:
            start_date = end_date - datetime.timedelta(days=period_years[period] * 365)
        else:  # ALL
            start_date = min_date

        if start_date < min_date:
            start_date = min_date

        return start_date, end_date

    def _load_sp500_series(
        self,
        start_date: datetime.date,
        end_date: datetime.date,
    ) -> Tuple[List[datetime.date], List[float]]:
        """지정 구간의 S&P500(^GSPC) 일별 거래일과 종가 리스트를 조회합니다.

        Args:
            start_date: 조회 시작일(포함).
            end_date: 조회 종료일(포함).

        Returns:
            ``(거래일 목록, 종가 목록)`` 튜플.
        """
        prices = (
            self.db.query(HistoricalPrice)
            .filter(
                HistoricalPrice.ticker == "^GSPC",
                HistoricalPrice.price_date >= start_date,
                HistoricalPrice.price_date <= end_date,
                HistoricalPrice.close_price > 0.0,
            )
            .order_by(HistoricalPrice.price_date.asc())
            .all()
        )
        return [p.price_date for p in prices], [p.close_price for p in prices]

    @staticmethod
    def _empty_simulation_response(include_events: bool = False) -> Dict[str, Any]:
        """시세 데이터가 없을 때 반환할 빈 시뮬레이션 응답을 생성합니다.

        Args:
            include_events: ``rebalancing_events`` 키 포함 여부.

        Returns:
            빈 차트·요약·통계 구조의 딕셔너리.
        """
        response: Dict[str, Any] = {
            "chart": {"labels": [], "datasets": []},
            "summaries": [],
            "yearly_stats": {},
            "monthly_stats": {},
        }
        if include_events:
            response["rebalancing_events"] = []
        return response

    @staticmethod
    def _execute_scenarios(
        dates: List[datetime.date],
        period: str,
        scenarios: List[Tuple[str, BacktestConfig]],
        is_recurring: bool,
        include_events: bool = False,
    ) -> Dict[str, Any]:
        """공통 시나리오 실행 루프: 단일 코어로 백테스트·요약·차트·기간 통계를 조립합니다.

        Args:
            dates: 오름차순 정렬된 거래일 목록.
            period: 차트 다운샘플링 기준 기간 문자열.
            scenarios: ``(표시 이름, BacktestConfig)`` 시나리오 목록.
            is_recurring: 적립식 모드 여부.
            include_events: 동적 리밸런싱 이벤트 목록 포함 여부.

        Returns:
            차트, 요약 카드, 연도별/월별 통계(및 선택 시 이벤트 목록)를 포함한 응답 딕셔너리.
        """
        chart_indices = filter_chart_indices(dates, period)
        chart_labels = [dates[idx].isoformat() for idx in chart_indices]

        datasets: List[Dict[str, Any]] = []
        summaries: List[Dict[str, Any]] = []
        yearly_stats_by_alloc: Dict[str, List[Dict[str, Any]]] = {}
        monthly_stats_by_alloc: Dict[str, List[Dict[str, Any]]] = {}
        rebalancing_events: List[Dict[str, Any]] = []

        for name, config in scenarios:
            result = run_backtest_core(config)
            if include_events and config.strategy_type == "dynamic":
                rebalancing_events = result.rebalancing_events

            summaries.append(summarize_backtest_result(name=name, result=result, config=config))

            if is_recurring:
                chart_data = [round(result.portfolio_values[idx], 2) for idx in chart_indices]
            else:
                chart_data = [
                    round(((result.portfolio_values[idx] - 100.0) / 100.0) * 100.0, 2)
                    for idx in chart_indices
                ]
            datasets.append({"label": name, "data": chart_data})

            y_stats, m_stats = calculate_period_stats(result, is_recurring=is_recurring)
            yearly_stats_by_alloc[name] = y_stats
            monthly_stats_by_alloc[name] = m_stats

        response: Dict[str, Any] = {
            "chart": {"labels": chart_labels, "datasets": datasets},
            "summaries": summaries,
            "yearly_stats": yearly_stats_by_alloc,
            "monthly_stats": monthly_stats_by_alloc,
        }
        if include_events:
            response["rebalancing_events"] = rebalancing_events
        return response

    async def _run_static_allocations_simulation(
        self,
        allocations: List[Dict[str, Any]],
        period: str,
        rebalancing: RebalancingCycle,
        mode: InvestmentMode,
        annual_deposit: float = 0.0,
    ) -> Dict[str, Any]:
        """거치식·적립식 자산배분 시뮬레이션을 단일 백테스트 코어로 실행합니다.

        Args:
            allocations: 비중 조합 목록(예: ``[{"name": "60/40", "stock_ratio": 60}]``).
            period: 조회 기간 문자열.
            rebalancing: 정기 리밸런싱 주기.
            mode: 투자 모드(``"lump_sum"`` 또는 ``"recurring"``).
            annual_deposit: 적립식 모드 연간 추가 적립금.

        Returns:
            차트, 요약 카드 및 연도별/월별 현황 데이터.
        """
        start_date, end_date = await self.get_date_range(period)
        dates, close_prices = self._load_sp500_series(start_date, end_date)
        if not dates:
            return self._empty_simulation_response()

        scenarios = [
            (
                str(alloc.get("name", "")),
                BacktestConfig(
                    dates=dates,
                    close_prices=close_prices,
                    base_stock_ratio=float(alloc.get("stock_ratio", 100)),
                    rebalancing=rebalancing,
                    mode=mode,
                    strategy_type="regular",
                    annual_deposit=annual_deposit,
                    initial_capital=100.0,
                ),
            )
            for alloc in allocations
        ]
        return self._execute_scenarios(
            dates=dates,
            period=period,
            scenarios=scenarios,
            is_recurring=(mode == "recurring"),
        )

    async def run_simulation(
        self,
        allocations: List[Dict[str, Any]],
        period: str,
        rebalancing: RebalancingCycle,
    ) -> Dict[str, Any]:
        """주어진 자산 배분 비중 조합과 설정으로 거치식 백테스트 시뮬레이션을 수행합니다.

        Args:
            allocations (List[Dict]): 각 비중 조합 [{"name": "60/40", "stock_ratio": 60}]
            period (str): '5Y', '10Y', '20Y', '30Y', 'ALL'
            rebalancing (RebalancingCycle): 'monthly', 'yearly', 'none'

        Returns:
            Dict[str, Any]: 차트, 요약 카드 및 연도별/월별 현황 데이터
        """
        return await self._run_static_allocations_simulation(
            allocations=allocations,
            period=period,
            rebalancing=rebalancing,
            mode="lump_sum",
        )

    async def run_recurring_simulation(
        self,
        allocations: List[Dict[str, Any]],
        period: str,
        rebalancing: RebalancingCycle,
        annual_deposit: float,
    ) -> Dict[str, Any]:
        """주어진 자산 배분 비중 조합과 설정으로 적립식 백테스트 시뮬레이션을 수행합니다.

        Args:
            allocations (List[Dict]): 각 비중 조합 [{"name": "60/40", "stock_ratio": 60}]
            period (str): '5Y', '10Y', '20Y', '30Y', 'ALL'
            rebalancing (RebalancingCycle): 'monthly', 'yearly', 'none'
            annual_deposit (float): 매년 추가 적립금

        Returns:
            Dict[str, Any]: 차트, 요약 카드 및 연도별/월별 현황 데이터
        """
        return await self._run_static_allocations_simulation(
            allocations=allocations,
            period=period,
            rebalancing=rebalancing,
            mode="recurring",
            annual_deposit=annual_deposit,
        )

    async def get_compound_snapshot_stats(self) -> Dict[str, Any]:
        """과거 스냅샷 기록을 분석하여 연평균 수익률(기하평균), 연평균 추가금, 최신 자산 합계를 반환합니다.

        Returns:
            Dict[str, Any]: 충분한 데이터 여부, 연평균 추가금, 연평균 수익률, 최신 자산 합계.
        """
        from src.backend.models import AccountSnapshot

        snapshots = (
            self.db.query(AccountSnapshot)
            .order_by(AccountSnapshot.snapshot_date.asc())
            .all()
        )

        if not snapshots:
            return {
                "has_enough_data": False,
                "annual_deposit_avg": 0.0,
                "annual_roi_avg": 0.0,
                "latest_total_valuation": 0.0,
            }

        min_date = snapshots[0].snapshot_date
        max_date = snapshots[-1].snapshot_date
        total_days = (max_date - min_date).days

        if total_days < 365:
            return {
                "has_enough_data": False,
                "annual_deposit_avg": 0.0,
                "annual_roi_avg": 0.0,
                "latest_total_valuation": 0.0,
            }

        total_years = total_days / 365.25
        total_deposit = sum(snap.period_deposit for snap in snapshots)
        annual_deposit_avg = round(total_deposit / total_years, 2)

        from src.backend.services.dashboard_service import DashboardService

        dashboard_service = DashboardService(self.db)
        yearly_stats = dashboard_service.get_yearly_stats()
        rois = [item["roi"] for item in yearly_stats if "roi" in item]

        if not rois:
            annual_roi_avg = 0.0
        else:
            prod = 1.0
            for r in rois:
                r_val = max(r, -99.9) / 100.0
                prod *= 1.0 + r_val

            n = len(rois)
            if prod > 0:
                geo_mean = (prod ** (1.0 / n)) - 1.0
                annual_roi_avg = round(geo_mean * 100.0, 2)
            else:
                annual_roi_avg = -100.0

        latest_valuation_sum = sum(
            snap.total_valuation
            for snap in snapshots
            if snap.snapshot_date == max_date
        )

        return {
            "has_enough_data": True,
            "annual_deposit_avg": annual_deposit_avg,
            "annual_roi_avg": annual_roi_avg,
            "latest_total_valuation": latest_valuation_sum,
        }

    async def run_dynamic_simulation(
        self,
        base_stock_ratio: float = 60.0,
        period: str = "5Y",
        rebalancing: RebalancingCycle = "monthly",
        mode: InvestmentMode = "recurring",
        annual_deposit: float = 20000000.0,
        tiers: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """S&P500 낙폭(Drawdown)과 VIX 지수의 AND 결합 공포 단계에 따른 동적 리밸런싱 백테스트를 수행합니다.

        Args:
            base_stock_ratio: 평상시 기본 주식 비중(0~100).
            period: 조회 기간 문자열 (``'5Y'``, ``'10Y'``, ``'20Y'``, ``'30Y'``, ``'ALL'``).
            rebalancing: 정기 리밸런싱 주기 (``'monthly'``, ``'yearly'``, ``'none'``).
            mode: 투자 모드 (``'recurring'`` 또는 ``'lump_sum'``).
            annual_deposit: 적립식 모드 연간 추가 적립금.
            tiers: 공포 단계 티어 조건 목록.

        Returns:
            Dict[str, Any]: 3종 전략 비교 차트, 요약 통계, 연도별/월별 통계 및 리밸런싱 이벤트 목록.
        """
        if not tiers:
            tiers = [
                {"tier": 1, "dd_threshold": -10.0, "vix_threshold": 25.0, "target_stock_ratio": 75.0},
                {"tier": 2, "dd_threshold": -20.0, "vix_threshold": 30.0, "target_stock_ratio": 90.0},
                {"tier": 3, "dd_threshold": -30.0, "vix_threshold": 40.0, "target_stock_ratio": 100.0},
            ]

        start_date, end_date = await self.get_date_range(period)
        dates, close_prices = self._load_sp500_series(start_date, end_date)
        if not dates:
            return self._empty_simulation_response(include_events=True)

        prices_vix = (
            self.db.query(HistoricalPrice)
            .filter(
                HistoricalPrice.ticker == "^VIX",
                HistoricalPrice.price_date >= start_date,
                HistoricalPrice.price_date <= end_date,
                HistoricalPrice.close_price > 0.0,
            )
            .all()
        )
        vix_dict = {p.price_date: p.close_price for p in prices_vix}
        vix_series = [vix_dict.get(dt, 20.0) for dt in dates]

        ath_row = (
            self.db.query(func.max(HistoricalPrice.close_price))
            .filter(
                HistoricalPrice.ticker == "^GSPC",
                HistoricalPrice.price_date <= start_date,
                HistoricalPrice.close_price > 0.0,
            )
            .first()
        )
        initial_peak = float(ath_row[0]) if ath_row and ath_row[0] else 0.0
        drawdowns = compute_sp500_drawdowns(close_prices, initial_peak=initial_peak)

        strategies: List[Tuple[StrategyType, str]] = [
            ("dynamic", "동적 리밸런싱 전략"),
            ("regular", "일반 정기 리밸런싱"),
            ("buy_and_hold", "S&P 500 단순 보유"),
        ]
        scenarios = [
            (
                name,
                BacktestConfig(
                    dates=dates,
                    close_prices=close_prices,
                    base_stock_ratio=base_stock_ratio,
                    rebalancing=rebalancing,
                    mode=mode,
                    strategy_type=strat_type,
                    annual_deposit=annual_deposit,
                    initial_capital=100.0,
                    tiers=tiers if strat_type == "dynamic" else None,
                    drawdowns=drawdowns if strat_type == "dynamic" else None,
                    vix_series=vix_series if strat_type == "dynamic" else None,
                ),
            )
            for strat_type, name in strategies
        ]

        return self._execute_scenarios(
            dates=dates,
            period=period,
            scenarios=scenarios,
            is_recurring=(mode == "recurring"),
            include_events=True,
        )
