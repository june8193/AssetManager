# -*- coding: utf-8 -*-
"""동적 리밸런싱 일일 알림 스케줄러 모듈입니다.

미국장 마감 후 설정 시각(기본 화~토 07:30 KST)에 직전 미국 날짜의 휴장 여부를 확인하고,
영업일이면 ^GSPC·^VIX 최신 일봉을 동기화한 뒤 신호 평가 상태 머신을 1회 실행해
신규 이벤트 발생 시 허용 사용자에게 객관적 수치 알림을 발송합니다.
"""

import asyncio
from dataclasses import dataclass
import datetime
import logging
from typing import TYPE_CHECKING, Callable
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from ...config import RebalancingAlertConfig, get_settings
from ...database import SessionLocal
from ...market import MarketCalendar, MarketDataProvider, create_default_market_provider
from ...services.rebalancing_signal_service import (
    evaluate_and_advance_state,
    evaluate_signal_series,
    get_portfolio_stock_ratio,
    load_signal_series,
    sync_latest_signal_prices,
)
from ..renderer import render_rebalancing_alert
from ..session import open_session

if TYPE_CHECKING:
    from ...config import TelegramConfig
    from ..client import TelegramClient

logger = logging.getLogger(__name__)

KST = ZoneInfo("Asia/Seoul")
SIGNAL_SYNC_OVERLAP_DAYS = 5
MAX_DELIVERY_RETRIES = 3


@dataclass
class PendingDelivery:
    """일시적 발송 실패로 재전송을 대기 중인 알림 항목입니다."""

    user_ids: list[int]
    message: str
    event_type: str
    attempts: int = 0


def _to_kst(now: datetime.datetime) -> datetime.datetime:
    """입력 datetime을 KST(Asia/Seoul) 기준 timezone-aware datetime으로 변환합니다."""
    if now.tzinfo is None:
        return now.replace(tzinfo=KST)
    return now.astimezone(KST)


def _parse_check_time(check_time: str) -> tuple[int, int] | None:
    """HH:MM 형식 문자열을 (hour, minute) 튜플로 파싱합니다."""
    try:
        parts = check_time.strip().split(":")
        if len(parts) != 2:
            return None
        hour, minute = int(parts[0]), int(parts[1])
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return hour, minute
    except (ValueError, AttributeError):
        return None
    return None


