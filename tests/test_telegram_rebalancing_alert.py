# -*- coding: utf-8 -*-
"""텔레그램 동적 리밸런싱 일일 알림 스케줄러 및 /signal 명령어 테스트 모듈입니다."""

import asyncio
import datetime
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.backend.config import RebalancingAlertConfig, TelegramConfig
from src.backend.database import Base
from src.backend.market import MarketDataProvider
from src.backend.market.adapters.fake import FakeMarketAdapter
from src.backend.models import HistoricalPrice, RebalancingAlertState
from src.backend.services.rebalancing_signal_service import (
    SignalEvaluation,
    SignalEvent,
)
from src.backend.telegram.bot import TelegramBot
from src.backend.telegram.client import TelegramClient
from src.backend.telegram.commands import CLICommandHandler
from src.backend.telegram.commands.help import HELP_MESSAGE
from src.backend.telegram.renderer import (
    render_rebalancing_alert,
    render_rebalancing_signal_status,
)
from src.backend.telegram.scheduler import RebalancingAlertScheduler

FORBIDDEN_SUBJECTIVE_PHRASES = (
    "가이드",
    "스파이크 아님",
    "분할 확대",
    "검토",
    "추천",
    "권장",
    "코어:알파 비율 유지",
)


# ============================================================================
# 1. 객관적 알림 메시지 / 현황 메시지 렌더러 테스트
# ============================================================================


def test_render_rebalancing_alert_fear_initial_objective_fields():
    """최초 도달 알림이 주관적 가이드 문구 없이 객관적 수치 항목만 렌더링한다."""
    config = RebalancingAlertConfig()
    event = SignalEvent(
        event_type="FEAR_INITIAL",
        stage=1,
        market_date=datetime.date(2026, 3, 10),
        target_stock_ratio=80.0,
        consecutive_days=1,
    )
    evaluation = SignalEvaluation(
        latest_market_date=datetime.date(2026, 3, 10),
        latest_sp500_close=5400.25,
        sp500_ath=6000.0,
        mdd_pct=-10.0,
        latest_vix=23.5,
        recent_max_vix=25.8,
        raw_stage=1,
        consecutive_days={1: 1, 2: 0, 3: 0},
        recovery_consecutive_days=0,
    )

    msg = render_rebalancing_alert(
        event=event,
        evaluation=evaluation,
        config=config,
        portfolio_stock_ratio=72.35,
    )

    assert "공포 1단계" in msg
    assert "최초 도달" in msg
    assert "조정장" in msg
    assert "2026-03-10" in msg
    assert "5,400.25" in msg
    assert "6,000.00" in msg
    assert "-10.00%" in msg
    assert "23.50" in msg
    assert "25.80" in msg
    assert "20거래일" in msg
    assert "1거래일" in msg
    assert "80.0%" in msg
    assert "72.35%" in msg
    for phrase in FORBIDDEN_SUBJECTIVE_PHRASES:
        assert phrase not in msg


def test_render_rebalancing_alert_fear_confirmed_without_portfolio_ratio():
    """확정 알림은 포트폴리오 참고 비중 조회 실패(None) 시에도 정상 렌더링되며 주관적 문구를 포함하지 않는다."""
    config = RebalancingAlertConfig()
    event = SignalEvent(
        event_type="FEAR_CONFIRMED",
        stage=2,
        market_date=datetime.date(2026, 3, 14),
        target_stock_ratio=90.0,
        consecutive_days=3,
    )
    evaluation = SignalEvaluation(
        latest_market_date=datetime.date(2026, 3, 14),
        latest_sp500_close=4800.0,
        sp500_ath=6000.0,
        mdd_pct=-20.0,
        latest_vix=31.2,
        recent_max_vix=34.0,
        raw_stage=2,
        consecutive_days={1: 5, 2: 3, 3: 0},
        recovery_consecutive_days=0,
    )

    msg = render_rebalancing_alert(
        event=event,
        evaluation=evaluation,
        config=config,
        portfolio_stock_ratio=None,
    )

    assert "공포 2단계" in msg
    assert "확정" in msg
    assert "약세장" in msg
    assert "2026-03-14" in msg
    assert "4,800.00" in msg
    assert "6,000.00" in msg
    assert "-20.00%" in msg
    assert "31.20" in msg
    assert "34.00" in msg
    assert "3거래일" in msg
    assert "90.0%" in msg
    for phrase in FORBIDDEN_SUBJECTIVE_PHRASES:
        assert phrase not in msg


