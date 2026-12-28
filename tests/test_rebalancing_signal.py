# -*- coding: utf-8 -*-
"""동적 리밸런싱 신호 평가 엔진, 상태 머신 및 시장 신호 API 테스트 모듈입니다."""

import datetime

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from src.backend.config import RebalancingAlertConfig
from src.backend.migrations import run_migrations
from src.backend.models import HistoricalPrice, RebalancingAlertState
from src.backend.services.rebalancing_signal_service import (
    SignalEvaluation,
    evaluate_and_advance_state,
    evaluate_signal_series,
    get_or_create_alert_state,
)


def _make_alembic_config(db_url: str, engine) -> Config:
    """격리된 테스트 DB용 Alembic Config 객체를 생성합니다."""
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.attributes["connection"] = engine
    return cfg


def test_rebalancing_alert_states_migration_upgrade_and_downgrade(tmp_path):
    """Alembic 마이그레이션이 rebalancing_alert_states 테이블을 생성하고 downgrade/upgrade 왕복을 지원한다."""
    db_file = tmp_path / "signal_migration.db"
    db_url = f"sqlite:///{db_file}"
    backup_dir = tmp_path / "backups"
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text(f'[backup]\npath = "{backup_dir.as_posix()}"\n', encoding="utf-8")

    engine = create_engine(db_url)
    try:
        run_migrations(engine, settings_path=settings_file)

        inspector = inspect(engine)
        assert "rebalancing_alert_states" in inspector.get_table_names()

        columns = {col["name"] for col in inspector.get_columns("rebalancing_alert_states")}
        expected_columns = {
            "id",
            "active_confirmed_stage",
            "notified_initial_stage",
            "notified_confirmed_stage",
            "last_initial_alert_date",
            "last_checked_market_date",
            "last_event_type",
            "last_event_at",
            "updated_at",
        }
        assert expected_columns.issubset(columns)

        cfg = _make_alembic_config(db_url, engine)
        script = ScriptDirectory.from_config(cfg)
        head_rev = script.get_current_head()
        head_script = script.get_revision(head_rev)
        prev_rev = head_script.down_revision

        with engine.connect() as conn:
            assert MigrationContext.configure(conn).get_current_revision() == head_rev

        command.downgrade(cfg, prev_rev)
        inspector = inspect(engine)
        assert "rebalancing_alert_states" not in inspector.get_table_names()

        command.upgrade(cfg, "head")
        inspector = inspect(engine)
        assert "rebalancing_alert_states" in inspector.get_table_names()
    finally:
        engine.dispose()


def _us_weekdays(start: datetime.date, count: int) -> list[datetime.date]:
    """주말을 제외한 연속 평일 날짜 목록을 반환합니다."""
    days: list[datetime.date] = []
    curr = start
    while len(days) < count:
        if curr.weekday() < 5:
            days.append(curr)
        curr += datetime.timedelta(days=1)
    return days


