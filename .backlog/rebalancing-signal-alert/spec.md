# Spec: 동적 리밸런싱 신호 감시 및 텔레그램 알림

## Problem Statement (문제 정의)

정기 자산 감사(`/asset-auditor`)를 월 1회 수준으로 수행하고 있어, S&P 500 고점 대비 낙폭(MDD)과 변동성 지수(VIX) 기준의 공포 1~3단계 주식 비중 확대 타이밍이나 7:3 기본 비율 환원 개시 타이밍을 적시에 포착하지 못하고 놓치는 경우가 발생한다.

## Solution (해결 방안)

AssetManager 서버가 미국장 마감 직후 매일(미국 휴장일 자동 스킵) S&P 500 사상 최고가(ATH) 대비 MDD와 VIX 시계열을 평가하여, 아래 신호를 중복 없이 텔레그램으로 자동 통지한다.

- **공포 1~3단계 확대 신호**: 각 단계 최초 도달(1일차) 시 1회, 연속 3거래일 유지 확정 시 1회만 발송한다. 동일 하락 사이클 내 중복 발송을 방지하고 상위 단계 승격 시에만 새로 통지한다.
- **7:3 환원 개시 트리거**: 공포 단계 확정 이력이 있는 상태에서 전고점 회복(`MDD > -2.0%`) 및 `VIX < 20`이 연속 20거래일 안착했을 때 1회만 발송하고 사이클을 평시로 리셋한다.

추가로 텔레그램 `/signal` 수동 조회 명령어, `settings.toml`(`[rebalancing_alert]`) 및 웹 시스템 설정 페이지의 기준 수치 조회·편집, 웹 시장 분석 페이지의 현재 신호·적용 기준 상태 카드를 함께 제공하여 서버가 어떤 기준으로 동작하고 현재 어떤 국면에 있는지 한눈에 파악할 수 있게 한다.

## User Stories (사용자 스토리)

1. As an 투자자, I want 미국장 마감 직후 서버가 S&P 500 ATH 대비 MDD와 VIX를 자동 검사하여 공포 1~3단계 최초 도달(1일차) 시 1회, 연속 3거래일 유지 확정 시 1회 텔레그램 알림을 받기를, so that 월간 감사를 기다리지 않고 단기 스파이크와 추세 하락을 구분해 대응할 수 있다.
2. As an 투자자, I want 동일 하락 사이클 내에서 이미 통지된 단계의 알림이 반복 발송되지 않고 상위 단계 승격 시에만 새로 통지되기를, so that 하락장이 길어져도 알림 피로도 없이 핵심 전환 시점만 정확히 포착할 수 있다.
3. As an 투자자, I want 공포 단계 확정 이후 S&P 500이 전고점 부근(`MDD > -2%`)을 회복하고 `VIX < 20`이 연속 20거래일 안착했을 때 7:3 환원 개시 알림을 1회 받기를, so that 랠리 이후 안전자산 재비축 시작 시점을 놓치지 않을 수 있다.
4. As an 투자자, I want 텔레그램 알림 메시지에 주관적 가이드 문구 없이 기준일, S&P 500·ATH·MDD, VIX·최근 20거래일 최고 VIX, 연속 유지/안착 일수, 목표 주식 비중 및 현재 내 포트폴리오 참고 주식 비중만 깔끔하게 표시되기를, so that 팩트 수치만으로 혼선 없이 판단할 수 있다.
5. As an 투자자, I want 텔레그램 `/signal` 명령어로 언제든 현재 시장 지표, 판정 국면, 연속 충족/안착 일수, 적용 중인 기준 요약을 즉시 조회하기를, so that 필요할 때 모바일에서 바로 현황을 점검할 수 있다.
6. As an 관리자/투자자, I want 공포 1~3단계 및 환원 기준 수치와 검사 시각·활성화 여부를 `settings.toml`과 웹 시스템 설정 페이지에서 확인하고 수정할 수 있기를, so that 투자 원칙이 바뀌거나 스케줄을 조정할 때 코드 수정 없이 반영할 수 있다.
7. As an 웹 대시보드 사용자, I want 시장 분석 페이지에서 현재 동적 리밸런싱 신호 상태(MDD, VIX, 20거래일 최고 VIX, 판정 국면, 연속 일수)와 현재 적용 중인 1~3단계·환원 기준표를 한눈에 확인하기를, so that 서버 알림이 어떤 기준으로 동작하는지 직관적으로 파악할 수 있다.

