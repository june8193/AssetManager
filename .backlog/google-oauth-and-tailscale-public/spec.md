# Spec: Google OAuth 로그인 연동 및 Tailscale Funnel 퍼블릭 전환

## Problem Statement (문제 정의)

현재 AssetManager는 Tailscale 내부망(`tailnet only`, 443 포트)으로만 접근할 수 있으며, 백엔드 API에 사용자 인증 및 권한 제어 계층이 존재하지 않습니다. 이로 인해 다음과 같은 문제가 발생합니다.

1. **외부 접근 제약**: 모바일 PWA나 가족 구성원의 기기에서 매번 Tailscale VPN 클라이언트를 켜지 않고도 퍼블릭 URL로 안전하게 접속할 수 있어야 합니다.
2. **`family-time`과의 공존 충돌 위험**: 동일 호스트(`seongeuns-macbook-air.tail9df66b.ts.net`)에서 이미 퍼블릭 운영 중인 `family-time`(Tailscale Funnel `:8443` ↔ 로컬 `8100`, 쿠키 `familytime_session`)과 포트, 세션 쿠키, OAuth 클라이언트가 충돌하지 않도록 철저히 격리해야 합니다.
3. **퍼블릭 환경에서의 MCP 호출 보안**: Tailscale Funnel은 외부 인터넷 트래픽을 로컬 루프백(`127.0.0.1`)에서 프록시해 전달하므로 로컬호스트 IP 기반 인증 우회는 치명적인 보안 구멍이 됩니다. 따라서 퍼블릭 전환 이후에도 로컬 및 원격 PC의 MCP 서버가 백엔드 API를 안전하게 호출할 수 있는 별도 인증 수단과 최소 권한 제어가 필요합니다.
4. **가족 공유 시 데이터 보호**: 가족 구성원에게 포트폴리오와 지출 현황을 공유하더라도, 실수나 비인가 작업으로 자산·거래·시스템 설정이 수정되거나 민감한 DB·로그가 노출되어서는 안 됩니다.

## Solution (해결 방안)

1. **Google OAuth 2.0 로그인 및 DB 영속 세션**: Authorization Code + PKCE 흐름과 서명된 `state` 검증으로 Google 계정 인증을 수행하고, SQLite DB 세션 테이블(`auth_sessions`)에 세션을 저장하며 `family-time`과 분리된 전용 HttpOnly 쿠키(`assetmanager_session`, 기본 180일 유지)를 발급합니다.
2. **설정 기반 화이트리스트 RBAC (`admin` / `viewer`)**: `settings.toml`의 `[auth]` 섹션(`admin_emails`, `viewer_emails`)과 환경변수 오버라이드를 통해 허용된 이메일만 로그인할 수 있게 제한합니다. Admin은 전체 권한을, Viewer는 조회(`GET`) 및 비파괴 시뮬레이션 계산만 허용받으며, 데스크탑 시스템 설정 UI에서 화이트리스트를 확인·편집할 수 있습니다.
3. **MCP 전용 최소 권한 `X-API-Key` 인증**: `127.0.0.1` 우회 없이 `X-API-Key` 헤더 상수 시간 비교로 MCP 클라이언트를 인증합니다. MCP 키에는 조회 `GET`, 시세 갱신, Read-Only DB 쿼리 및 시스템 로그 조회만 허용하고 설정·수정·삭제·서버 재시작은 차단합니다. 데스크탑 시스템 설정 UI에서 원클릭 발급/재발급을 지원합니다.
4. **단일 포트 운영 서빙 및 Tailscale Funnel `:443` 안전 전환**: 운영 환경에서 FastAPI 단일 포트(`8000`)가 빌드된 프론트엔드 정적 자산과 SPA fallback을 직접 서빙하도록 전환하고, PWA 서비스워커의 `/api/` 런타임 캐시 제거 및 보안 응답 헤더를 추가한 뒤 `family-time`(:8443)과 분리된 Tailscale Funnel `:443`으로 공개합니다.

## User Stories (사용자 스토리)