def test_evaluate_signal_series_computes_ath_mdd_vix_ffill_and_consecutive_stages():
    """누적 ATH 대비 MDD, VIX Forward-fill, 최근 N거래일 최고 VIX 및 단계별 연속일수를 정확히 계산한다."""
    config = RebalancingAlertConfig(vix_lookback_days=3, confirm_days=3)
    dates = _us_weekdays(datetime.date(2025, 1, 6), 6)
    # Day 0: 1000 (ATH=1000, MDD=0.0%), VIX=15
    # Day 1: 1200 (ATH=1200, MDD=0.0%), VIX=22 (스파이크)
    # Day 2: 1080 (ATH=1200, MDD=-10.0%), VIX 결측 -> 전일 22 Forward-fill -> raw_stage=1
    # Day 3: 960  (ATH=1200, MDD=-20.0%), VIX=31 -> recent_max_vix=31 -> raw_stage=2
    # Day 4: 960  (ATH=1200, MDD=-20.0%), VIX=18 -> recent_max_vix=max(22,31,18)=31 -> raw_stage=2
    # Day 5: 840  (ATH=1200, MDD=-30.0%), VIX=41 -> recent_max_vix=41 -> raw_stage=3
    gspc = [
        (dates[0], 1000.0),
        (dates[1], 1200.0),
        (dates[2], 1080.0),
        (dates[3], 960.0),
        (dates[4], 960.0),
        (dates[5], 840.0),
    ]
    vix = [
        (dates[0], 15.0),
        (dates[1], 22.0),
        # dates[2]는 Forward-fill 검증을 위해 의도적으로 결측 처리
        (dates[3], 31.0),
        (dates[4], 18.0),
        (dates[5], 41.0),
    ]

    result = evaluate_signal_series(gspc, vix, config)

    assert result.latest_market_date == dates[5]
    assert result.latest_sp500_close == 840.0
    assert result.sp500_ath == 1200.0
    assert result.mdd_pct == -30.0
    assert result.latest_vix == 41.0
    assert result.recent_max_vix == 41.0
    assert result.raw_stage == 3
    # raw_stage 시퀀스: [0, 0, 1, 2, 2, 3]
    assert result.consecutive_days == {1: 4, 2: 3, 3: 1}
    assert result.recovery_consecutive_days == 0

    # Day 4 시점 절단 검증: 당일 VIX=18이지만 직전 3거래일 최고 VIX=31로 2단계 유지
    day4_result = evaluate_signal_series(gspc[:5], vix[:4], config)
    assert day4_result.latest_vix == 18.0
    assert day4_result.recent_max_vix == 31.0
    assert day4_result.raw_stage == 2
    assert day4_result.consecutive_days == {1: 3, 2: 2, 3: 0}

    # Day 2 시점 절단 검증: VIX 결측이 직전 유효값(22.0)으로 Forward-fill됨
    day2_result = evaluate_signal_series(gspc[:3], vix[:2], config)
    assert day2_result.latest_vix == 22.0
    assert day2_result.raw_stage == 1
    assert day2_result.consecutive_days == {1: 1, 2: 0, 3: 0}


def test_evaluate_signal_series_vix_lookback_window_expires_and_recovery_counts():
    """직전 N거래일 창을 벗어난 VIX 스파이크는 만료되고, 환원 안착 연속일수가 정확히 누적된다."""
    config = RebalancingAlertConfig(
        vix_lookback_days=2,
        recovery_mdd_threshold=-2.0,
        recovery_vix_threshold=20.0,
        recovery_confirm_days=3,
    )
    dates = _us_weekdays(datetime.date(2025, 2, 3), 5)
    gspc = [
        (dates[0], 1000.0),
        (dates[1], 900.0),   # MDD -10.0%, VIX 25 -> raw_stage 1
        (dates[2], 900.0),   # MDD -10.0%, VIX 15 -> lookback(2일)=[25, 15] -> raw_stage 1
        (dates[3], 900.0),   # MDD -10.0%, VIX 15 -> lookback(2일)=[15, 15] -> raw_stage 0
        (dates[4], 990.0),   # MDD -1.0%, VIX 15 -> recovery 충족(1일차)
    ]
    vix = [
        (dates[0], 14.0),
        (dates[1], 25.0),
        (dates[2], 15.0),
        (dates[3], 15.0),
        (dates[4], 15.0),
    ]

    day2 = evaluate_signal_series(gspc[:3], vix[:3], config)
    assert day2.recent_max_vix == 25.0
    assert day2.raw_stage == 1

    day3 = evaluate_signal_series(gspc[:4], vix[:4], config)
    assert day3.recent_max_vix == 15.0
    assert day3.raw_stage == 0
    assert day3.recovery_consecutive_days == 0

    day4 = evaluate_signal_series(gspc, vix, config)
    assert day4.mdd_pct == -1.0
    assert day4.raw_stage == 0
    assert day4.recovery_consecutive_days == 1


def test_evaluate_signal_series_handles_empty_and_missing_prior_vix():
    """시계열이 비었거나 최초 VIX 이전 날짜만 있을 때 미래값을 역채움하지 않고 안전하게 처리한다."""
    config = RebalancingAlertConfig()

    empty_res = evaluate_signal_series([], [], config)
    assert empty_res.latest_market_date is None
    assert empty_res.raw_stage == 0
    assert empty_res.consecutive_days == {1: 0, 2: 0, 3: 0}
    assert empty_res.recovery_consecutive_days == 0

    d1, d2 = datetime.date(2025, 1, 2), datetime.date(2025, 1, 3)
    res_no_prior_vix = evaluate_signal_series(
        [(d1, 1000.0), (d2, 900.0)],
        [(datetime.date(2025, 1, 6), 45.0)],
        config,
    )
    assert res_no_prior_vix.latest_market_date == d2
    assert res_no_prior_vix.latest_vix is None
    assert res_no_prior_vix.recent_max_vix is None
    assert res_no_prior_vix.raw_stage == 0
    assert res_no_prior_vix.recovery_consecutive_days == 0


