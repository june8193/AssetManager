# Spec: 클라이언트(PC·모바일 PWA) 프론트엔드 로그 수집

## Problem Statement (문제 정의)

현재 AssetManager는 서버 측 PM2 출력/에러 로그(`pm2-out.log`, `pm2-err.log`)만 수집하고 있어, PC 브라우저 및 모바일 PWA 환경(가족용 `viewer` 기기 포함)에서 발생하는 JavaScript 런타임 오류, React 렌더링 크래시, API 요청 실패, 오프라인·Service Worker 수명주기 문제를 서버에서 파악할 수 없다. 사용자가 직접 개발자 도구를 열기 어려운 모바일 PWA 환경에서는 장애 재현과 원인 추적이 특히 어렵다.

## Solution (해결 방안)

로그인된 클라이언트(PC·모바일 PWA)에서 발생하는 에러와 핵심 진단 로그를 메모리 우선 배치 버퍼 및 `localStorage` 오프라인 큐를 통해 서버로 안전하게 전송하고, 서버는 이를 기존 PM2 로그와 동일한 `backups/logs/` 디렉터리에 로테이션 텍스트 파일(`client-pwa.log`)로 저장한다. 이를 통해 별도 DB 테이블이나 전용 대시보드 없이 기존 시스템 로그 뷰어에서 서버 로그와 클라이언트 로그를 한곳에서 실시간 조회·필터링할 수 있도록 한다.

## User Stories (사용자 스토리)

1. As an `admin` 사용자, I want 본인 PC 및 모바일 PWA에서 발생한 JS 런타임 오류, API 실패, PWA/오프라인 진단 이벤트를 서버의 시스템 로그 뷰어에서 확인하고 싶다, so that 원격 기기나 모바일에서 발생한 장애 원인을 즉시 파악할 수 있다.
2. As an `admin` 사용자, I want 가족(`viewer`) 계정으로 로그인한 기기의 PWA 오류도 계정 이메일 및 기기 태그와 함께 서버에 수집되길 원한다, so that 가족 기기에서 발생한 화면 오류를 직접 기기를 보지 않고도 진단할 수 있다.
3. As a 모바일 PWA 사용자, I want 지하철 등 일시적 오프라인 구간이나 앱 전환·종료 직전에 발생한 오류가 유실되지 않고 네트워크 복구 시 서버로 전송되길 원한다, so that 간헐적 연결 끊김 상황의 오류도 누락 없이 추적할 수 있다.
4. As an `admin` 사용자, I want 클라이언트 로그 수집 기능이 운영 자산 DB(`assets.db`)의 락 경합·백업 크기, 서버 디스크 용량, 그리고 모바일 UI 반응성을 저하시키지 않기를 원한다, so that 평상시 서비스 성능과 안정성에 악영향 없이 진단 기능을 운영할 수 있다.
5. As an `admin` 사용자, I want 외부 미인증 요청에 의한 로그 폭탄(DoS)이나 개행 문자를 이용한 로그 인젝션으로부터 로그 수집 엔드포인트가 보호되길 원한다, so that Tailscale Funnel로 노출된 환경에서도 안전하게 클라이언트 로그를 받을 수 있다.

## Implementation Decisions (구현 결정사항)

### 1. 수집 범위 및 컨텍스트 메타데이터
- **에러 이벤트**:
  - `window.onerror` 전역 JavaScript 런타임 예외
  - `unhandledrejection` 미처리 Promise 거부 예외
  - React 전역 `ErrorBoundary` 포착 렌더링 예외 (사용자 복구용 폴백 UI 포함)
  - API 클라이언트 요청 실패 (5xx 서버 오류, 네트워크·타임아웃 오류, 예외 4xx — 단, 무한 루프 및 인증 노이즈 방지를 위해 `/api/client-logs` 자체 실패와 `401 Unauthorized` 응답은 제외)
- **핵심 진단 이벤트**:
  - 앱 초기 구동 시 PWA 실행 모드(`pwa` standalone vs `browser`)
  - Service Worker 등록·업데이트 감지·오류 이벤트
  - 브라우저 `online` / `offline` 네트워크 상태 전환 이벤트