def test_render_rebalancing_alert_recovery_triggered():
    """환원 개시 알림이 기준 거래일, 지표, 안착 일수, 목표 비중(70.0%) 및 참고 비중을 객관적으로 렌더링한다."""
    config = RebalancingAlertConfig()
    event = SignalEvent(
        event_type="RECOVERY_TRIGGERED",
        stage=0,
        market_date=datetime.date(2026, 5, 20),
        target_stock_ratio=70.0,
        consecutive_days=20,
    )
    evaluation = SignalEvaluation(
        latest_market_date=datetime.date(2026, 5, 20),
        latest_sp500_close=5950.0,
        sp500_ath=6000.0,
        mdd_pct=-0.83,
        latest_vix=14.2,
        recent_max_vix=18.9,
        raw_stage=0,
        consecutive_days={1: 0, 2: 0, 3: 0},
        recovery_consecutive_days=20,
    )

    msg = render_rebalancing_alert(
        event=event,
        evaluation=evaluation,
        config=config,
        portfolio_stock_ratio=84.5,
    )

    assert "환원" in msg
    assert "7:3" in msg
    assert "2026-05-20" in msg
    assert "5,950.00" in msg
    assert "6,000.00" in msg
    assert "-0.83%" in msg
    assert "14.20" in msg
    assert "18.90" in msg
    assert "20거래일" in msg
    assert "70.0%" in msg
    assert "84.50%" in msg
    for phrase in FORBIDDEN_SUBJECTIVE_PHRASES:
        assert phrase not in msg


def test_render_rebalancing_signal_status_includes_metrics_and_thresholds():
    """/signal 현황 메시지에 시장 지표, 국면, 연속 일수, 참고 주식 비중 및 적용 기준 요약이 모두 포함된다."""
    status = {
        "latest_market_date": "2026-03-10",
        "sp500_close": 5400.25,
        "sp500_ath": 6000.0,
        "mdd_pct": -10.0,
        "vix": 23.5,
        "recent_max_vix": 25.8,
        "vix_lookback_days": 20,
        "phase": "FEAR_WATCH",
        "phase_label": "공포 1단계 관찰 중 (조정장)",
        "raw_stage": 1,
        "confirmed_stage": 0,
        "target_stock_ratio": 80.0,
        "consecutive_days": {"1": 2, "2": 0, "3": 0},
        "recovery_consecutive_days": 0,
        "portfolio_stock_ratio": 71.2,
        "thresholds": {
            "enabled": True,
            "check_time": "07:30",
            "vix_lookback_days": 20,
            "confirm_days": 3,
            "initial_alert_cooldown_days": 5,
            "recovery_mdd_threshold": -2.0,
            "recovery_vix_threshold": 20.0,
            "recovery_confirm_days": 20,
            "stages": [
                {"stage": 1, "name": "조정장", "mdd_threshold": -9.5, "vix_threshold": 20.0, "target_stock_ratio": 80.0},
                {"stage": 2, "name": "약세장", "mdd_threshold": -19.0, "vix_threshold": 30.0, "target_stock_ratio": 90.0},
                {"stage": 3, "name": "패닉/위기", "mdd_threshold": -29.0, "vix_threshold": 40.0, "target_stock_ratio": 95.0},
            ],
        },
    }

    msg = render_rebalancing_signal_status(status)

    assert "2026-03-10" in msg
    assert "5,400.25" in msg
    assert "6,000.00" in msg
    assert "-10.00%" in msg
    assert "23.50" in msg
    assert "25.80" in msg
    assert "공포 1단계 관찰 중 (조정장)" in msg
    assert "80.0%" in msg
    assert "71.20%" in msg
    assert "1단계: 2거래일" in msg
    assert "0/20거래일" in msg
    assert "조정장" in msg and "-9.5%" in msg and "20.0" in msg
    assert "약세장" in msg and "-19.0%" in msg and "30.0" in msg
    assert "패닉/위기" in msg and "-29.0%" in msg and "40.0" in msg
    assert "-2.0%" in msg and "07:30" in msg
    for phrase in FORBIDDEN_SUBJECTIVE_PHRASES:
        assert phrase not in msg