def _make_eval(
    market_date: datetime.date,
    raw_stage: int,
    consecutive_days: dict[int, int] | None = None,
    recovery_consecutive_days: int = 0,
    mdd_pct: float = 0.0,
    vix: float = 15.0,
) -> SignalEvaluation:
    """상태 머신 전이 검증용 SignalEvaluation 객체를 간결하게 생성합니다."""
    return SignalEvaluation(
        latest_market_date=market_date,
        latest_sp500_close=5000.0,
        sp500_ath=5000.0,
        mdd_pct=mdd_pct,
        latest_vix=vix,
        recent_max_vix=vix,
        raw_stage=raw_stage,
        consecutive_days=consecutive_days or {1: 0, 2: 0, 3: 0},
        recovery_consecutive_days=recovery_consecutive_days,
    )


def test_state_machine_full_fear_cycle_duplicate_suppression_and_recovery_reset(db_session):
    """최초 도달→연속 확정→상위 승격→동일 사이클 중복 차단→환원 안착 리셋 전이를 검증한다."""
    config = RebalancingAlertConfig(confirm_days=3, recovery_confirm_days=20, initial_alert_cooldown_days=5)
    dates = _us_weekdays(datetime.date(2025, 3, 3), 10)
    fixed_now = datetime.datetime(2025, 3, 10, 22, 30, 0)

    # 1. 공포 1단계 1일차 -> FEAR_INITIAL(1)
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[0], raw_stage=1, consecutive_days={1: 1, 2: 0, 3: 0}, mdd_pct=-10.0, vix=22.0),
        config,
        now=fixed_now,
    )
    assert [(e.event_type, e.stage) for e in events] == [("FEAR_INITIAL", 1)]

    # 2. 동일 거래일 재평가 -> 중복 생략
    dup_events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[0], raw_stage=2, consecutive_days={1: 1, 2: 1, 3: 0}, mdd_pct=-20.0, vix=32.0),
        config,
        now=fixed_now,
    )
    assert dup_events == []

    # 3. 1단계 2일차 -> 이벤트 없음
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[1], raw_stage=1, consecutive_days={1: 2, 2: 0, 3: 0}, mdd_pct=-11.0, vix=23.0),
        config,
        now=fixed_now,
    )
    assert events == []

    # 4. 1단계 3일차 확정 -> FEAR_CONFIRMED(1)
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[2], raw_stage=1, consecutive_days={1: 3, 2: 0, 3: 0}, mdd_pct=-12.0, vix=24.0),
        config,
        now=fixed_now,
    )
    assert [(e.event_type, e.stage) for e in events] == [("FEAR_CONFIRMED", 1)]

    # 5. 1단계 4일차 -> 동일 사이클 중복 차단
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[3], raw_stage=1, consecutive_days={1: 4, 2: 0, 3: 0}, mdd_pct=-12.5, vix=24.0),
        config,
        now=fixed_now,
    )
    assert events == []

    # 6. 상위 2단계 승격 최초 도달 -> FEAR_INITIAL(2)
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[4], raw_stage=2, consecutive_days={1: 5, 2: 1, 3: 0}, mdd_pct=-20.0, vix=31.0),
        config,
        now=fixed_now,
    )
    assert [(e.event_type, e.stage) for e in events] == [("FEAR_INITIAL", 2)]

    # 7. 환원 안착 19일차 -> 아직 트리거 미발동
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[5], raw_stage=0, consecutive_days={1: 0, 2: 0, 3: 0}, recovery_consecutive_days=19, mdd_pct=-1.0, vix=15.0),
        config,
        now=fixed_now,
    )
    assert events == []

    # 8. 환원 안착 20일차 -> RECOVERY_TRIGGERED 및 사이클 완전 리셋
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[6], raw_stage=0, consecutive_days={1: 0, 2: 0, 3: 0}, recovery_consecutive_days=20, mdd_pct=-0.5, vix=14.0),
        config,
        now=fixed_now,
    )
    assert [(e.event_type, e.stage) for e in events] == [("RECOVERY_TRIGGERED", 0)]

    state = get_or_create_alert_state(db_session)
    assert state.active_confirmed_stage == 0
    assert state.notified_initial_stage == 0
    assert state.notified_confirmed_stage == 0
    assert state.last_initial_alert_date is None
    assert state.last_checked_market_date == dates[6]
    assert state.last_event_type == "RECOVERY_TRIGGERED"
    assert state.last_event_at == fixed_now

    # 9. 평시 상태에서 환원 21일차 -> 재발송 없음
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(dates[7], raw_stage=0, consecutive_days={1: 0, 2: 0, 3: 0}, recovery_consecutive_days=21, mdd_pct=-0.2, vix=13.0),
        config,
        now=fixed_now,
    )
    assert events == []