## Implementation Decisions (구현 결정사항)

### 1. 설정 스키마 (`[rebalancing_alert]` in `settings.toml`)
- `settings.toml`에 `[rebalancing_alert]` 섹션이 없으면 투자 원칙 정본 기본값으로 폴백하여 기존 설정 파일과 완벽히 하위 호환된다.
- 확정된 설정 스키마 형태(사용자 합의 기반):

```toml
[rebalancing_alert]
enabled = true
check_time = "07:30"            # KST (화~토, 미국장 마감 다음날 아침)
vix_lookback_days = 20          # 최근 N거래일 내 VIX 터치 판정 기간
confirm_days = 3                # 공포 단계 확정 연속 거래일수
initial_alert_cooldown_days = 5 # 미확정 1차 알림 재발송 쿨다운 (거래일)
recovery_mdd_threshold = -2.0   # 환원 개시 MDD 기준 (초과, >)
recovery_vix_threshold = 20.0   # 환원 개시 VIX 기준 (미만, <)
recovery_confirm_days = 20      # 환원 안착 연속 거래일수

[[rebalancing_alert.stages]]
stage = 1
name = "조정장"
mdd_threshold = -9.5            # 이하 (<=)
vix_threshold = 20.0            # 이상 (>=)
target_stock_ratio = 80.0

[[rebalancing_alert.stages]]
stage = 2
name = "약세장"
mdd_threshold = -19.0
vix_threshold = 30.0
target_stock_ratio = 90.0

[[rebalancing_alert.stages]]
stage = 3
name = "패닉/위기"
mdd_threshold = -29.0
vix_threshold = 40.0
target_stock_ratio = 95.0
```

- 검증 규칙:
  - `check_time`은 `HH:MM`(00:00~23:59) 형식이어야 한다.
  - `vix_lookback_days`, `confirm_days`, `initial_alert_cooldown_days`, `recovery_confirm_days`는 1 이상의 정수여야 한다.
  - `stages`는 1~3단계가 오름차순 `stage`, 내림차순 `mdd_threshold`(더 깊은 하락), 오름차순 `vix_threshold`, 오름차순 `target_stock_ratio`(0~100)를 만족해야 한다.

### 2. 결정적 시계열 지표 계산 (Stateless Evaluator)
- `^GSPC` 가용 전체 역사적 종가 시계열에서 누적 사상 최고가(ATH) 대비 일별 MDD `((close - running_ath) / running_ath) * 100`을 산출한다.
- `^VIX` 일봉은 미국 거래일 기준으로 정렬(결측 시 직전 유효값 Forward-fill)하고, 각 거래일 `t`에 대해 당일 포함 직전 `vix_lookback_days` 거래일 최고 VIX를 산출한다.
- 각 거래일 `t`의 원시 공포 단계 `raw_stage(t)`: 상위 단계(3→2→1)부터 `mdd(t) <= mdd_threshold` AND `(vix(t) >= vix_threshold OR recent_max_vix(t) >= vix_threshold)` 최초 일치 단계(미충족 시 `0`).
- 각 단계 `k`의 연속 유지 거래일수 `consecutive_days[k]`: 최신 거래일부터 역순으로 `raw_stage(t) >= k`가 연속되는 길이.
- 환원 안착 연속 거래일수 `recovery_consecutive_days`: 최신 거래일부터 역순으로 `mdd(t) > recovery_mdd_threshold` AND `vix(t) < recovery_vix_threshold`가 연속되는 길이.
- 서버 일시 중단·재시작 시에도 시계열에서 직접 계산하므로 연속 일수가 유실되지 않는다.

### 3. 상태 머신 및 DB 영속화 (중복 알림 방지, Alembic 마이그레이션)
- 전용 SQLite 상태 테이블(Alembic 마이그레이션 관리, SQLite 배치 모드 준수)에 현재 사이클 상태를 영속화한다:
  - `active_confirmed_stage` (0~3)
  - `notified_initial_stage` (0~3)
  - `notified_confirmed_stage` (0~3)
  - `last_initial_alert_date`
  - `last_checked_market_date`
  - `last_event_type`
  - `last_event_at`