class RebalancingAlertScheduler:
    """화~토 설정 시각(KST)에 동적 리밸런싱 신호를 평가·통지하는 스케줄러 클래스입니다."""

    def __init__(
        self,
        client: "TelegramClient",
        config: "TelegramConfig",
        alert_config_getter: Callable[[], RebalancingAlertConfig] | None = None,
        session_factory: Callable[[], Session] = SessionLocal,
        provider_factory: Callable[[Session], MarketDataProvider] = create_default_market_provider,
    ) -> None:
        """RebalancingAlertScheduler 인스턴스를 초기화합니다.

        Args:
            client: 텔레그램 API 클라이언트 인스턴스
            config: 텔레그램 설정 인스턴스
            alert_config_getter: 리밸런싱 알림 설정 조회 함수 (생략 시 get_settings().rebalancing_alert)
            session_factory: SQLAlchemy 세션 생성 팩토리 (기본값: SessionLocal)
            provider_factory: 세션 스코프 MarketDataProvider 생성 팩토리
        """
        self.client = client
        self.config = config
        self._alert_config_getter = alert_config_getter or (
            lambda: get_settings().rebalancing_alert
        )
        self.session_factory = session_factory
        self.provider_factory = provider_factory
        self._is_running = False
        self._task: asyncio.Task | None = None
        self.last_run_date: datetime.date | None = None
        self._pending_deliveries: list[PendingDelivery] = []

    @property
    def is_running(self) -> bool:
        """스케줄러 동작 여부를 반환합니다."""
        return self._is_running

    def _get_alert_config(self) -> RebalancingAlertConfig:
        """현재 활성화된 동적 리밸런싱 알림 설정을 반환합니다."""
        return self._alert_config_getter()

    def should_trigger(self, now: datetime.datetime) -> bool:
        """현재 시각이 화~토 KST 설정 시각이고 당일 미실행 상태이며 enabled=True인지 판정합니다.

        Args:
            now: 판정할 datetime 객체 (naive는 KST로 간주)

        Returns:
            실행 대상이면 True, 아니면 False
        """
        alert_config = self._get_alert_config()
        if not alert_config.enabled:
            return False

        now_kst = _to_kst(now)
        # 화(1) ~ 토(5): 직전 미국 날짜 월(0) ~ 금(4) 장 마감 다음 날 아침
        if now_kst.weekday() not in (1, 2, 3, 4, 5):
            return False

        parsed = _parse_check_time(alert_config.check_time)
        if parsed is None:
            logger.warning("유효하지 않은 rebalancing_alert.check_time 값입니다: %s", alert_config.check_time)
            return False

        target_hour, target_minute = parsed
        if now_kst.hour != target_hour or now_kst.minute != target_minute:
            return False

        if self.last_run_date == now_kst.date():
            return False

        return True

    def record_run(self, run_date: datetime.date) -> None:
        """당일 스케줄러 실행 일자를 기록하여 중복 실행을 방지합니다.

        Args:
            run_date: KST 기준 실행 일자
        """
        self.last_run_date = run_date

    async def _flush_pending_deliveries(self) -> None:
        """일시적 텔레그램 API 실패로 미발송된 알림을 최대 재시도 횟수까지 재전송합니다."""
        if not self._pending_deliveries:
            return
        remaining: list[PendingDelivery] = []
        for item in self._pending_deliveries:
            failed_users: list[int] = []
            for user_id in item.user_ids:
                try:
                    sent = await self.client.send_message(user_id, item.message)
                    if sent is None:
                        failed_users.append(user_id)
                except Exception as send_err:
                    logger.error(
                        "동적 리밸런싱 알림 발송 실패 (User ID: %s, event: %s): %s",
                        user_id,
                        item.event_type,
                        send_err,
                    )
                    failed_users.append(user_id)

            next_attempts = item.attempts + 1
            if failed_users:
                if next_attempts < MAX_DELIVERY_RETRIES:
                    remaining.append(
                        PendingDelivery(
                            user_ids=failed_users,
                            message=item.message,
                            event_type=item.event_type,
                            attempts=next_attempts,
                        )
                    )
                else:
                    logger.error(
                        "동적 리밸런싱 알림 최대 재시도(%s회) 초과로 폐기 (User IDs: %s, event: %s)",
                        MAX_DELIVERY_RETRIES,
                        failed_users,
                        item.event_type,
                    )
        self._pending_deliveries = remaining

    async def check_and_alert(self, now: datetime.datetime | None = None) -> int:
        """직전 미국 날짜가 영업일이면 시계열 동기화 및 상태 머신 평가를 1회 실행하고 이벤트를 발송합니다.

        ^GSPC·^VIX 최신 일봉 동기화 실패 시 stale 데이터로 거래일 상태를 확정하지 않도록 예외를 전파하며,
        발송에 실패한 수신자는 ``_pending_deliveries``에 보관해 다음 루프 주기에서 재시도합니다.

        Args:
            now: 기준 시각 (생략 시 KST 현재 시각)

        Returns:
            발생·발송 처리된 이벤트 건수
        """
        now_kst = _to_kst(now or datetime.datetime.now(KST))
        target_us_date = now_kst.date() - datetime.timedelta(days=1)

        holiday_info = MarketCalendar.get_market_holiday_info(target_us_date, country="US")
        if holiday_info is not None:
            logger.info(
                "직전 미국 날짜(%s)는 휴장일(%s)이므로 동적 리밸런싱 알림 평가를 스킵합니다.",
                target_us_date,
                holiday_info,
            )
            return 0

        alert_config = self._get_alert_config()
        with open_session(self.session_factory) as db:
            provider = self.provider_factory(db)
            await sync_latest_signal_prices(
                db, provider, target_us_date, overlap_days=SIGNAL_SYNC_OVERLAP_DAYS
            )
            gspc_series, vix_series = await load_signal_series(
                db, provider=provider, end_date=target_us_date
            )
            evaluation = evaluate_signal_series(gspc_series, vix_series, alert_config)
            events = evaluate_and_advance_state(db, evaluation, alert_config)
            if not events:
                return 0
            portfolio_stock_ratio = await get_portfolio_stock_ratio(db, provider=provider)

        for event in events:
            msg = render_rebalancing_alert(
                event=event,
                evaluation=evaluation,
                config=alert_config,
                portfolio_stock_ratio=portfolio_stock_ratio,
            )
            self._pending_deliveries.append(
                PendingDelivery(
                    user_ids=list(self.config.allowed_user_ids),
                    message=msg,
                    event_type=event.event_type,
                )
            )
        await self._flush_pending_deliveries()
        return len(events)

    async def run_scheduler_loop(
        self,
        stop_event: asyncio.Event | None = None,
        check_interval: float = 30.0,
    ) -> None:
        """설정 시각 감시 및 동적 리밸런싱 알림 평가 루프를 실행합니다.

        Args:
            stop_event: 종료 신호 이벤트 객체 (옵션)
            check_interval: 루프 확인 간격 초 (기본값: 30초)
        """
        logger.info("동적 리밸런싱 일일 알림 스케줄러 루프를 시작합니다.")
        self._is_running = True

        try:
            while stop_event is None or not stop_event.is_set():
                if not self._is_running:
                    break

                try:
                    await self._flush_pending_deliveries()
                    now_kst = datetime.datetime.now(KST)
                    if self.should_trigger(now_kst):
                        await self.check_and_alert(now=now_kst)
                        self.record_run(now_kst.date())
                except Exception as loop_err:
                    logger.exception("동적 리밸런싱 알림 스케줄러 실행 중 예외 발생: %s", loop_err)

                await asyncio.sleep(check_interval)
        except asyncio.CancelledError:
            logger.info("동적 리밸런싱 일일 알림 스케줄러 루프가 취소되었습니다.")
        finally:
            self._is_running = False

    def start(self, check_interval: float = 30.0) -> asyncio.Task | None:
        """스케줄러 백그라운드 태스크를 생성하여 실행합니다.

        Args:
            check_interval: 루프 확인 간격 초 (기본값: 30.0초)

        Returns:
            생성된 asyncio.Task 객체 또는 None
        """
        self._is_running = True
        try:
            loop = asyncio.get_running_loop()
            self._task = loop.create_task(
                self.run_scheduler_loop(check_interval=check_interval)
            )
            return self._task
        except RuntimeError:
            logger.warning("실행 중인 이벤트 루프가 없어 리밸런싱 알림 스케줄러 태스크 생성을 생략합니다.")
            return None

    def stop(self) -> None:
        """스케줄러 백그라운드 태스크를 안전하게 취소하고 정지합니다."""
        self._is_running = False
        if self._task and not self._task.done():
            self._task.cancel()
            self._task = None