def test_state_machine_same_day_confirm_and_higher_stage_initial(db_session):
    """동일 거래일에 하위 단계 확정과 상위 단계 최초 도달이 겹치면 두 이벤트를 순차 반환한다."""
    config = RebalancingAlertConfig(confirm_days=3)
    d1, d2, d3 = _us_weekdays(datetime.date(2025, 4, 7), 3)

    evaluate_and_advance_state(
        db_session,
        _make_eval(d1, raw_stage=1, consecutive_days={1: 1, 2: 0, 3: 0}, mdd_pct=-10.0, vix=22.0),
        config,
    )
    evaluate_and_advance_state(
        db_session,
        _make_eval(d2, raw_stage=1, consecutive_days={1: 2, 2: 0, 3: 0}, mdd_pct=-12.0, vix=24.0),
        config,
    )
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(d3, raw_stage=2, consecutive_days={1: 3, 2: 1, 3: 0}, mdd_pct=-21.0, vix=33.0),
        config,
    )

    assert [(e.event_type, e.stage) for e in events] == [
        ("FEAR_CONFIRMED", 1),
        ("FEAR_INITIAL", 2),
    ]
    state = get_or_create_alert_state(db_session)
    assert state.active_confirmed_stage == 1
    assert state.notified_confirmed_stage == 1
    assert state.notified_initial_stage == 2
    assert state.last_initial_alert_date == d3


def test_state_machine_unconfirmed_spike_release_and_cooldown_rules(db_session):
    """미확정 1단계 해제 시 notified_initial_stage만 리셋되고, 쿨다운은 NYSE 거래일 기준으로 적용된다."""
    config = RebalancingAlertConfig(confirm_days=3, initial_alert_cooldown_days=5)
    # 2025-01-17(금) 최초 1단계 알림 -> 2025-01-20(월)는 MLK Day(NYSE 휴장일)!
    fri_alert = datetime.date(2025, 1, 17)
    tue_release = datetime.date(2025, 1, 21)     # 경과 1거래일
    fri_blocked = datetime.date(2025, 1, 24)     # 경과 4거래일 (MLK 제외: 화, 수, 목, 금)
    mon_allowed = datetime.date(2025, 1, 27)     # 경과 5거래일 -> 쿨다운 만료!

    events = evaluate_and_advance_state(
        db_session,
        _make_eval(fri_alert, raw_stage=1, consecutive_days={1: 1, 2: 0, 3: 0}, mdd_pct=-10.0, vix=21.0),
        config,
    )
    assert [(e.event_type, e.stage) for e in events] == [("FEAR_INITIAL", 1)]

    # 미확정 스파이크 해제: notified_initial_stage=0 리셋, last_initial_alert_date 유지
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(tue_release, raw_stage=0, consecutive_days={1: 0, 2: 0, 3: 0}, mdd_pct=-5.0, vix=18.0),
        config,
    )
    assert events == []
    state = get_or_create_alert_state(db_session)
    assert state.notified_initial_stage == 0
    assert state.last_initial_alert_date == fri_alert

    # 4거래일 경과 시 1단계 재진입 -> 쿨다운으로 스킵
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(fri_blocked, raw_stage=1, consecutive_days={1: 1, 2: 0, 3: 0}, mdd_pct=-10.0, vix=21.0),
        config,
    )
    assert events == []

    # 5거래일 경과 시 1단계 재진입 -> 쿨다운 통과, 재발송 허용
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(mon_allowed, raw_stage=1, consecutive_days={1: 2, 2: 0, 3: 0}, mdd_pct=-10.5, vix=22.0),
        config,
    )
    assert [(e.event_type, e.stage) for e in events] == [("FEAR_INITIAL", 1)]

    # 쿨다운 기간 중이더라도 상위 2단계 진입은 즉시 통과
    tue_stage2 = datetime.date(2025, 1, 28)
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(tue_stage2, raw_stage=2, consecutive_days={1: 3, 2: 1, 3: 0}, mdd_pct=-20.0, vix=32.0),
        config,
    )
    assert [(e.event_type, e.stage) for e in events] == [
        ("FEAR_CONFIRMED", 1),
        ("FEAR_INITIAL", 2),
    ]