1. As an Admin, I want to log in with my whitelisted Google account over a public HTTPS URL without turning on a Tailscale VPN client, so that I can manage my assets securely from any network.
2. As a Viewer (family member), I want to log in with my whitelisted Google account and view dashboards, holdings, expenses, and run simulations without seeing edit controls or system settings, so that I can check family finances safely without accidental modifications.
3. As an AssetManager Owner, I want any unauthenticated request or non-whitelisted Google account to be strictly rejected in production, so that private financial data is never exposed to the public internet.
4. As an Admin, I want to view and update `admin_emails` and `viewer_emails` from the desktop system settings UI with protection against removing my own admin email, so that I can manage family access without locking myself out.
5. As an Admin, I want logging out or removing an email from the whitelist to immediately invalidate that user's active sessions, so that access revocation takes effect without waiting for cookie expiration.
6. As an Admin / AI Agent (MCP), I want local and remote MCP clients to authenticate via `ASSET_MANAGER_API_KEY` (`X-API-Key` header) with read/refresh/diagnostic scope only, so that AI workflows keep working after public exposure without risking destructive mutations.
7. As an Admin, I want to view a masked MCP API Key and issue or rotate it with one click in the desktop system settings UI, so that I can easily configure MCP clients and immediately invalidate a leaked key.
8. As an Owner running `family-time` on the same host, I want AssetManager to use separate local/Funnel ports (`8000`/`:443`), a distinct session cookie (`assetmanager_session`), and its own Google OAuth client, so that both apps work simultaneously without cookie or port collisions.
9. As a Developer / QA Agent, I want development and E2E environments (`APP_ENV=development|e2e`) to support auth bypass and one-click Admin/Viewer role switching while production stays strictly fail-closed, so that local development and automated testing remain fast and reliable.
10. As a Mobile PWA User, I want `/api/` responses not to be cached by the PWA service worker, so that logging out or losing access never leaves stale financial data on the device.

## Implementation Decisions (구현 결정사항)

### 1. 인증 설정 계약 (`[auth]` 섹션 및 환경변수 오버라이드)
- `settings.toml`에 `[auth]` 섹션을 추가하고 다음 설정 키와 환경변수 오버라이드를 지원한다:
  - `google_client_id` / `GOOGLE_CLIENT_ID`
  - `google_client_secret` / `GOOGLE_CLIENT_SECRET`
  - `google_redirect_uri` / `GOOGLE_REDIRECT_URI`
  - `session_cookie_name` (기본값 `assetmanager_session`) / `SESSION_COOKIE_NAME`
  - `session_ttl_days` (기본값 `180`) / `SESSION_TTL_DAYS`
  - `session_cookie_secure` (기본값 `true`) / `SESSION_COOKIE_SECURE`
  - `oauth_state_secret` / `OAUTH_STATE_SECRET`
  - `admin_emails` (문자열 리스트) / `ADMIN_EMAILS` (쉼표 구분)
  - `viewer_emails` (문자열 리스트) / `VIEWER_EMAILS` (쉼표 구분)
  - `mcp_api_key` / `MCP_API_KEY`
  - `dev_auth_bypass` (기본값 `false`, 개발/E2E 전용) / `DEV_AUTH_BYPASS`
- 이메일 비교는 대소문자 무시 및 앞뒤 공백 정규화(lowercase + strip)를 적용한다. 동일 이메일이 `admin_emails`와 `viewer_emails`에 모두 존재하면 `admin` 역할을 우선한다.

### 2. 세션 데이터 모델 및 생명주기 (Alembic 마이그레이션)
- `auth_sessions` 테이블을 Alembic 마이그레이션으로 추가한다:
  - 주요 컬럼: `id`, `token_hash`(고유 인덱스, 원문 토큰의 SHA-256 해시 저장), `email`, `name`, `picture`, `created_at`, `expires_at`, `revoked_at`(nullable).