- **자동 부착 컨텍스트**:
  - 클라이언트 제공: `device_type`(`pc` / `mobile` / `tablet`), `display_mode`(`pwa` / `browser`), OS/브라우저 요약, 앱 버전, 현재 URL 경로(쿼리·해시 민감 파라미터 제외), 브라우저 세션/기기 식별용 익명 ID
  - 서버 부여: 인증 컨텍스트 기준 사용자 `email` 및 `role` (클라이언트가 임의로 위변조하지 못하도록 서버 세션에서 추출)

### 2. 수집 API 및 인증/RBAC 계약
- **엔드포인트**: `POST /api/client-logs` (단일 또는 다건 배치 배열 수신)
- **인증 및 권한**:
  - Fail-Closed 글로벌 인증 가드를 통과한 로그인 사용자(`admin` 및 `viewer`) 모두 전송 허용 (`viewer` 허용 POST 경로 목록에 등록)
  - 미인증 요청은 `401 Unauthorized`로 즉시 차단하여 외부 스팸·DoS 방지
  - 로그 파일 목록/내용 조회(`/api/v1/system/logs/*`)는 기존과 동일하게 `admin` 및 MCP 전용으로 유지 (`viewer`는 `403 Forbidden`)
- **검증 및 스키마 제약**:
  - 허용 로그 레벨: `INFO`, `WARN`, `ERROR` (대소문자 정규화)
  - 배치당 최대 건수: 50건 제한, 페이로드 전체 크기 및 개별 필드 길이 제한(서버 측 상한 재검증)
  - 로그 인젝션 방지: 모든 문자열 필드에서 개행(`\r`, `\n`) 및 제어문자를 공백 등으로 정규화하여 1건 = 1라인 불변식 유지

### 3. 서버 저장 및 로테이션 규격
- **저장 위치**: 기존 PM2 로그와 동일한 `backups/logs/` 디렉터리 내 `client-pwa.log`
- **로테이션 정책**: 크기 기반 로테이션 (예: 파일당 5MB, 백업 최대 5개 보관, UTF-8 인코딩 — 총 디스크 상한 약 30MB 이내)
- **시스템 로그 조회 통합**: 시스템 로그 조회 API의 `log_type` 매핑에 `"client": "client-pwa.log"`를 추가하여 파일명 직접 지정뿐 아니라 `log_type=client`로도 조회 가능하게 함
- **구조화 1줄 포맷** (기존 시스템 로그 뷰어의 `INFO`/`WARN`/`ERROR` 레벨 필터 및 키워드 검색과 100% 호환):
  `YYYY-MM-DD HH:MM:SS | LEVEL | [device_type/display_mode] [email] [app_version] [category] path | message | detail`