def test_state_machine_unconfirmed_stage2_bypasses_stage1_cooldown(db_session):
    """미확정 1단계 쿨다운 중이라도 2단계 최초 도달은 쿨다운을 무시하고 발송된다."""
    config = RebalancingAlertConfig(confirm_days=3, initial_alert_cooldown_days=5)
    d1, d2, d3 = _us_weekdays(datetime.date(2025, 5, 5), 3)

    evaluate_and_advance_state(
        db_session,
        _make_eval(d1, raw_stage=1, consecutive_days={1: 1, 2: 0, 3: 0}),
        config,
    )
    evaluate_and_advance_state(
        db_session,
        _make_eval(d2, raw_stage=0, consecutive_days={1: 0, 2: 0, 3: 0}),
        config,
    )
    events = evaluate_and_advance_state(
        db_session,
        _make_eval(d3, raw_stage=2, consecutive_days={1: 1, 2: 1, 3: 0}),
        config,
    )
    assert [(e.event_type, e.stage) for e in events] == [("FEAR_INITIAL", 2)]


def test_state_machine_persists_across_sessions_on_sqlite_file(tmp_path):
    """파일 기반 SQLite에서 새 세션(서버 재시작 시뮬레이션)으로 열어도 사이클 상태가 유지된다."""
    db_file = tmp_path / "persist_signal.db"
    backup_dir = tmp_path / "backups"
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text(f'[backup]\npath = "{backup_dir.as_posix()}"\n', encoding="utf-8")

    engine = create_engine(f"sqlite:///{db_file}")
    try:
        run_migrations(engine, settings_path=settings_file)
        SessionFactory = sessionmaker(bind=engine)
        config = RebalancingAlertConfig(confirm_days=3)
        d1 = datetime.date(2025, 6, 2)

        with SessionFactory() as session1:
            events1 = evaluate_and_advance_state(
                session1,
                _make_eval(d1, raw_stage=1, consecutive_days={1: 3, 2: 0, 3: 0}),
                config,
            )
            assert [(e.event_type, e.stage) for e in events1] == [("FEAR_CONFIRMED", 1)]

        with SessionFactory() as session2:
            state = get_or_create_alert_state(session2)
            assert state.active_confirmed_stage == 1
            assert state.notified_confirmed_stage == 1
            assert state.last_checked_market_date == d1
            assert evaluate_and_advance_state(
                session2,
                _make_eval(d1, raw_stage=1, consecutive_days={1: 3, 2: 0, 3: 0}),
                config,
            ) == []
    finally:
        engine.dispose()


def _write_test_settings(tmp_path, extra_toml: str = "") -> str:
    """격리된 임시 settings.toml 파일을 생성하고 경로 문자열을 반환합니다."""
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text(
        '[database]\nurl = "sqlite:///:memory:"\n' + extra_toml,
        encoding="utf-8",
    )
    return str(settings_file)