- 쿠키에는 암호학적 난수 원문 토큰을 저장하고, DB에는 해시만 저장하여 DB 백업/조회 시 세션 탈취 위험을 낮춘다.
- 매 요청 인증 시 DB 세션의 존재·만료(`expires_at > now`)·미폐기(`revoked_at IS NULL`) 여부를 검증한 뒤, 현재 설정의 `admin_emails`/`viewer_emails`에서 역할을 동적으로 판정한다. 화이트리스트에서 제거된 이메일이면 즉시 세션을 무효화하고 `401`을 반환한다.

### 3. Google OAuth 2.0 (Authorization Code + PKCE) 흐름
- `GET /api/auth/google/login`: PKCE `code_verifier` 및 `code_challenge`(S256), CSRF 방지용 `state`를 생성하여 `oauth_state_secret`으로 서명한 단기 HttpOnly 쿠키에 저장한 뒤 Google 인가 URL로 리다이렉트한다.
- `GET /api/auth/google/callback`: `state` 서명 및 만료 검증, PKCE `code_verifier` 검증 후 주입 가능한 Google OAuth 클라이언트 어댑터를 통해 토큰 교환 및 사용자 정보(`email`, `email_verified`, `name`, `picture`)를 조회한다.
  - `email_verified`가 참이 아니거나 화이트리스트(`admin_emails ∪ viewer_emails`)에 없는 이메일이면 `403`으로 차단한다.
  - 검증 통과 시 `auth_sessions` 레코드를 생성하고 `session_cookie_name`(`assetmanager_session`, `HttpOnly`, `SameSite=Lax`, `Secure=session_cookie_secure`) 쿠키를 설정한 뒤 루트(`/`)로 리다이렉트한다.
- `/api/auth/*` 엔드포인트에 IP 기반 슬라이딩 윈도우 Rate Limiting을 적용한다.

### 4. Fail-Closed 인증 가드 및 공개 엔드포인트 정책
- **운영 환경 (`APP_ENV=production`) 불변식**:
  - `dev_auth_bypass` 설정과 무관하게 인증 우회를 절대 허용하지 않는다.
  - `127.0.0.1` 또는 사설 IP 요청에 대한 인증 우회를 절대 허용하지 않는다.
  - OAuth 필수 설정 또는 화이트리스트가 비어 있으면 Fail-Closed로 동작하여 모든 보호 API 요청을 거부(`401` 또는 `503`)한다.
- **개발/E2E/테스트 환경 (`APP_ENV=development|e2e` 또는 `pytest`)**:
  - 명시적 우회 조건을 충족할 때만 개발용 기본 컨텍스트(`admin` 또는 개발용 역할 전환 헤더/쿠키에 따른 `viewer`)를 허용한다.
  - 테스트에서 운영 인증 동작을 검증할 수 있도록 환경 모드/설정 주입이 가능해야 한다.
- **공개 엔드포인트 예외**:
  - `GET /api/auth/google/login`, `GET /api/auth/google/callback`, `POST /api/auth/logout`, `GET /api/auth/me`(미인증 시 콘솔 401 노이즈를 피하기 위해 `200`과 `{authenticated: false, ...}` 상태 반환), 비민감 헬스체크, 정적 프론트엔드 자산.

### 5. 역할별 접근 제어 (RBAC) 및 MCP 최소 권한 스코프
- **`admin`**: 모든 `/api/*` 엔드포인트 허용.
- **`viewer`**:
  - `GET` 요청 허용 (단, `/api/system/*` 경로 전체 `403` 차단).
  - 비파괴 시뮬레이션 계산 `POST /api/simulation/run`, `POST /api/simulation/run-recurring`, `POST /api/simulation/run-dynamic`만 허용.
  - 그 외 모든 `POST`/`PUT`/`PATCH`/`DELETE` 요청(자산·거래·스냅샷·지출·관심종목·시뮬레이션 프리셋·키움 동기화 등)은 `403` 차단.
- **`mcp_api_key` (`X-API-Key` 헤더, `hmac.compare_digest` 상수 시간 검증)**:
  - 허용 범위: 모든 `GET` 요청(단, `/api/system/settings*` 시크릿 노출 엔드포인트 제외 — `/api/system/db/tables`, `/api/system/db/schema/*`, `/api/system/logs`는 허용), `POST /api/dashboard/refresh`, `POST /api/system/db/query`.
  - 차단 범위: `/api/system/settings*`, `/api/system/restart`, 및 그 외 모든 쓰기·수정·삭제 엔드포인트 `403` 차단.