### 4. 성능 및 안정성 불변식 (Invariants)
- **DB 격리**: 클라이언트 로그는 SQLite(`assets.db`)에 기록하지 않으며, DB 세션을 점유하거나 백업 크기를 키우지 않음
- **서버 비블로킹 및 Windows 안전성**: 동기 FastAPI 엔드포인트(스레드풀 실행)에서 배치 단위 1회 파일 쓰기를 수행하고, 스레드 락 및 로테이션 시 Windows `PermissionError` 안전 폴백으로 조회와 쓰기 경합 시에도 서버/API 크래시를 방지
- **서버 Rate Limiting**: 사용자(또는 IP) 기준 인메모리 슬라이딩 윈도우 Rate Limit(예: 분당 30회 요청)을 적용해 초과 시 `429 Too Many Requests` 반환
- **클라이언트 경량 버퍼링**:
  - 평상시 메모리 버퍼만 사용하고 `localStorage` 동기 I/O를 회피
  - 버퍼에 대기 중인 로그가 있을 때만 플러시 타이머를 가동 (idle 상태 타이머 0개)
  - 동일 에러(카테고리+메시지 시그니처) 10초 윈도우 내 중복 억제(건수 합산)
  - 전송 전 클라이언트 측 문자열 길이 절단(메시지 500자, 스택/상세 2,000자), 쿠키·Authorization 헤더 등 민감정보 미포함
  - `ERROR` 레벨 발생 시 짧은 지연 후 빠른 플러시, `visibilitychange(hidden)`·`pagehide` 시 `keepalive: true` 기반 즉시 플러시
  - 오프라인 상태이거나 전송 실패(네트워크 오류·5xx·429) 시에만 `localStorage` 오프라인 큐(최대 100건, 오래된 순 drop, 24시간 만료)에 저장하고 `online` 이벤트 또는 다음 정상 전송 시 자동 재전송
  - `401` 수신 시에는 재로그인 필요 상태이므로 오프라인 큐에 적재하지 않고 폐기하며, 로그 전송 자체의 오류는 절대 재로깅하지 않음

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 내부 구현 세부가 아니라 HTTP 요청/응답, 인증·RBAC 경계, 생성되는 로그 파일 내용, 그리고 브라우저 이벤트·UI 동작 등 외부에서 관찰 가능한 계약을 검증한다.
- **핵심 테스트 심 (Pre-agreed Seams)**:
  - **백엔드 HTTP API 심 (`FastAPI TestClient` + 임시 로그 디렉터리 격리)**:
    Catches `admin`/`viewer` 전송 허용·미인증 `401`·`viewer` 조회 `403` RBAC 회귀, 배치 50건/필드 길이/로그 인젝션 정규화/Rate Limit(`429`) 검증 실패, `client-pwa.log` 포맷·로테이션 및 시스템 로그 조회(`log_type=client` 포함) 회귀 / Misses 실제 운영 Windows 멀티프로세스 파일 잠금 타이밍과 실제 Tailscale Funnel 프록시 헤더 동작.
  - **프론트엔드 HTTP 경계 및 브라우저 이벤트 심 (`Vitest` + `installFakeFetch` + `React Testing Library`)**:
    Catches 배치 버퍼링·중복 억제·`keepalive` 이탈 플러시·`localStorage` 오프라인 큐(100건 상한, 24시간 만료, `online` 복구 재전송)·`401`/자체 오류 무한 루프 차단 회귀, 전역 에러/API 실패/PWA 진단 훅 연동 및 시스템 로그 뷰어 렌더링·필터링 회귀 / Misses 실제 모바일 Safari/Chrome PWA의 OS 레벨 백그라운드 프로세스 종료 타이밍과 실제 Service Worker 캐시 수명주기.
- **참고할 기존 테스트 패턴 (Prior Art)**:
  - 백엔드: 임시 디렉터리 몽키패치를 통한 시스템 로그 조회 테스트 패턴, 인증 RBAC(`viewer`/`admin`/`mcp`) 통합 테스트 패턴
  - 프론트엔드: `fakeHttp`를 이용한 페이지/서비스 HTTP 경계 테스트 패턴, API 클라이언트 단위 테스트 패턴

## Out of Scope (범위 제외 사항)

- 텔레그램 봇 실시간 에러 알림 연동 (노이즈 및 409/스팸 방지)
- 사용자 행동 분석(클릭 스트림, 페이지뷰, 체류 시간 등 웹 애널리틱스)
- `console.log` / `console.warn` 전역 가로채기
- 미인증 상태(Google OAuth 로그인 화면)의 오류 수집
- SQLite DB 기반 클라이언트 로그 테이블 신설 및 전용 클라이언트 로그 대시보드 페이지 구현
- 프로덕션 번들 소스맵(Source Map) 업로드 및 서버 측 스택 트레이스 자동 역변환

## Further Notes (기타 참고사항)

- **성능 안전장치 요약**: 클라이언트(에러/진단 저빈도 이벤트 한정, 10초 중복 억제, idle 타이머 미가동, 메모리 우선 버퍼)와 서버(SQLite 무접근, 스레드풀 배치 쓰기, 5MB×5 로테이션 상한, 분당 Rate Limit) 양측에 방어 장치를 두어 평상시 및 에러 폭주 시 모두 부하를 통제한다.
- 추후 필요해지면 `SystemLogPage`에 기기/PWA 전용 드롭다운 필터를 추가하거나, `ErrorBoundary` 치명 오류에 한해 쿨다운 기반 텔레그램 알림을 별도 스펙으로 확장할 수 있다.