# ============================================================================
# 2. /signal 명령어 핸들러, 라우팅, 공식 명령어 목록 및 /help 테스트
# ============================================================================


def _create_in_memory_session_factory():
    """인메모리 SQLite 세션 팩토리 및 엔진을 생성합니다."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine)


def _seed_signal_prices(db, gspc_points, vix_points):
    """테스트 DB에 ^GSPC 및 ^VIX 일봉 캐시 데이터를 적재합니다."""
    for price_date, close_price in gspc_points:
        db.add(HistoricalPrice(ticker="^GSPC", price_date=price_date, close_price=close_price))
    for price_date, close_price in vix_points:
        db.add(HistoricalPrice(ticker="^VIX", price_date=price_date, close_price=close_price))
    db.commit()


def test_help_message_includes_signal_command():
    """HELP_MESSAGE에 /signal 명령어 안내가 포함되어 있어야 합니다."""
    assert "/signal" in HELP_MESSAGE


@pytest.mark.asyncio
async def test_register_bot_commands_includes_signal():
    """register_bot_commands 호출 시 텔레그램 공식 명령어 목록에 signal이 등록되어야 합니다."""
    mock_client = AsyncMock(spec=TelegramClient)
    mock_client.set_my_commands = AsyncMock(return_value=True)
    bot = TelegramBot(
        config=TelegramConfig(bot_token="test_token", allowed_user_ids=[12345]),
        client=mock_client,
    )

    await bot.register_bot_commands()

    mock_client.set_my_commands.assert_awaited_once()
    commands = mock_client.set_my_commands.await_args[0][0]
    command_names = [item["command"] for item in commands]
    assert "signal" in command_names


@pytest.mark.asyncio
async def test_cli_command_handler_dispatches_signal_command_with_fake_market():
    """CLICommandHandler가 /signal 명령어를 디스패치하여 지표·국면·기준 요약을 반환한다."""
    engine, session_factory = _create_in_memory_session_factory()
    try:
        d1 = datetime.date(2026, 3, 9)
        d2 = datetime.date(2026, 3, 10)
        d3 = datetime.date(2026, 3, 11)
        with session_factory() as db:
            _seed_signal_prices(
                db,
                [(d1, 6000.0), (d2, 5400.0), (d3, 5350.0)],
                [(d1, 15.0), (d2, 22.0), (d3, 24.0)],
            )

        fake_adapter = FakeMarketAdapter()
        mock_client = AsyncMock(spec=TelegramClient)
        config = TelegramConfig(bot_token="test_token", allowed_user_ids=[12345])
        handler = CLICommandHandler(
            client=mock_client,
            config=config,
            session_factory=session_factory,
            provider_factory=lambda db: MarketDataProvider(
                db=db, kr_adapter=fake_adapter, us_adapter=fake_adapter
            ),
        )

        assert "/signal" in handler.handlers
        await handler.process_cli_command(12345, "/signal")

        mock_client.send_chat_action.assert_awaited_once_with(12345, "typing")
        mock_client.send_message.assert_awaited_once()
        sent_text = mock_client.send_message.await_args[0][1]
        assert "2026-03-11" in sent_text
        assert "5,350.00" in sent_text
        assert "6,000.00" in sent_text
        assert "-10.83%" in sent_text
        assert "24.00" in sent_text
        assert "공포 1단계 관찰 중" in sent_text
        assert "1단계: 2거래일" in sent_text
        assert "조정장" in sent_text
        assert "약세장" in sent_text
        assert "패닉/위기" in sent_text
        for phrase in FORBIDDEN_SUBJECTIVE_PHRASES:
            assert phrase not in sent_text
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_cli_command_handler_signal_handles_errors_gracefully(monkeypatch):
    """/signal 조회 중 예외 발생 시 오류 안내 메시지를 전송한다."""
    from src.backend.telegram.commands import signal as signal_cmd

    async def _boom(**_kwargs):
        raise RuntimeError("signal boom")

    monkeypatch.setattr(signal_cmd, "get_rebalancing_signal_status", _boom)
    mock_client = AsyncMock(spec=TelegramClient)
    config = TelegramConfig(bot_token="test_token", allowed_user_ids=[12345])
    handler = CLICommandHandler(
        client=mock_client,
        config=config,
        session_factory=lambda: MagicMock(),
        provider_factory=lambda _db: MagicMock(),
    )

    await handler.process_cli_command(12345, "/signal")

    mock_client.send_message.assert_awaited_once()
    sent_text = mock_client.send_message.await_args[0][1]
    assert "⚠️" in sent_text
    assert "signal boom" in sent_text


# ============================================================================
# 3. RebalancingAlertScheduler 일일 알림 스케줄러 테스트
# ============================================================================


def test_rebalancing_scheduler_schedule_window_enabled_and_dedup():
    """enabled, 화~토 KST 설정 시각, UTC→KST 변환 및 당일 중복 방지 조건을 검증한다."""
    kst = ZoneInfo("Asia/Seoul")
    utc = ZoneInfo("UTC")
    alert_cfg = RebalancingAlertConfig(enabled=True, check_time="07:30")
    scheduler = RebalancingAlertScheduler(
        client=AsyncMock(spec=TelegramClient),
        config=TelegramConfig(bot_token="test", allowed_user_ids=[111]),
        alert_config_getter=lambda: alert_cfg,
    )

    # 화요일 07:30 KST -> 실행
    tue_0730 = datetime.datetime(2026, 3, 10, 7, 30, 10, tzinfo=kst)
    assert scheduler.should_trigger(tue_0730) is True
    # 토요일 07:30 KST -> 실행
    sat_0730 = datetime.datetime(2026, 3, 14, 7, 30, 0, tzinfo=kst)
    assert scheduler.should_trigger(sat_0730) is True
    # UTC 2026-03-09 22:30 == KST 2026-03-10 07:30 (화) -> 실행
    assert scheduler.should_trigger(datetime.datetime(2026, 3, 9, 22, 30, tzinfo=utc)) is True

    # 비실행: 월요일(0), 일요일(6), 다른 시각
    assert scheduler.should_trigger(datetime.datetime(2026, 3, 9, 7, 30, tzinfo=kst)) is False
    assert scheduler.should_trigger(datetime.datetime(2026, 3, 15, 7, 30, tzinfo=kst)) is False
    assert scheduler.should_trigger(datetime.datetime(2026, 3, 10, 7, 29, tzinfo=kst)) is False
    assert scheduler.should_trigger(datetime.datetime(2026, 3, 10, 7, 31, tzinfo=kst)) is False

    # 당일 중복 방지
    scheduler.record_run(tue_0730.date())
    assert scheduler.should_trigger(tue_0730) is False

    # disabled=False -> 실행 안 함
    disabled_cfg = RebalancingAlertConfig(enabled=False, check_time="07:30")
    disabled_scheduler = RebalancingAlertScheduler(
        client=AsyncMock(spec=TelegramClient),
        config=TelegramConfig(bot_token="test", allowed_user_ids=[111]),
        alert_config_getter=lambda: disabled_cfg,
    )
    assert disabled_scheduler.should_trigger(sat_0730) is False

    # 커스텀 시각 08:15
    custom_cfg = RebalancingAlertConfig(enabled=True, check_time="08:15")
    custom_scheduler = RebalancingAlertScheduler(
        client=AsyncMock(spec=TelegramClient),
        config=TelegramConfig(bot_token="test", allowed_user_ids=[111]),
        alert_config_getter=lambda: custom_cfg,
    )
    assert custom_scheduler.should_trigger(datetime.datetime(2026, 3, 11, 8, 15, tzinfo=kst)) is True
    assert custom_scheduler.should_trigger(datetime.datetime(2026, 3, 11, 7, 30, tzinfo=kst)) is False


@pytest.mark.asyncio
async def test_rebalancing_scheduler_skips_us_market_holiday():
    """직전 미국 날짜가 NYSE 공휴일이면 동기화·평가·발송을 모두 스킵한다."""
    engine, session_factory = _create_in_memory_session_factory()
    try:
        # 2026-07-03(금)은 독립기념일 대체휴일(NYSE 휴장) -> KST 2026-07-04(토) 07:30 실행 시 스킵
        kst_sat = datetime.datetime(2026, 7, 4, 7, 30, tzinfo=ZoneInfo("Asia/Seoul"))
        fake_adapter = FakeMarketAdapter()
        fake_adapter.get_historical_prices = AsyncMock(return_value=[])
        mock_client = AsyncMock(spec=TelegramClient)

        scheduler = RebalancingAlertScheduler(
            client=mock_client,
            config=TelegramConfig(bot_token="test", allowed_user_ids=[111, 222]),
            alert_config_getter=lambda: RebalancingAlertConfig(enabled=True, check_time="07:30"),
            session_factory=session_factory,
            provider_factory=lambda db: MarketDataProvider(
                db=db, kr_adapter=fake_adapter, us_adapter=fake_adapter
            ),
        )

        sent_count = await scheduler.check_and_alert(now=kst_sat)

        assert sent_count == 0
        fake_adapter.get_historical_prices.assert_not_awaited()
        mock_client.send_message.assert_not_awaited()
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_rebalancing_scheduler_syncs_latest_prices_and_sends_objective_alert():
    """영업일 실행 시 ^GSPC·^VIX 최신 일봉을 동기화하고 상태 머신 이벤트를 허용 사용자에게 발송한다."""
    engine, session_factory = _create_in_memory_session_factory()
    try:
        # 2026-03-09(월)까지 DB 캐시 적재, 2026-03-10(화) 종가는 어댑터에만 존재
        d1 = datetime.date(2026, 3, 9)
        d2 = datetime.date(2026, 3, 10)
        with session_factory() as db:
            _seed_signal_prices(db, [(d1, 6000.0)], [(d1, 15.0)])

        fake_adapter = FakeMarketAdapter()
        fake_adapter.set_historical_prices("^GSPC", {d1: 6000.0, d2: 5400.0})
        fake_adapter.set_historical_prices("^VIX", {d1: 15.0, d2: 24.0})

        mock_client = AsyncMock(spec=TelegramClient)
        scheduler = RebalancingAlertScheduler(
            client=mock_client,
            config=TelegramConfig(bot_token="test", allowed_user_ids=[111, 222]),
            alert_config_getter=lambda: RebalancingAlertConfig(enabled=True, check_time="07:30"),
            session_factory=session_factory,
            provider_factory=lambda db: MarketDataProvider(
                db=db, kr_adapter=fake_adapter, us_adapter=fake_adapter
            ),
        )

        # KST 2026-03-11(수) 07:30 -> 직전 미국 날짜 2026-03-10(화) 영업일
        kst_wed = datetime.datetime(2026, 3, 11, 7, 30, tzinfo=ZoneInfo("Asia/Seoul"))
        event_count = await scheduler.check_and_alert(now=kst_wed)

        assert event_count == 1
        assert mock_client.send_message.await_count == 2
        recipients = {call.args[0] for call in mock_client.send_message.await_args_list}
        assert recipients == {111, 222}
        sent_text = mock_client.send_message.await_args_list[0].args[1]
        assert "2026-03-10" in sent_text
        assert "5,400.00" in sent_text
        assert "-10.00%" in sent_text
        assert "24.00" in sent_text
        assert "80.0%" in sent_text
        for phrase in FORBIDDEN_SUBJECTIVE_PHRASES:
            assert phrase not in sent_text

        # DB에 최신 일봉과 상태가 영속화되었는지 확인
        with session_factory() as db:
            latest_gspc = (
                db.query(HistoricalPrice)
                .filter(HistoricalPrice.ticker == "^GSPC", HistoricalPrice.price_date == d2)
                .first()
            )
            assert latest_gspc is not None and latest_gspc.close_price == 5400.0
            state = db.query(RebalancingAlertState).first()
            assert state is not None
            assert state.last_checked_market_date == d2
            assert state.notified_initial_stage == 1

        # 동일 거래일 재실행 시 중복 발송 없음
        second_count = await scheduler.check_and_alert(
            now=datetime.datetime(2026, 3, 12, 7, 30, tzinfo=ZoneInfo("Asia/Seoul"))
        )
        assert second_count == 0
        assert mock_client.send_message.await_count == 2
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_rebalancing_scheduler_sends_multiple_events_on_same_day():
    """동일 거래일에 1단계 확정과 2단계 최초 도달이 겹치면 두 이벤트를 순서대로 모두 발송한다."""
    engine, session_factory = _create_in_memory_session_factory()
    try:
        d1 = datetime.date(2026, 3, 9)
        d2 = datetime.date(2026, 3, 10)
        d3 = datetime.date(2026, 3, 11)
        d4 = datetime.date(2026, 3, 12)
        # d1: ATH 6000 / VIX 15
        # d2: 5400 (-10%) / VIX 22 -> stage 1 (day 1)
        # d3: 5400 (-10%) / VIX 22 -> stage 1 (day 2)
        # d4: 4800 (-20%) / VIX 32 -> stage 1 확정(3일) + stage 2 최초 도달(1일)
        with session_factory() as db:
            _seed_signal_prices(
                db,
                [(d1, 6000.0), (d2, 5400.0), (d3, 5400.0)],
                [(d1, 15.0), (d2, 22.0), (d3, 22.0)],
            )
            db.add(
                RebalancingAlertState(
                    id=1,
                    active_confirmed_stage=0,
                    notified_initial_stage=1,
                    notified_confirmed_stage=0,
                    last_initial_alert_date=d2,
                    last_checked_market_date=d3,
                )
            )
            db.commit()

        fake_adapter = FakeMarketAdapter()
        fake_adapter.set_historical_prices("^GSPC", {d4: 4800.0})
        fake_adapter.set_historical_prices("^VIX", {d4: 32.0})

        mock_client = AsyncMock(spec=TelegramClient)
        scheduler = RebalancingAlertScheduler(
            client=mock_client,
            config=TelegramConfig(bot_token="test", allowed_user_ids=[111]),
            alert_config_getter=lambda: RebalancingAlertConfig(enabled=True, check_time="07:30"),
            session_factory=session_factory,
            provider_factory=lambda db: MarketDataProvider(
                db=db, kr_adapter=fake_adapter, us_adapter=fake_adapter
            ),
        )

        kst_fri = datetime.datetime(2026, 3, 13, 7, 30, tzinfo=ZoneInfo("Asia/Seoul"))
        event_count = await scheduler.check_and_alert(now=kst_fri)

        assert event_count == 2
        assert mock_client.send_message.await_count == 2
        first_msg = mock_client.send_message.await_args_list[0].args[1]
        second_msg = mock_client.send_message.await_args_list[1].args[1]
        assert "FEAR_CONFIRMED" in first_msg and "공포 1단계" in first_msg
        assert "FEAR_INITIAL" in second_msg and "공포 2단계" in second_msg
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_rebalancing_scheduler_lifecycle():
    """start() 및 stop() 수명주기 제어가 안전하게 동작한다."""
    scheduler = RebalancingAlertScheduler(
        client=AsyncMock(spec=TelegramClient),
        config=TelegramConfig(bot_token="test", allowed_user_ids=[111]),
        alert_config_getter=lambda: RebalancingAlertConfig(enabled=False, check_time="07:30"),
    )
    assert scheduler.is_running is False
    task = scheduler.start(check_interval=0.1)
    assert scheduler.is_running is True
    assert task is not None
    await asyncio.sleep(0.03)
    scheduler.stop()
    await asyncio.sleep(0.01)
    assert scheduler.is_running is False
    assert task.cancelled() or task.done()


def test_render_rebalancing_alert_and_status_preserve_zero_target_stock_ratio():
    """target_stock_ratio=0.0이 falsy 처리되어 70.0%로 치환되지 않아야 한다."""
    config = RebalancingAlertConfig()
    event = SignalEvent(
        event_type="FEAR_INITIAL",
        stage=1,
        market_date=datetime.date(2026, 3, 10),
        target_stock_ratio=0.0,
        consecutive_days=1,
    )
    evaluation = SignalEvaluation(
        latest_market_date=datetime.date(2026, 3, 10),
        latest_sp500_close=5400.0,
        sp500_ath=6000.0,
        mdd_pct=-10.0,
        latest_vix=23.0,
        recent_max_vix=23.0,
        raw_stage=1,
        consecutive_days={1: 1, 2: 0, 3: 0},
        recovery_consecutive_days=0,
    )

    alert_msg = render_rebalancing_alert(event=event, evaluation=evaluation, config=config)
    assert "목표 주식 비중: 0.0%" in alert_msg
    assert "70.0%" not in alert_msg

    status_msg = render_rebalancing_signal_status(
        {
            "latest_market_date": "2026-03-10",
            "sp500_close": 5400.0,
            "sp500_ath": 6000.0,
            "mdd_pct": -10.0,
            "vix": 23.0,
            "recent_max_vix": 23.0,
            "vix_lookback_days": 20,
            "phase_label": "평시",
            "target_stock_ratio": 0.0,
            "consecutive_days": {"1": 0, "2": 0, "3": 0},
            "recovery_consecutive_days": 0,
            "portfolio_stock_ratio": None,
            "thresholds": {},
        }
    )
    assert "목표 주식 비중: 0.0%" in status_msg


@pytest.mark.asyncio
async def test_rebalancing_scheduler_aborts_when_vix_sync_fails():
    """^GSPC만 갱신되고 ^VIX 동기화가 실패하면 stale VIX로 거래일 상태를 확정하지 않고 예외를 전파한다."""
    engine, session_factory = _create_in_memory_session_factory()
    try:
        d1 = datetime.date(2026, 3, 9)
        d2 = datetime.date(2026, 3, 10)
        with session_factory() as db:
            _seed_signal_prices(db, [(d1, 6000.0)], [(d1, 25.0)])

        class _PartialFailAdapter(FakeMarketAdapter):
            async def get_historical_prices(self, ticker, start_date, end_date):
                if ticker == "^VIX":
                    raise RuntimeError("VIX upstream timeout")
                return [{"price_date": d2, "close_price": 5400.0}]

        mock_client = AsyncMock(spec=TelegramClient)
        scheduler = RebalancingAlertScheduler(
            client=mock_client,
            config=TelegramConfig(bot_token="test", allowed_user_ids=[111]),
            alert_config_getter=lambda: RebalancingAlertConfig(enabled=True, check_time="07:30"),
            session_factory=session_factory,
            provider_factory=lambda db: MarketDataProvider(
                db=db, kr_adapter=_PartialFailAdapter(), us_adapter=_PartialFailAdapter()
            ),
        )

        kst_wed = datetime.datetime(2026, 3, 11, 7, 30, tzinfo=ZoneInfo("Asia/Seoul"))
        with pytest.raises(RuntimeError, match="VIX upstream timeout"):
            await scheduler.check_and_alert(now=kst_wed)

        mock_client.send_message.assert_not_awaited()
        with session_factory() as db:
            assert db.query(RebalancingAlertState).first() is None
            # 부분 동기화 방지: ^VIX 실패 시 먼저 조회된 ^GSPC도 커밋되지 않아야 한다
            gspc_d2 = (
                db.query(HistoricalPrice)
                .filter(HistoricalPrice.ticker == "^GSPC", HistoricalPrice.price_date == d2)
                .first()
            )
            assert gspc_d2 is None
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_rebalancing_scheduler_retries_failed_telegram_delivery():
    """일부 사용자에게 발송이 실패하면 다음 재시도 시 실패 사용자에게만 재전송한다."""
    engine, session_factory = _create_in_memory_session_factory()
    try:
        d1 = datetime.date(2026, 3, 9)
        d2 = datetime.date(2026, 3, 10)
        with session_factory() as db:
            _seed_signal_prices(db, [(d1, 6000.0)], [(d1, 15.0)])

        fake_adapter = FakeMarketAdapter()
        fake_adapter.set_historical_prices("^GSPC", {d1: 6000.0, d2: 5400.0})
        fake_adapter.set_historical_prices("^VIX", {d1: 15.0, d2: 24.0})

        mock_client = AsyncMock(spec=TelegramClient)
        # 1차: 111 성공, 222 None(실패) / 2차 재시도: 222 성공
        mock_client.send_message = AsyncMock(side_effect=[1001, None, 1002])

        scheduler = RebalancingAlertScheduler(
            client=mock_client,
            config=TelegramConfig(bot_token="test", allowed_user_ids=[111, 222]),
            alert_config_getter=lambda: RebalancingAlertConfig(enabled=True, check_time="07:30"),
            session_factory=session_factory,
            provider_factory=lambda db: MarketDataProvider(
                db=db, kr_adapter=fake_adapter, us_adapter=fake_adapter
            ),
        )

        kst_wed = datetime.datetime(2026, 3, 11, 7, 30, tzinfo=ZoneInfo("Asia/Seoul"))
        assert await scheduler.check_and_alert(now=kst_wed) == 1
        assert mock_client.send_message.await_count == 2

        await scheduler._flush_pending_deliveries()
        assert mock_client.send_message.await_count == 3
        assert mock_client.send_message.await_args_list[2].args[0] == 222

        # 재전송 완료 후에는 추가 발송 없음
        await scheduler._flush_pending_deliveries()
        assert mock_client.send_message.await_count == 3
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_rebalancing_scheduler_aborts_on_partial_empty_sync():
    """^GSPC는 응답하고 ^VIX가 빈 리스트를 반환하면 부분 동기화를 중단하고 상태를 갱신하지 않는다."""
    engine, session_factory = _create_in_memory_session_factory()
    try:
        d1 = datetime.date(2026, 3, 9)
        d2 = datetime.date(2026, 3, 10)
        with session_factory() as db:
            _seed_signal_prices(db, [(d1, 6000.0)], [(d1, 25.0)])

        class _PartialEmptyAdapter(FakeMarketAdapter):
            async def get_historical_prices(self, ticker, start_date, end_date):
                if ticker == "^VIX":
                    return []
                return [{"price_date": d2, "close_price": 5400.0}]

        mock_client = AsyncMock(spec=TelegramClient)
        scheduler = RebalancingAlertScheduler(
            client=mock_client,
            config=TelegramConfig(bot_token="test", allowed_user_ids=[111]),
            alert_config_getter=lambda: RebalancingAlertConfig(enabled=True, check_time="07:30"),
            session_factory=session_factory,
            provider_factory=lambda db: MarketDataProvider(
                db=db, kr_adapter=_PartialEmptyAdapter(), us_adapter=_PartialEmptyAdapter()
            ),
        )

        kst_wed = datetime.datetime(2026, 3, 11, 7, 30, tzinfo=ZoneInfo("Asia/Seoul"))
        with pytest.raises(RuntimeError, match="부분 시계열 동기화"):
            await scheduler.check_and_alert(now=kst_wed)

        mock_client.send_message.assert_not_awaited()
        with session_factory() as db:
            assert db.query(RebalancingAlertState).first() is None
            assert (
                db.query(HistoricalPrice)
                .filter(HistoricalPrice.ticker == "^GSPC", HistoricalPrice.price_date == d2)
                .first()
                is None
            )
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_rebalancing_scheduler_drops_delivery_after_max_retries():
    """영구 발송 실패 시 최대 재시도(3회) 초과 후 대기열에서 폐기한다."""
    engine, session_factory = _create_in_memory_session_factory()
    try:
        d1 = datetime.date(2026, 3, 9)
        d2 = datetime.date(2026, 3, 10)
        with session_factory() as db:
            _seed_signal_prices(db, [(d1, 6000.0)], [(d1, 15.0)])

        fake_adapter = FakeMarketAdapter()
        fake_adapter.set_historical_prices("^GSPC", {d1: 6000.0, d2: 5400.0})
        fake_adapter.set_historical_prices("^VIX", {d1: 15.0, d2: 24.0})

        mock_client = AsyncMock(spec=TelegramClient)
        mock_client.send_message = AsyncMock(return_value=None)

        scheduler = RebalancingAlertScheduler(
            client=mock_client,
            config=TelegramConfig(bot_token="test", allowed_user_ids=[111]),
            alert_config_getter=lambda: RebalancingAlertConfig(enabled=True, check_time="07:30"),
            session_factory=session_factory,
            provider_factory=lambda db: MarketDataProvider(
                db=db, kr_adapter=fake_adapter, us_adapter=fake_adapter
            ),
        )

        kst_wed = datetime.datetime(2026, 3, 11, 7, 30, tzinfo=ZoneInfo("Asia/Seoul"))
        assert await scheduler.check_and_alert(now=kst_wed) == 1  # 1차 시도
        await scheduler._flush_pending_deliveries()  # 2차 시도
        await scheduler._flush_pending_deliveries()  # 3차 시도 후 폐기
        await scheduler._flush_pending_deliveries()  # 더 이상 호출되지 않음

        assert mock_client.send_message.await_count == 3
    finally:
        engine.dispose()