- **원격 HTTP 어댑터 연동**: `HttpAssetQueryAdapter`는 `ASSET_MANAGER_API_KEY` 환경변수가 설정된 경우 모든 요청 헤더에 `X-API-Key`를 자동 포함한다.

### 6. 프론트엔드 인증 게이트, Viewer UI 및 시스템 설정 UI
- 전역 `AuthProvider`가 앱 부팅 시 `GET /api/auth/me`를 조회한다. 미인증 상태이면 데스크탑·모바일 공통 로그인 화면(Google 로그인 버튼 및 오류 안내)을 렌더링하고, 인증 완료 시 본 앱 라우트를 렌더링한다.
- 공통 API 클라이언트가 `401` 응답을 수신하면 인증 상태를 즉시 미인증으로 전환해 로그인 화면으로 복귀시킨다.
- Viewer 역할일 때:
  - 데스크탑 사이드바 및 모바일 네비게이션에서 관리/편집/시스템 설정 메뉴를 숨기고, 해당 경로 직접 접근 시 대시보드로 리다이렉트한다.
  - 대시보드·지출·관심종목 등 조회 가능 화면 내 쓰기/편집/삭제/동기화 버튼을 숨기거나 비활성화한다.
- 개발/E2E 환경에서만 노출되는 원클릭 `Admin ↔ Viewer` 역할 전환기를 제공한다(운영 빌드/환경에서는 API 및 UI 모두 비활성화).
- 데스크탑 시스템 설정 화면(Admin 전용)에 **접근 권한 및 인증 관리** 섹션을 추가한다:
  - `admin_emails`, `viewer_emails` 조회 및 편집(본인 Admin 이메일 삭제 시도 시 `400` 거부, 제거된 이메일의 활성 세션 즉시 폐기).
  - `mcp_api_key` 마스킹 상태 확인 및 원클릭 발급/재발급(생성 시 1회 원문 표시 및 복사 버튼 제공, 재발급 시 기존 키 즉시 무효화).
  - `settings.toml` 저장 시 기존 키움/텔레그램/네이버/DB/백업 설정과 주석을 보존한다.