- 상태 전이 규칙(확정된 불변식):
  1. `latest_market_date <= last_checked_market_date`이면 중복 평가 생략(이벤트 없음).
  2. **환원 트리거(최우선)**: `active_confirmed_stage >= 1` AND `recovery_consecutive_days >= recovery_confirm_days`이면 `RECOVERY_TRIGGERED` 이벤트 1건을 생성하고 `active_confirmed_stage = 0`, `notified_initial_stage = 0`, `notified_confirmed_stage = 0`, `last_initial_alert_date = None`으로 사이클을 리셋한다.
  3. **공포 확정 전이**: `consecutive_days[k] >= confirm_days`를 만족하는 최고 단계 `k_conf`가 `k_conf > notified_confirmed_stage`이면 `FEAR_CONFIRMED(stage=k_conf)` 이벤트를 생성하고 `active_confirmed_stage = max(active_confirmed_stage, k_conf)`, `notified_confirmed_stage = k_conf`, `notified_initial_stage = max(notified_initial_stage, k_conf)`로 갱신한다.
  4. **공포 최초 도달 전이**: `raw_stage > notified_initial_stage` AND `raw_stage > notified_confirmed_stage`인 경우:
     - 평시 미확정 사이클(`active_confirmed_stage == 0`)에서 직전 `last_initial_alert_date` 이후 경과 미국 거래일수가 `initial_alert_cooldown_days` 미만이고 `raw_stage == 1`이면 경계선 떨림 방지를 위해 스킵한다(상위 단계 진입은 쿨다운 무시).
     - 통과 시 `FEAR_INITIAL(stage=raw_stage)` 이벤트를 생성하고 `notified_initial_stage = raw_stage`, `last_initial_alert_date = latest_market_date`로 갱신한다.
     - 동일 거래일에 하위 단계 확정과 상위 단계 최초 도달이 겹치면 `[FEAR_CONFIRMED(k_conf), FEAR_INITIAL(raw_stage)]` 순서로 두 이벤트를 모두 반환한다.
  5. **미확정 스파이크 해제**: `active_confirmed_stage == 0`이고 `raw_stage == 0`이면 `notified_initial_stage = 0`으로 리셋한다(`last_initial_alert_date`는 쿨다운 판정을 위해 유지).
- **포트폴리오 참고 주식 비중**: 현재 자산 배분 계산 서비스를 통해 실제 주식 비중(%)을 조회해 API 응답 및 알림 메시지에 참고용으로만 포함한다. 알림 발송 조건에는 반영하지 않으며, 조회 실패 시 `null`로 폴백해 신호 판정·알림을 차단하지 않는다.

### 4. 스케줄러 및 텔레그램 인터페이스
- 기존 텔레그램 환경 격리 가드(테스트/개발/E2E 환경에서 미기동)를 동일하게 적용해 FastAPI lifespan에 일일 리밸런싱 알림 스케줄러를 등록하고 종료 시 안전하게 정리한다.
- 화~토 설정 시각(`check_time`, KST)에 직전 미국 날짜가 미국 휴장일(주말·NYSE 공휴일)이면 스킵하고, 영업일이면 `^GSPC`·`^VIX` 최신 종가를 동기화한 뒤 상태 머신을 1회 실행한다.
- 알림 메시지는 **주관적 가이드 문구를 일절 포함하지 않고**, 신호 제목·기준 미국 거래일·S&P 500(종가/ATH/MDD)·VIX(현재/최근 N거래일 최고)·연속 유지/안착 일수·목표 주식 비중 vs 현재 참고 주식 비중(조회 가능 시)만 객관적으로 표기한다.
  - 제외 문구 예: `가이드: 스파이크 아님 확인 — 코어:알파 비율 유지 분할 확대 검토`
- `/signal` 명령어를 텔레그램 봇 커맨드 핸들러, 공식 명령어 등록 목록 및 `/help` 안내에 추가한다.

