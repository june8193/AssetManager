# -*- coding: utf-8 -*-
"""동적 리밸런싱 신호 평가 엔진, 상태 머신 및 시장 신호 조회 서비스 모듈입니다."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
import datetime
import logging
from typing import Any, Literal, Sequence

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.config import RebalancingAlertConfig, RebalancingAlertStageConfig, get_settings
from src.backend.market import MarketCalendar, MarketDataProvider
from src.backend.models import HistoricalPrice, RebalancingAlertState, utc_now_naive
from src.backend.services.portfolio_valuation import PortfolioValuation

logger = logging.getLogger(__name__)

PricePoint = tuple[datetime.date, float]
SignalEventType = Literal["FEAR_INITIAL", "FEAR_CONFIRMED", "RECOVERY_TRIGGERED"]
SignalPhase = Literal[
    "NO_DATA",
    "NORMAL",
    "FEAR_WATCH",
    "FEAR_CONFIRMED",
    "FEAR_HOLD",
    "RECOVERY_WATCH",
    "RECOVERY_READY",
]
DEFAULT_STATE_ID = 1
BASE_STOCK_RATIO = 70.0
SP500_TICKER = "^GSPC"
VIX_TICKER = "^VIX"
SIGNAL_HISTORY_START_DATE = datetime.date(1990, 1, 1)


@dataclass(frozen=True)
class SignalEvent:
    """상태 머신 전이로 발생한 단일 리밸런싱 알림 이벤트입니다."""

    event_type: SignalEventType
    stage: int
    market_date: datetime.date
    target_stock_ratio: float
    consecutive_days: int


@dataclass(frozen=True)
class DailySignalPoint:
    """특정 미국 거래일의 동적 리밸런싱 지표 및 원시 판정 결과입니다."""

    market_date: datetime.date
    sp500_close: float
    sp500_ath: float
    mdd_pct: float
    vix: float | None
    recent_max_vix: float | None
    raw_stage: int
    is_recovery_day: bool


@dataclass(frozen=True)
class SignalEvaluation:
    """가용 시계열 전체에 대한 최신 거래일 기준 결정적 신호 평가 결과입니다."""

    latest_market_date: datetime.date | None
    latest_sp500_close: float | None
    sp500_ath: float | None
    mdd_pct: float | None
    latest_vix: float | None
    recent_max_vix: float | None
    raw_stage: int
    consecutive_days: dict[int, int]
    recovery_consecutive_days: int


def _normalize_price_series(series: Sequence[PricePoint]) -> list[PricePoint]:
    """유효하지 않은(<= 0) 가격을 제거하고 날짜별 중복 제거 후 오름차순으로 정렬합니다.

    Args:
        series: (날짜, 종가) 튜플 시퀀스

    Returns:
        정규화된 (날짜, 종가) 오름차순 리스트
    """
    deduped: dict[datetime.date, float] = {}
    for price_date, close_price in series:
        if close_price is not None and close_price > 0.0:
            deduped[price_date] = float(close_price)
    return sorted(deduped.items(), key=lambda item: item[0])


def _resolve_raw_stage(
    mdd_pct: float,
    vix: float | None,
    recent_max_vix: float | None,
    stages_desc: Sequence[RebalancingAlertStageConfig],
) -> int:
    """상위 단계(3→2→1) 우선으로 해당 거래일의 원시 공포 단계를 판정합니다.

    Args:
        mdd_pct: 누적 ATH 대비 당일 낙폭(%)
        vix: 당일 VIX (결측 보정 후에도 없으면 None)
        recent_max_vix: 당일 포함 직전 N거래일 최고 VIX
        stages_desc: stage 번호 내림차순으로 정렬된 단계 설정 목록

    Returns:
        최초로 충족된 공포 단계 번호 (미충족 시 0)
    """
    if vix is None and recent_max_vix is None:
        return 0

    for stage_cfg in stages_desc:
        if mdd_pct > stage_cfg.mdd_threshold:
            continue
        vix_hit = (vix is not None and vix >= stage_cfg.vix_threshold) or (
            recent_max_vix is not None and recent_max_vix >= stage_cfg.vix_threshold
        )
        if vix_hit:
            return stage_cfg.stage
    return 0


def evaluate_signal_series(
    gspc_series: Sequence[PricePoint],
    vix_series: Sequence[PricePoint],
    config: RebalancingAlertConfig,
) -> SignalEvaluation:
    """^GSPC 및 ^VIX 일봉 시계열로부터 동적 리밸런싱 신호 지표를 결정적으로 계산합니다.

    ^GSPC 누적 사상 최고가(ATH) 대비 일별 MDD와 ^VIX Forward-fill 기반
    직전 ``vix_lookback_days`` 거래일 최고가를 산출한 뒤, 단계별 연속 유지 거래일수 및
    환원 안착 연속 거래일수를 계산합니다.

    Args:
        gspc_series: S&P 500(^GSPC) 일별 종가 시퀀스
        vix_series: VIX(^VIX) 일별 종가 시퀀스
        config: 동적 리밸런싱 알림 설정

    Returns:
        최신 거래일 기준 SignalEvaluation 인스턴스
    """
    stage_numbers = sorted(stage.stage for stage in config.stages)
    empty_consecutive = {stage_num: 0 for stage_num in stage_numbers}

    valid_gspc = _normalize_price_series(gspc_series)
    if not valid_gspc:
        return SignalEvaluation(
            latest_market_date=None,
            latest_sp500_close=None,
            sp500_ath=None,
            mdd_pct=None,
            latest_vix=None,
            recent_max_vix=None,
            raw_stage=0,
            consecutive_days=empty_consecutive,
            recovery_consecutive_days=0,
        )

    valid_vix = _normalize_price_series(vix_series)
    stages_desc = sorted(config.stages, key=lambda item: item.stage, reverse=True)
    lookback = max(1, int(config.vix_lookback_days))

    # 최근 lookback 거래일 창 내 유효 VIX 값 유지 (당일 포함)
    vix_window: deque[float | None] = deque(maxlen=lookback)
    vix_idx = 0
    vix_len = len(valid_vix)
    last_known_vix: float | None = None
    running_ath = 0.0
    daily_points: list[DailySignalPoint] = []

    for market_date, close_price in valid_gspc:
        if close_price > running_ath:
            running_ath = close_price
        mdd_raw = ((close_price - running_ath) / running_ath) * 100.0 if running_ath > 0.0 else 0.0
        # 부동소수점 미세 오차 방지용 정규화(임계값 비교 정밀도 유지)
        mdd_eval = round(mdd_raw, 6)

        while vix_idx < vix_len and valid_vix[vix_idx][0] <= market_date:
            last_known_vix = valid_vix[vix_idx][1]
            vix_idx += 1

        aligned_vix = last_known_vix
        vix_window.append(aligned_vix)
        valid_window_vix = [v for v in vix_window if v is not None]
        recent_max_vix = max(valid_window_vix) if valid_window_vix else None

        raw_stage = _resolve_raw_stage(mdd_eval, aligned_vix, recent_max_vix, stages_desc)
        is_recovery_day = (
            aligned_vix is not None
            and mdd_eval > config.recovery_mdd_threshold
            and aligned_vix < config.recovery_vix_threshold
        )

        daily_points.append(
            DailySignalPoint(
                market_date=market_date,
                sp500_close=close_price,
                sp500_ath=running_ath,
                mdd_pct=mdd_eval,
                vix=aligned_vix,
                recent_max_vix=recent_max_vix,
                raw_stage=raw_stage,
                is_recovery_day=is_recovery_day,
            )
        )

    consecutive_days: dict[int, int] = {}
    for stage_num in stage_numbers:
        count = 0
        for point in reversed(daily_points):
            if point.raw_stage >= stage_num:
                count += 1
            else:
                break
        consecutive_days[stage_num] = count

    recovery_consecutive_days = 0
    for point in reversed(daily_points):
        if point.is_recovery_day:
            recovery_consecutive_days += 1
        else:
            break

    latest = daily_points[-1]
    return SignalEvaluation(
        latest_market_date=latest.market_date,
        latest_sp500_close=round(latest.sp500_close, 2),
        sp500_ath=round(latest.sp500_ath, 2),
        mdd_pct=round(latest.mdd_pct, 2),
        latest_vix=round(latest.vix, 2) if latest.vix is not None else None,
        recent_max_vix=round(latest.recent_max_vix, 2) if latest.recent_max_vix is not None else None,
        raw_stage=latest.raw_stage,
        consecutive_days=consecutive_days,
        recovery_consecutive_days=recovery_consecutive_days,
    )


@dataclass(frozen=True)
class SignalPhaseInfo:
    """현재 판정 국면과 표시명, 확정 단계 및 목표 주식 비중 묶음입니다."""

    phase: SignalPhase
    phase_label: str
    confirmed_stage: int
    target_stock_ratio: float


def _find_stage(
    config: RebalancingAlertConfig,
    stage: int,
) -> RebalancingAlertStageConfig | None:
    """설정에서 지정된 단계 번호에 해당하는 설정 객체를 반환합니다."""
    for stage_cfg in config.stages:
        if stage_cfg.stage == stage:
            return stage_cfg
    return None


def _stage_target_ratio(config: RebalancingAlertConfig, stage: int) -> float:
    """단계 번호에 해당하는 목표 주식 비중(%)을 반환합니다."""
    stage_cfg = _find_stage(config, stage)
    return float(stage_cfg.target_stock_ratio) if stage_cfg is not None else BASE_STOCK_RATIO


def _count_elapsed_us_trading_days(
    start_date: datetime.date,
    end_date: datetime.date,
) -> int:
    """직전 알림 기준일 다음 날부터 현재 거래일까지 경과한 미국 거래일수를 계산합니다."""
    if end_date <= start_date:
        return 0
    return len(
        MarketCalendar.get_trading_days(
            start_date + datetime.timedelta(days=1),
            end_date,
            country="US",
        )
    )


def get_or_create_alert_state(db: Session) -> RebalancingAlertState:
    """영속화된 단일 리밸런싱 알림 사이클 상태를 조회하거나 없으면 기본값으로 생성합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션

    Returns:
        RebalancingAlertState ORM 인스턴스
    """
    state = (
        db.query(RebalancingAlertState)
        .filter(RebalancingAlertState.id == DEFAULT_STATE_ID)
        .first()
    )
    if state is None:
        state = RebalancingAlertState(
            id=DEFAULT_STATE_ID,
            active_confirmed_stage=0,
            notified_initial_stage=0,
            notified_confirmed_stage=0,
        )
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def evaluate_and_advance_state(
    db: Session,
    evaluation: SignalEvaluation,
    config: RebalancingAlertConfig,
    *,
    now: datetime.datetime | None = None,
) -> list[SignalEvent]:
    """신호 평가 결과를 영속 상태 머신에 적용하고 발생한 알림 이벤트 목록을 반환합니다.

    전이 우선순위:
    1. 동일/과거 거래일 중복 평가 생략
    2. 환원 안착 트리거 (최우선) 및 사이클 전체 리셋
    3. 공포 단계 연속 확정 전이
    4. 공포 최초 도달 전이 (미확정 1단계 쿨다운 적용, 상위 단계는 쿨다운 무시)
    5. 미확정 스파이크 해제 시 notified_initial_stage만 리셋(쿨다운 기준일 유지)

    Args:
        db: SQLAlchemy 데이터베이스 세션
        evaluation: 결정적 시계열 신호 평가 결과
        config: 동적 리밸런싱 알림 설정
        now: 이벤트 발생 시각 (생략 시 UTC naive 현재 시각)

    Returns:
        발생한 SignalEvent 목록 (없으면 빈 리스트)
    """
    latest_date = evaluation.latest_market_date
    if latest_date is None:
        return []

    state = get_or_create_alert_state(db)
    if state.last_checked_market_date is not None and latest_date <= state.last_checked_market_date:
        return []

    event_time = now if now is not None else utc_now_naive()
    events: list[SignalEvent] = []

    # 2. 환원 트리거 (최우선)
    if (
        state.active_confirmed_stage >= 1
        and evaluation.recovery_consecutive_days >= config.recovery_confirm_days
    ):
        events.append(
            SignalEvent(
                event_type="RECOVERY_TRIGGERED",
                stage=0,
                market_date=latest_date,
                target_stock_ratio=BASE_STOCK_RATIO,
                consecutive_days=evaluation.recovery_consecutive_days,
            )
        )
        state.active_confirmed_stage = 0
        state.notified_initial_stage = 0
        state.notified_confirmed_stage = 0
        state.last_initial_alert_date = None
        state.last_checked_market_date = latest_date
        state.last_event_type = "RECOVERY_TRIGGERED"
        state.last_event_at = event_time
        db.commit()
        db.refresh(state)
        return events

    # 3. 공포 확정 전이
    highest_confirmed = _highest_confirmed_stage(evaluation, config)
    if highest_confirmed > state.notified_confirmed_stage:
        events.append(
            SignalEvent(
                event_type="FEAR_CONFIRMED",
                stage=highest_confirmed,
                market_date=latest_date,
                target_stock_ratio=_stage_target_ratio(config, highest_confirmed),
                consecutive_days=evaluation.consecutive_days[highest_confirmed],
            )
        )
        state.active_confirmed_stage = max(state.active_confirmed_stage, highest_confirmed)
        state.notified_confirmed_stage = highest_confirmed
        state.notified_initial_stage = max(state.notified_initial_stage, highest_confirmed)

    # 4. 공포 최초 도달 전이 (동일 거래일 하위 확정 + 상위 최초 도달 순차 반환 허용)
    raw_stage = evaluation.raw_stage
    if raw_stage > state.notified_initial_stage and raw_stage > state.notified_confirmed_stage:
        in_stage1_cooldown = (
            state.active_confirmed_stage == 0
            and raw_stage == 1
            and state.last_initial_alert_date is not None
            and _count_elapsed_us_trading_days(state.last_initial_alert_date, latest_date)
            < config.initial_alert_cooldown_days
        )
        if not in_stage1_cooldown:
            events.append(
                SignalEvent(
                    event_type="FEAR_INITIAL",
                    stage=raw_stage,
                    market_date=latest_date,
                    target_stock_ratio=_stage_target_ratio(config, raw_stage),
                    consecutive_days=evaluation.consecutive_days.get(raw_stage, 1),
                )
            )
            state.notified_initial_stage = raw_stage
            state.last_initial_alert_date = latest_date

    # 5. 미확정 스파이크 해제
    if state.active_confirmed_stage == 0 and raw_stage == 0:
        state.notified_initial_stage = 0

    state.last_checked_market_date = latest_date
    if events:
        state.last_event_type = events[-1].event_type
        state.last_event_at = event_time

    db.commit()
    db.refresh(state)
    return events


def _stage_name(config: RebalancingAlertConfig, stage: int) -> str:
    """단계 번호에 해당하는 명칭을 반환합니다."""
    stage_cfg = _find_stage(config, stage)
    return stage_cfg.name if stage_cfg is not None else f"{stage}단계"


def _highest_confirmed_stage(
    evaluation: SignalEvaluation,
    config: RebalancingAlertConfig,
) -> int:
    """연속 확정 일수 기준을 충족하는 최고 공포 단계 번호를 반환합니다(없으면 0)."""
    candidates = [
        stage_num
        for stage_num, days in evaluation.consecutive_days.items()
        if days >= config.confirm_days
    ]
    return max(candidates) if candidates else 0


def resolve_signal_phase(
    evaluation: SignalEvaluation,
    active_confirmed_stage: int,
    config: RebalancingAlertConfig,
) -> SignalPhaseInfo:
    """신호 평가 결과와 영속 확정 단계를 기반으로 현재 판정 국면을 해석합니다.

    Args:
        evaluation: 결정적 시계열 신호 평가 결과
        active_confirmed_stage: DB에 영속화된 현재 사이클 확정 단계 (0~3)
        config: 동적 리밸런싱 알림 설정

    Returns:
        SignalPhaseInfo 인스턴스
    """
    if evaluation.latest_market_date is None:
        return SignalPhaseInfo("NO_DATA", "데이터 없음", 0, BASE_STOCK_RATIO)

    confirmed_stage = _highest_confirmed_stage(evaluation, config)
    effective_confirmed = max(active_confirmed_stage, confirmed_stage)

    if active_confirmed_stage >= 1 and evaluation.recovery_consecutive_days >= config.recovery_confirm_days:
        return SignalPhaseInfo("RECOVERY_READY", "7:3 환원 개시 충족", active_confirmed_stage, BASE_STOCK_RATIO)

    if evaluation.raw_stage > effective_confirmed:
        name = _stage_name(config, evaluation.raw_stage)
        return SignalPhaseInfo(
            "FEAR_WATCH",
            f"공포 {evaluation.raw_stage}단계 관찰 중 ({name})",
            effective_confirmed,
            _stage_target_ratio(config, evaluation.raw_stage),
        )

    if confirmed_stage >= 1:
        name = _stage_name(config, effective_confirmed)
        return SignalPhaseInfo(
            "FEAR_CONFIRMED",
            f"공포 {effective_confirmed}단계 확정 ({name})",
            effective_confirmed,
            _stage_target_ratio(config, effective_confirmed),
        )

    if active_confirmed_stage >= 1:
        confirmed_target_ratio = _stage_target_ratio(config, active_confirmed_stage)
        if evaluation.recovery_consecutive_days > 0:
            return SignalPhaseInfo(
                "RECOVERY_WATCH",
                f"환원 안착 진행 중 ({evaluation.recovery_consecutive_days}/{config.recovery_confirm_days})",
                active_confirmed_stage,
                confirmed_target_ratio,
            )
        name = _stage_name(config, active_confirmed_stage)
        return SignalPhaseInfo(
            "FEAR_HOLD",
            f"공포 {active_confirmed_stage}단계 유지 중 ({name})",
            active_confirmed_stage,
            confirmed_target_ratio,
        )

    return SignalPhaseInfo("NORMAL", "평시", 0, BASE_STOCK_RATIO)


async def _fetch_ticker_prices(
    provider: MarketDataProvider,
    ticker: str,
    start_date: datetime.date,
    end_date: datetime.date,
) -> list[dict[str, Any]]:
    """어댑터를 직접 호출해 지정 구간의 미국 지수 일봉 목록을 조회합니다.

    Args:
        provider: 마켓 데이터 프로바이더
        ticker: 조회할 지수 티커 심볼 (예: ``^GSPC``, ``^VIX``)
        start_date: 조회 시작일 (포함)
        end_date: 조회 종료일 (포함)

    Returns:
        어댑터가 반환한 일봉 딕셔너리 리스트
    """
    adapter = provider.get_adapter_for_ticker(ticker, "US")
    return await adapter.get_historical_prices(ticker, start_date, end_date)


async def sync_latest_signal_prices(
    db: Session,
    provider: MarketDataProvider,
    target_us_date: datetime.date,
    *,
    overlap_days: int = 5,
) -> None:
    """DB 캐시가 존재하는 ^GSPC·^VIX의 최신 구간을 모두 조회한 뒤 일괄 upsert합니다.

    어느 한 티커라도 조회에 실패하거나 일부 티커만 빈 응답을 반환하면 어느 티커도 DB에 커밋하지 않고
    예외를 전파하여, 부분 갱신으로 인한 stale 데이터 평가 및 캐시 불일치를 방지합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션
        provider: 마켓 데이터 프로바이더
        target_us_date: 동기화 종료 기준 미국 날짜
        overlap_days: 최근 수정 종가 보정을 위해 중첩 재조회할 일수 (기본값: 5)

    Raises:
        RuntimeError: 동기화 대상 티커 중 일부만 데이터를 반환한 경우
    """
    expected_tickers: list[str] = []
    fetched_by_ticker: dict[str, list[dict[str, Any]]] = {}
    for ticker in (SP500_TICKER, VIX_TICKER):
        max_date: datetime.date | None = (
            db.query(func.max(HistoricalPrice.price_date))
            .filter(HistoricalPrice.ticker == ticker, HistoricalPrice.close_price > 0.0)
            .scalar()
        )
        if max_date is None:
            # 초기 전체 백필은 load_signal_series가 담당
            continue

        expected_tickers.append(ticker)
        start_date = min(max_date, target_us_date) - datetime.timedelta(days=overlap_days)
        fetched = await _fetch_ticker_prices(provider, ticker, start_date, target_us_date)
        if fetched:
            fetched_by_ticker[ticker] = fetched

    if fetched_by_ticker and len(fetched_by_ticker) < len(expected_tickers):
        missing = [t for t in expected_tickers if t not in fetched_by_ticker]
        raise RuntimeError(f"부분 시계열 동기화 감지 (빈 응답 티커: {', '.join(missing)})")

    for ticker, fetched in fetched_by_ticker.items():
        provider.cache.upsert_prices(ticker, fetched)


async def _load_ticker_series(
    db: Session,
    ticker: str,
    provider: MarketDataProvider | None,
    *,
    end_date: datetime.date,
) -> list[PricePoint]:
    """DB 캐시(비어 있거나 초기 구간 누락 시 어댑터 백필)를 통해 전체 유효 일봉 시계열을 로드합니다."""
    min_db_date: datetime.date | None = (
        db.query(func.min(HistoricalPrice.price_date))
        .filter(HistoricalPrice.ticker == ticker, HistoricalPrice.close_price > 0.0)
        .scalar()
    )

    if provider is not None:
        backfill_end: datetime.date | None = None
        if min_db_date is None:
            backfill_end = end_date
        elif min_db_date > SIGNAL_HISTORY_START_DATE + datetime.timedelta(days=7):
            # 부분 캐시만 있는 경우 실제 전체 사상 최고가(ATH) 산출을 위해 이전 구간 백필 시도
            backfill_end = min_db_date - datetime.timedelta(days=1)

        if backfill_end is not None and SIGNAL_HISTORY_START_DATE <= backfill_end:
            # 어댑터가 빈 결과를 반환해도 장기간 0.0 negative cache가 쌓이지 않도록 직접 조회
            try:
                fetched = await _fetch_ticker_prices(
                    provider, ticker, SIGNAL_HISTORY_START_DATE, backfill_end
                )
                if fetched:
                    provider.cache.upsert_prices(ticker, fetched)
            except Exception as exc:
                logger.warning("%s 초기/과거 시계열 백필 실패: %s", ticker, exc)

    rows = (
        db.query(HistoricalPrice.price_date, HistoricalPrice.close_price)
        .filter(HistoricalPrice.ticker == ticker, HistoricalPrice.close_price > 0.0)
        .order_by(HistoricalPrice.price_date.asc())
        .all()
    )
    return [(row.price_date, float(row.close_price)) for row in rows]


async def load_signal_series(
    db: Session,
    provider: MarketDataProvider | None = None,
    *,
    end_date: datetime.date | None = None,
) -> tuple[list[PricePoint], list[PricePoint]]:
    """^GSPC 및 ^VIX 전체 유효 일봉 시계열을 로드합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션
        provider: 마켓 데이터 프로바이더 (생략 시 DB 캐시만 조회)
        end_date: 초기 로드 종료일 (생략 시 오늘 날짜)

    Returns:
        ``(gspc_series, vix_series)`` 튜플
    """
    target_end = end_date or datetime.date.today()
    gspc_series = await _load_ticker_series(db, SP500_TICKER, provider, end_date=target_end)
    vix_series = await _load_ticker_series(db, VIX_TICKER, provider, end_date=target_end)
    return gspc_series, vix_series


async def get_portfolio_stock_ratio(
    db: Session,
    provider: MarketDataProvider | None = None,
) -> float | None:
    """현재 포트폴리오의 참고 주식 비중(%)을 조회합니다. 실패 시 None을 반환합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션
        provider: 마켓 데이터 프로바이더

    Returns:
        현재 주식 비중(%, 소수점 둘째 자리 반올림). 총 평가액이 0 이하이거나 실패 시 None
    """
    try:
        valuation = PortfolioValuation(db, provider=provider)
        result = await valuation.evaluate(require_cash_asset=True)
        total_krw = float(result.total_valuation_krw or 0.0)
        if total_krw <= 0.0:
            return None
        stock_cat = result.by_category.get("주식")
        stock_krw = float(stock_cat.value_krw) if stock_cat is not None else 0.0
        return round((stock_krw / total_krw) * 100.0, 2)
    except Exception as exc:
        logger.warning("포트폴리오 참고 주식 비중 조회 실패 (None 폴백): %s", exc)
        return None


def serialize_alert_state(state: RebalancingAlertState | None) -> dict[str, Any]:
    """영속 사이클 상태 ORM 객체를 API 응답용 딕셔너리로 직렬화합니다."""
    if state is None:
        return {
            "active_confirmed_stage": 0,
            "notified_initial_stage": 0,
            "notified_confirmed_stage": 0,
            "last_initial_alert_date": None,
            "last_checked_market_date": None,
            "last_event_type": None,
            "last_event_at": None,
        }
    return {
        "active_confirmed_stage": state.active_confirmed_stage,
        "notified_initial_stage": state.notified_initial_stage,
        "notified_confirmed_stage": state.notified_confirmed_stage,
        "last_initial_alert_date": (
            state.last_initial_alert_date.isoformat() if state.last_initial_alert_date else None
        ),
        "last_checked_market_date": (
            state.last_checked_market_date.isoformat() if state.last_checked_market_date else None
        ),
        "last_event_type": state.last_event_type,
        "last_event_at": state.last_event_at.isoformat() if state.last_event_at else None,
    }


async def get_rebalancing_signal_status(
    db: Session,
    provider: MarketDataProvider | None = None,
    config: RebalancingAlertConfig | None = None,
) -> dict[str, Any]:
    """현재 시장 지표, 판정 국면, 영속 사이클 상태, 기준표 및 참고 주식 비중을 읽기 전용으로 조회합니다.

    상태 머신을 전진시키거나 DB 상태 레코드를 생성·수정하지 않습니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션
        provider: 마켓 데이터 프로바이더
        config: 동적 리밸런싱 알림 설정 (생략 시 현재 settings.toml에서 로드)

    Returns:
        REST API 및 텔레그램 /signal 공용 신호 현황 딕셔너리
    """
    active_config = config if config is not None else get_settings().rebalancing_alert
    gspc_series, vix_series = await load_signal_series(db, provider=provider)
    evaluation = evaluate_signal_series(gspc_series, vix_series, active_config)

    state = (
        db.query(RebalancingAlertState)
        .filter(RebalancingAlertState.id == DEFAULT_STATE_ID)
        .first()
    )
    active_confirmed_stage = state.active_confirmed_stage if state is not None else 0
    phase_info = resolve_signal_phase(evaluation, active_confirmed_stage, active_config)
    portfolio_stock_ratio = await get_portfolio_stock_ratio(db, provider=provider)

    return {
        "latest_market_date": (
            evaluation.latest_market_date.isoformat() if evaluation.latest_market_date else None
        ),
        "sp500_close": evaluation.latest_sp500_close,
        "sp500_ath": evaluation.sp500_ath,
        "mdd_pct": evaluation.mdd_pct,
        "vix": evaluation.latest_vix,
        "recent_max_vix": evaluation.recent_max_vix,
        "vix_lookback_days": active_config.vix_lookback_days,
        "phase": phase_info.phase,
        "phase_label": phase_info.phase_label,
        "raw_stage": evaluation.raw_stage,
        "confirmed_stage": phase_info.confirmed_stage,
        "target_stock_ratio": phase_info.target_stock_ratio,
        "consecutive_days": {
            str(stage_num): days for stage_num, days in sorted(evaluation.consecutive_days.items())
        },
        "recovery_consecutive_days": evaluation.recovery_consecutive_days,
        "portfolio_stock_ratio": portfolio_stock_ratio,
        "cycle_state": serialize_alert_state(state),
        "thresholds": asdict(active_config),
    }