### 7. 단일 포트 운영 서빙, 보안 헤더, PWA 캐시 및 `family-time` 공존
- 운영 실행 스크립트에서 `vite preview` 프로세스를 제거하고, FastAPI(`8000`)가 빌드된 프론트엔드 정적 자산과 SPA fallback을 직접 서빙한다(`/api/*` 라우터 우선 매칭 후 정적 파일·`index.html` fallback).
- PWA 서비스워커 설정에서 `/api/.*$` 런타임 캐시를 제거하여 로그아웃/세션 만료 후 자산 데이터 캐시 잔존을 방지한다.
- 모든 응답에 보안 헤더(`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`)를 추가한다.
- `family-time` 공존 불변식: 로컬 포트(`8000` vs `8100`), Tailscale Funnel 포트(`:443` vs `:8443`), 쿠키명(`assetmanager_session` vs `familytime_session`), OAuth 클라이언트 및 `oauth_state_secret`을 완전히 분리한다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 내부 구현 세부가 아니라 HTTP 요청/응답 계약, RBAC 경계, OAuth 흐름, UI 렌더링 및 E2E 사용자 여정 관점의 외부 관찰 동작을 검증한다.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  1. **FastAPI ASGI HTTP 테스트 심 (`TestClient` / `httpx.ASGITransport` + 인메모리 SQLite DB)**:
     - Catches: 미들웨어·의존성 인증 누락, Fail-Closed 위반, 세션 만료/폐기 오동작, RBAC(Admin/Viewer/MCP API Key) 401/403 경계 오류, Rate Limiting 및 보안 헤더 누락.
     - Misses: 실제 Google OAuth 서버와의 네트워크 연동 및 브라우저 쿠키/리다이렉트 동작.
  2. **주입 가능한 Google OAuth 클라이언트 심 (Fake OAuth Provider Adapter)**:
     - Catches: PKCE `code_verifier`/`code_challenge` 불일치, `state` 변조/만료, 미검증 이메일(`email_verified=false`) 및 화이트리스트 외 계정 차단 회귀.
     - Misses: Google Cloud Console 측 Redirect URI 오타나 실제 OAuth 동의 화면 설정 오류.
  3. **원격 HTTP 어댑터 통합 심 (`HttpAssetQueryAdapter` + `ASGITransport`)**:
     - Catches: MCP 클라이언트의 `X-API-Key` 헤더 누락, 잘못된 키 거부, MCP 허용 엔드포인트 성공 및 비허용 쓰기/설정 엔드포인트 403 차단 회귀.
     - Misses: 실제 `mcp_config.json` 환경변수 오설정이나 Tailscale 네트워크 계층 문제.
  4. **프론트엔드 통합 렌더링 심 (Vitest + React Testing Library — `AuthProvider`, 로그인 게이트, 역할별 라우트/UI, 시스템 설정 UI)**:
     - Catches: 미인증 로그인 화면 미표시, 401 세션 만료 복구 누락, Viewer UI에서 관리자 메뉴·편집 버튼 노출, 본인 Admin 이메일 삭제 가드 및 API Key 재발급 UI 회귀.
     - Misses: 실제 브라우저 쿠키 `SameSite`/`Secure` 동작 및 서비스워커 캐시 동작.
  5. **격리된 Playwright E2E 심 (`APP_ENV=e2e` 격리 백엔드 + 실브라우저)**:
     - Catches: 단일 포트 정적 서빙 SPA 라우팅 깨짐, 개발/E2E 역할 전환기 실제 화면 전이, 모바일/데스크탑 Viewer 화면 렌더링 회귀.
     - Misses: 실제 Google 로그인 팝업/리다이렉트 및 Tailscale Funnel 외부 TLS 종단.
- **참고할 기존 테스트 패턴 (Prior art)**:
  - 백엔드 `conftest.py`의 `client`, `asgi_app`, `db_session` 인메모리 SQLite 격리 픽스처
  - `HttpAssetQueryAdapter`의 커스텀 `transport` 주입 테스트 패턴
  - 프론트엔드 Vitest + React Testing Library 단위/통합 테스트 및 Playwright 격리 E2E 하네스

## Out of Scope (범위 제외 사항)

- 멀티 테넌트(계정별 독립 자산 데이터베이스 분리) 및 자체 회원가입·초대 링크 흐름
- 다중 API Key 발급/만료/별칭 관리 (단일 `mcp_api_key` 발급 및 재발급만 지원)
- 텔레그램 봇의 HTTP 전환 (현재 인프로세스 어댑터 유지)
- 코드 내 자동 Tailscale CLI 실행 (Funnel 전환은 인증·MCP 검증 완료 후 운영자가 절차에 따라 수동 실행)

## Further Notes (기타 참고사항)

- **안전 전환 순서**:
  1. Google OAuth + RBAC + MCP API Key + 단일 포트 서빙 구현 및 로컬/Tailnet 환경에서 전체 검증 완료
  2. 시스템 설정 UI 또는 CLI로 `mcp_api_key` 발급 후 안티그래비티 `mcp_config.json`에 `ASSET_MANAGER_API_KEY` 반영 및 MCP 도구 동작 확인
  3. 마지막 단계에서만 `tailscale funnel --bg 8000`으로 `:443` 퍼블릭 전환 (`family-time`의 `:8443` 설정은 변경하지 않음)
- **`family-time` 공존 매트릭스**:
  - 로컬 포트: AssetManager `8000` / `family-time` `8100`
  - Tailscale Funnel: AssetManager `:443` / `family-time` `:8443`
  - 세션 쿠키명: `assetmanager_session` / `familytime_session`
  - Google OAuth Client & State Secret: 앱별 완전 분리