### 5. REST API 및 웹 UI
- `GET /api/system/settings`, `PUT /api/system/settings`에 `rebalancing_alert` 섹션을 추가하고, 웹 시스템 설정 페이지의 폼/Raw TOML 모드와 연동한다.
- `GET /api/market/rebalancing-signal` 엔드포인트를 신설하여 현재 지표, 단계별 연속일수, 환원 안착일수, 영속 사이클 상태, 현재 참고 주식 비중, 적용 중인 설정 기준표를 반환한다.
- 웹 시장 분석 페이지에 동적 리밸런싱 신호 상태 카드를 추가하여 현재 국면·핵심 지표·적용 기준표를 한눈에 확인할 수 있게 한다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 내부 구현 세부사항 대신 설정 API, 신호 평가·상태 전이 + REST API, 텔레그램 스케줄러·`/signal` 커맨드, 웹 UI 컴포넌트의 외부 관찰 동작을 검증한다.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  - **시스템 설정 API 심 (`GET/PUT /api/system/settings` + 격리된 임시 `settings.toml`)**: Catches `[rebalancing_alert]` 스키마 검증, 미설정 시 정본 기본값 폴백, TOML 주석 보존 저장·복원 및 기존 설정 섹션 회귀 / Misses 프론트엔드 폼 입력 바인딩 및 UI 표시 오류
  - **신호 평가·상태 머신 + 시장 신호 REST API 심 (`GET /api/market/rebalancing-signal` + 인메모리 SQLite + `FakeMarketAdapter`)**: Catches ATH 대비 MDD 계산, 20거래일 VIX 터치·연속 3거래일 확정·환원 20거래일 안착 판정, 동일 사이클 중복 방지·미확정 쿨다운·DB 상태 영속화, 포트폴리오 비중 조회 실패 폴백 회귀 / Misses 실제 Yahoo Finance 응답 지연 및 텔레그램 HTTP API 전송 오류
  - **텔레그램 일일 알림 스케줄러 & `/signal` 커맨드 심 (Mock `TelegramClient` + 인메모리 SQLite + `FakeMarketAdapter`)**: Catches 화~토 설정 시각 트리거, 미국 휴장일 스킵, 알림 메시지 객관적 수치 렌더링(주관적 가이드 문구 미포함), `/signal`·`/help` 디스패치 및 lifespan 환경 격리 가드 회귀 / Misses 실제 Telegram Bot API 네트워크 오류 및 장시간 실시간 타이머 드리프트
  - **프론트엔드 UI 컴포넌트 심 (시스템 설정 페이지 & 시장 분석 페이지 Vitest + React Testing Library)**: Catches `[rebalancing_alert]` 설정 폼 조회·수정·검증 제출 및 시장 분석 페이지 신호 상태 카드·적용 기준표·로딩/에러 상태 렌더링 회귀 / Misses 실제 브라우저 레이아웃·반응형 깨짐(구현 완료 후 E2E 브라우저 검증으로 보완)
- **참고할 기존 테스트 패턴(Prior art)**: 임시 `settings.toml` 격리 설정 API 테스트, `FakeMarketAdapter` + 인메모리 SQLite 시장/벤치마크 통합 테스트, Mock `TelegramClient` 기반 장 마감 스케줄러 및 CLI 커맨드 테스트, Vitest + React Testing Library 기반 시스템 설정·시장 분석 페이지 테스트.

## Out of Scope (범위 제외 사항)

- 실제 주식 자동 매매(주문 실행) 또는 비중 리밸런싱 자동 실행.
- 내 실제 포트폴리오 주식 비중을 알림 발송 조건(게이트)에 연동하는 기능(참고 수치 표시만 포함).
- 1단계 미달 근접 예비 경보(예: MDD -7%대 알림).
- 모바일 전용 페이지 신규 신설(이번 범위는 데스크톱 웹 시스템 설정·시장 분석 페이지 및 텔레그램).
- `SimulationPreset` DB와의 양방향 동기화.

## Further Notes (기타 참고사항)

- `investment-principles` Google Doc의 스파이크 확정 기준도 `3거래일 유지 확인`으로 정합화한다.
- DB 스키마 변경은 반드시 Alembic 마이그레이션(SQLite 배치 모드 적용 검토)으로 관리하며, 백엔드 테스트는 순차 실행(`uv run pytest`)을 준수한다.