def test_api_rebalancing_signal_loads_from_fake_adapter_and_returns_full_payload(
    asgi_app,
    db_session,
    fake_market_adapter,
    portfolio_builder,
    monkeypatch,
    tmp_path,
):
    """GET /api/market/rebalancing-signal이 지표·국면·영속 상태·기준표·참고 주식 비중을 반환한다."""
    settings_path = _write_test_settings(
        tmp_path,
        """
[rebalancing_alert]
enabled = true
check_time = "08:00"
vix_lookback_days = 5
confirm_days = 3
initial_alert_cooldown_days = 5
recovery_mdd_threshold = -2.0
recovery_vix_threshold = 20.0
recovery_confirm_days = 20
""",
    )
    monkeypatch.setenv("SETTINGS_PATH", settings_path)

    # 포트폴리오: 초기 현금 10,000,000 KRW -> 주식 8,000,000 KRW 매수 -> 현금 2,000,000 + 주식 8,000,000 = 참고 주식 비중 80.0%
    account = portfolio_builder.with_account(name="일반", provider="키움증권", alias="증권")
    krw = portfolio_builder.with_cash_asset("KRW")
    samsung = portfolio_builder.with_asset("005930", "삼성전자", "주식", "코어(지수)", "KR")
    portfolio_builder.with_transaction(
        account, krw, "INITIAL_BALANCE", datetime.date(2025, 1, 2), quantity=10000000.0, price=1.0, total_amount=10000000.0
    )
    portfolio_builder.with_transaction(
        account, samsung, "BUY", datetime.date(2025, 1, 2), quantity=100.0, price=80000.0, total_amount=8000000.0
    )
    portfolio_builder.commit()
    fake_market_adapter.set_current_price("005930", 80000.0)

    # FakeMarketAdapter에만 ^GSPC / ^VIX 시계열 주입 (DB 비어있음 -> 콜드 스타트 로드 검증)
    dates = _us_weekdays(datetime.date(2025, 3, 3), 4)
    fake_market_adapter.set_historical_prices(
        "^GSPC",
        {
            dates[0]: 6000.0,
            dates[1]: 5400.0,  # MDD -10.0%
            dates[2]: 5400.0,  # MDD -10.0%
            dates[3]: 5400.0,  # MDD -10.0% (3일차 확정)
        },
    )
    fake_market_adapter.set_historical_prices(
        "^VIX",
        {
            dates[0]: 15.0,
            dates[1]: 25.0,
            dates[2]: 19.0,
            dates[3]: 18.0,
        },
    )

    # 기존 영속 상태 사전 주입 (GET 조회 시 변조되지 않아야 함)
    state = RebalancingAlertState(
        id=1,
        active_confirmed_stage=0,
        notified_initial_stage=1,
        notified_confirmed_stage=0,
        last_initial_alert_date=dates[1],
        last_checked_market_date=dates[1],
        last_event_type="FEAR_INITIAL",
    )
    db_session.add(state)
    db_session.commit()

    client = TestClient(asgi_app)
    res = client.get("/api/market/rebalancing-signal")

    assert res.status_code == 200
    body = res.json()
    assert body["latest_market_date"] == dates[3].isoformat()
    assert body["sp500_close"] == 5400.0
    assert body["sp500_ath"] == 6000.0
    assert body["mdd_pct"] == -10.0
    assert body["vix"] == 18.0
    assert body["recent_max_vix"] == 25.0
    assert body["vix_lookback_days"] == 5
    assert body["phase"] == "FEAR_CONFIRMED"
    assert body["raw_stage"] == 1
    assert body["confirmed_stage"] == 1
    assert body["target_stock_ratio"] == 80.0
    assert body["consecutive_days"] == {"1": 3, "2": 0, "3": 0}
    assert body["recovery_consecutive_days"] == 0
    assert body["portfolio_stock_ratio"] == 80.0
    assert body["cycle_state"]["last_checked_market_date"] == dates[1].isoformat()
    assert body["cycle_state"]["notified_initial_stage"] == 1
    assert body["thresholds"]["check_time"] == "08:00"
    assert body["thresholds"]["vix_lookback_days"] == 5
    assert len(body["thresholds"]["stages"]) == 3


def test_api_rebalancing_signal_falls_back_to_null_when_portfolio_lookup_fails(
    asgi_app,
    db_session,
    monkeypatch,
    tmp_path,
):
    """포트폴리오 참고 주식 비중 조회 실패 시 null로 폴백하며 정상 200 응답을 반환한다."""
    monkeypatch.setenv("SETTINGS_PATH", _write_test_settings(tmp_path))

    dates = _us_weekdays(datetime.date(2025, 4, 1), 2)
    db_session.add_all(
        [
            HistoricalPrice(ticker="^GSPC", price_date=dates[0], close_price=5000.0),
            HistoricalPrice(ticker="^GSPC", price_date=dates[1], close_price=5050.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[0], close_price=14.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[1], close_price=13.5),
        ]
    )
    db_session.commit()

    with patch(
        "src.backend.services.rebalancing_signal_service.PortfolioValuation.evaluate",
        new=AsyncMock(side_effect=RuntimeError("valuation error")),
    ):
        client = TestClient(asgi_app)
        res = client.get("/api/market/rebalancing-signal")

    assert res.status_code == 200
    body = res.json()
    assert body["phase"] == "NORMAL"
    assert body["portfolio_stock_ratio"] is None
    assert body["latest_market_date"] == dates[1].isoformat()
    assert body["mdd_pct"] == 0.0
    assert body["recovery_consecutive_days"] == 2
    # GET 호출이 상태 행을 새로 생성하거나 변경하지 않아야 함
    assert db_session.query(RebalancingAlertState).count() == 0


def test_api_rebalancing_signal_returns_no_data_when_empty(
    asgi_app,
    db_session,
    monkeypatch,
    tmp_path,
):
    """시세 데이터가 전혀 없을 때 200 OK와 NO_DATA 상태를 반환하고 DB를 0.0으로 오염시키지 않는다."""
    monkeypatch.setenv("SETTINGS_PATH", _write_test_settings(tmp_path))

    client = TestClient(asgi_app)
    res = client.get("/api/market/rebalancing-signal")

    assert res.status_code == 200
    body = res.json()
    assert body["phase"] == "NO_DATA"
    assert body["latest_market_date"] is None
    assert body["sp500_close"] is None
    assert body["mdd_pct"] is None
    assert body["vix"] is None
    assert body["recent_max_vix"] is None
    assert db_session.query(HistoricalPrice).count() == 0


def test_api_rebalancing_signal_reports_recovery_watch_and_recovery_ready(
    asgi_app,
    db_session,
    monkeypatch,
    tmp_path,
):
    """공포 확정 사이클 이후 환원 조건 진행/충족 시 RECOVERY_WATCH 및 RECOVERY_READY 국면을 구분한다."""
    monkeypatch.setenv(
        "SETTINGS_PATH",
        _write_test_settings(
            tmp_path,
            """
[rebalancing_alert]
recovery_confirm_days = 2
""",
        ),
    )
    dates = _us_weekdays(datetime.date(2025, 5, 5), 2)
    db_session.add(
        RebalancingAlertState(
            id=1,
            active_confirmed_stage=1,
            notified_initial_stage=1,
            notified_confirmed_stage=1,
            last_checked_market_date=dates[0],
        )
    )
    db_session.add_all(
        [
            HistoricalPrice(ticker="^GSPC", price_date=dates[0], close_price=5000.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[0], close_price=15.0),
        ]
    )
    db_session.commit()

    client = TestClient(asgi_app)
    res1 = client.get("/api/market/rebalancing-signal")
    assert res1.status_code == 200
    assert res1.json()["phase"] == "RECOVERY_WATCH"
    assert res1.json()["recovery_consecutive_days"] == 1
    assert res1.json()["target_stock_ratio"] == 80.0

    db_session.add_all(
        [
            HistoricalPrice(ticker="^GSPC", price_date=dates[1], close_price=5010.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[1], close_price=14.0),
        ]
    )
    db_session.commit()

    res2 = client.get("/api/market/rebalancing-signal")
    assert res2.status_code == 200
    assert res2.json()["phase"] == "RECOVERY_READY"
    assert res2.json()["recovery_consecutive_days"] == 2
    assert res2.json()["target_stock_ratio"] == 70.0


def test_api_rebalancing_signal_recovery_watch_uses_unrounded_boundary_and_keeps_confirmed_stage(
    asgi_app,
    db_session,
    monkeypatch,
    tmp_path,
):
    """반올림 경계값(-1.996%/19.996)에서도 RECOVERY_WATCH로 판정되고 상위 확정 단계가 하향 표기되지 않는다."""
    monkeypatch.setenv(
        "SETTINGS_PATH",
        _write_test_settings(
            tmp_path,
            """
[rebalancing_alert]
confirm_days = 3
recovery_mdd_threshold = -2.0
recovery_vix_threshold = 20.0
recovery_confirm_days = 20
""",
        ),
    )
    dates = _us_weekdays(datetime.date(2025, 6, 2), 5)
    # 1) 경계값 검증: MDD=-1.996%(표시 -2.0), VIX=19.996(표시 20.0) -> recovery_consecutive_days=1 -> RECOVERY_WATCH
    db_session.add(
        RebalancingAlertState(
            id=1,
            active_confirmed_stage=2,
            notified_initial_stage=2,
            notified_confirmed_stage=2,
            last_checked_market_date=dates[0],
        )
    )
    db_session.add_all(
        [
            HistoricalPrice(ticker="^GSPC", price_date=dates[0], close_price=1000.0),
            HistoricalPrice(ticker="^GSPC", price_date=dates[1], close_price=980.04),  # MDD = -1.996%
            HistoricalPrice(ticker="^VIX", price_date=dates[0], close_price=25.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[1], close_price=19.996),
        ]
    )
    db_session.commit()

    client = TestClient(asgi_app)
    res_boundary = client.get("/api/market/rebalancing-signal")
    assert res_boundary.status_code == 200
    body_boundary = res_boundary.json()
    assert body_boundary["mdd_pct"] == -2.0
    assert body_boundary["vix"] == 20.0
    assert body_boundary["recovery_consecutive_days"] == 1
    assert body_boundary["phase"] == "RECOVERY_WATCH"
    assert body_boundary["target_stock_ratio"] == 90.0

    # 2) 상위 확정 사이클(2단계, 90%) 중 하위 1단계가 3일 연속이어도 2단계·90% 유지
    db_session.add_all(
        [
            HistoricalPrice(ticker="^GSPC", price_date=dates[2], close_price=900.0),
            HistoricalPrice(ticker="^GSPC", price_date=dates[3], close_price=900.0),
            HistoricalPrice(ticker="^GSPC", price_date=dates[4], close_price=900.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[2], close_price=22.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[3], close_price=22.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[4], close_price=22.0),
        ]
    )
    db_session.commit()

    res_stage = client.get("/api/market/rebalancing-signal")
    assert res_stage.status_code == 200
    body_stage = res_stage.json()
    assert body_stage["raw_stage"] == 1
    assert body_stage["phase"] == "FEAR_CONFIRMED"
    assert body_stage["confirmed_stage"] == 2
    assert body_stage["target_stock_ratio"] == 90.0


def test_api_rebalancing_signal_backfills_earlier_ath_and_surfaces_higher_stage_watch(
    asgi_app,
    db_session,
    fake_market_adapter,
    monkeypatch,
    tmp_path,
):
    """부분 캐시 DB에서 이전 고점을 백필해 ATH를 계산하고, 하위 확정 중 상위 관찰 진입을 FEAR_WATCH로 노출한다."""
    monkeypatch.setenv("SETTINGS_PATH", _write_test_settings(tmp_path))

    earlier_date = datetime.date(2020, 2, 19)
    dates = _us_weekdays(datetime.date(2025, 7, 7), 4)
    # DB에는 최근 구간(2025-07)만 적재되고, 실제 과거 사상 최고가(6000)는 어댑터에만 존재
    fake_market_adapter.set_historical_price("^GSPC", earlier_date, 6000.0)
    db_session.add(
        RebalancingAlertState(
            id=1,
            active_confirmed_stage=1,
            notified_initial_stage=1,
            notified_confirmed_stage=1,
            last_checked_market_date=dates[2],
        )
    )
    db_session.add_all(
        [
            HistoricalPrice(ticker="^GSPC", price_date=dates[0], close_price=5400.0),  # 과거 ATH 6000 대비 -10.0%
            HistoricalPrice(ticker="^GSPC", price_date=dates[1], close_price=5400.0),
            HistoricalPrice(ticker="^GSPC", price_date=dates[2], close_price=5400.0),
            HistoricalPrice(ticker="^GSPC", price_date=dates[3], close_price=4800.0),  # 과거 ATH 6000 대비 -20.0%
            HistoricalPrice(ticker="^VIX", price_date=dates[0], close_price=22.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[1], close_price=22.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[2], close_price=22.0),
            HistoricalPrice(ticker="^VIX", price_date=dates[3], close_price=32.0),
        ]
    )
    db_session.commit()

    client = TestClient(asgi_app)
    res = client.get("/api/market/rebalancing-signal")
    assert res.status_code == 200
    body = res.json()
    assert body["sp500_ath"] == 6000.0
    assert body["mdd_pct"] == -20.0
    assert body["raw_stage"] == 2
    assert body["phase"] == "FEAR_WATCH"
    assert body["confirmed_stage"] == 1
    assert body["target_stock_ratio"] == 90.0
