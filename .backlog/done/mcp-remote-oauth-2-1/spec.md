# Spec: AssetManager 원격 MCP(Streamable HTTP) 전환 및 OAuth 2.1 지원

## Problem Statement (문제 정의)

1. 현재 AssetManager MCP는 로컬 stdio 실행(`uv run`)과 `X-API-Key` 기반 REST API 호출에 의존하고 있어, Gemini 앱 등 URL 기반 클라우드 원격 MCP 클라이언트를 직접 연결할 수 없다.
2. 원격 MCP 클라이언트가 요구하는 MCP 공식 OAuth 2.1 표준(`/.well-known/oauth-*` Discovery + Authorization Code PKCE + Dynamic Client Registration) 및 `401` `WWW-Authenticate` 챌린지를 제공하지 않아 외부 AI 앱과의 안전한 연동이 불가능하다.

## Solution (해결 방안)

기존 단일 포트 FastAPI 백엔드(Tailscale Funnel 환경 포함)에 인프로세스 서비스 호출 기반의 **Streamable HTTP `/mcp` 엔드포인트**와 **MCP 표준 OAuth 2.1 인증 서버**를 내장하고, 기존 로컬 stdio MCP 실행 경로 및 REST `/api/*`의 `X-API-Key` 인증 경로를 제거하여 원격 URL 방식으로 완전 전환한다.

- **병행 인증 (`/mcp` 전용)**: `/mcp` 엔드포인트는 `Authorization: Bearer <token>` 헤더를 통해 **OAuth 2.1 Access Token**과 기존 `settings.toml`의 단일 정적 **`auth.mcp_api_key`** 를 병행 인증한다.
- **클라이언트 등록 (DCR + 사전 등록 병행)**: URL만으로 간편 연결하는 클라이언트(Gemini 앱 등)는 RFC 7591 동적 클라이언트 등록(`POST /oauth/register`)으로 자동 연결되고, 수동 Client ID/Secret 입력이 필요한 클라이언트는 Admin이 데스크탑 시스템 설정에서 사전 등록해 발급할 수 있다.
- **실시간 화이트리스트·역할 상속 및 격리**: OAuth 연결은 승인한 사용자의 정규화 이메일을 소유자로 기록하고 매 `/mcp` 요청 시 화이트리스트 기반 역할(`admin` / `viewer`)을 실시간 상속한다. OAuth Bearer 토큰은 REST `/api/*` 엔드포인트에서 일절 허용하지 않는다.

## User Stories (사용자 스토리)

1. As an Admin or Viewer, I want to connect the Gemini app to AssetManager `/mcp` using only the server URL via Dynamic Client Registration (DCR), Google OAuth login, and an explicit consent screen, so that I can query portfolio and expense data remotely without static API keys.
2. As an Admin, I want to pre-register OAuth clients (Client ID, one-time Client Secret, and allowed redirect URIs) in desktop system settings, so that OAuth clients requiring manual credentials can connect securely.
3. As an Antigravity or local MCP user, I want to connect to the remote `/mcp` URL using `Authorization: Bearer <auth.mcp_api_key>`, so that local/CLI MCP workflows work over HTTP without running a separate stdio process.
4. As an authenticated user, I want my OAuth connection to stay active automatically via Refresh Token sliding renewal (180 days) with token rotation and reuse detection, so that I rarely need to re-login while stolen tokens are immediately blocked.
5. As an AssetManager maintainer, I want OAuth tokens to inherit the approving user's real-time whitelist role (`admin` or `viewer`) on `/mcp` — allowing `admin` and `auth.mcp_api_key` all 22 tools while blocking `viewer` from the 4 system DB/log tools (but allowing `refresh_market_prices` and the other 17 tools), and immediately revoking active OAuth connections when an email is removed from the whitelist.
6. As an Admin or Viewer, I want to view my connected OAuth apps (client name, creation date, `last_used_at`) and disconnect any app in mobile settings (`/m/settings`), so that I can manage which external apps have access to my data.
7. As an Admin, I want to view all users' OAuth connections and force-revoke any connection in desktop system settings, so that I can respond to lost devices or security incidents.
8. As an AssetManager maintainer, I want legacy local stdio MCP entrypoints and REST `/api/*` `X-API-Key` authentication removed, and OAuth Bearer tokens completely rejected on REST `/api/*`, so that authentication boundaries stay minimal and clear.

## Implementation Decisions (구현 결정사항)

- **원격 `/mcp` Streamable HTTP 내장 및 인프로세스 도구 연결**:
  - 단일 포트 FastAPI 백엔드에 Streamable HTTP `/mcp` 엔드포인트를 마운트하고 lifespan과 연동한다.
  - 기존 22개 MCP 도구(자산·포트폴리오·통계·스냅샷·거래·시장·지출·벤치마크·리스크 18종 + 시스템 DB 테이블/스키마/SELECT 쿼리/로그 조회 4종)를 인프로세스 어댑터를 통해 백엔드 도메인 서비스와 직접 연결한다.
  - SPA fallback 라우팅에서 `mcp`, `oauth`, `.well-known` 하위 경로를 제외해 정적 fallback이 MCP/OAuth 요청을 가로채지 않도록 한다.
- **Discovery & `401` 챌린지**:
  - `GET /.well-known/oauth-protected-resource` (RFC 9728) 및 `GET /.well-known/oauth-authorization-server` (RFC 8414) 메타데이터 엔드포인트를 제공한다.
  - `/mcp` 미인증·실패(`401`) 응답 시 `WWW-Authenticate: Bearer resource_metadata="<public_base_url>/.well-known/oauth-protected-resource"` 헤더를 반환해 원격 클라이언트가 Discovery를 자동 시작하도록 한다.
  - 공개 베이스 URL은 `PUBLIC_BASE_URL` 환경 설정을 우선 사용하고, 미설정 시 `google_redirect_uri`의 origin 또는 리버스 프록시 헤더(`X-Forwarded-Proto`, `X-Forwarded-Host`)를 통해 Tailscale Funnel 환경에 맞게 해석한다.
- **클라이언트 등록 (DCR + Admin 사전 등록 병행)**:
  - **동적 클라이언트 등록(DCR)**: `POST /oauth/register` (RFC 7591)를 지원한다. IP 기반 rate-limit을 적용하고, `redirect_uris`는 `https://` 또는 `http://localhost`·`http://127.0.0.1`만 허용하며, 승인된 연결이 없는 미사용 DCR 클라이언트는 24시간 후 자동 정리한다.
  - **Admin 사전 등록 클라이언트**: Admin 전용 관리 API(`/api/admin/oauth-clients`)로 클라이언트 이름과 허용 `redirect_uris` 목록을 등록하면 `client_id`와 1회성 `client_secret`(DB에는 SHA-256 해시만 저장)을 발급·조회·삭제할 수 있다.
- **인가·Google 로그인 복귀·권한 동의 흐름**:
  - `GET/POST /oauth/authorize`는 PKCE `S256`(`code_challenge`, `code_challenge_method=S256`)과 등록된 `redirect_uri`의 정확한 일치를 필수로 검증하며, RFC 8707 `resource` 파라미터가 전달되면 현재 서버 리소스와 일치하는지 확인한다.
  - 유효한 세션이 없는 경우 기존 Google OAuth 로그인 흐름으로 이동한 뒤 안전한 내부 상대 경로(`next`, `/oauth/authorize?...` 형태만 허용하고 외부 URL·프로토콜 상대 URL 차단)로 자동 복귀한다. 로컬 개발 우회(`DEV_AUTH_BYPASS`) 흐름과도 호환되도록 한다.
  - 로그인된 화이트리스트 사용자(`admin` 또는 `viewer`)에게는 클라이언트 이름, 리디렉션 호스트, MCP 권한 범위를 안내하는 명시적 권한 동의 화면(HTML, CSRF 토큰 검증 포함)을 제공한다. 승인 시 1회용 Authorization Code(5분 만료, SHA-256 해시 저장)를 발급하고, 거절 시 `error=access_denied`로 리디렉션한다.
- **토큰 수명, Rotation, `/mcp` 병행 인증 및 역할 상속**:
  - `POST /oauth/token` (`authorization_code` 및 `refresh_token` grant 지원)과 `POST /oauth/revoke` (RFC 7009)를 제공한다.
  - **Access Token**: 불투명(opaque) 토큰의 SHA-256 해시 저장, **1시간** 유효.
  - **Refresh Token**: 불투명 토큰의 SHA-256 해시 저장, **180일 슬라이딩 만료** 및 **교체 갱신(Rotation)** 적용. 이미 교체된 이전 Refresh Token이 재사용되면 탈취 시도로 간주하여 해당 연결(grant) 전체를 즉시 폐기한다.
  - **`/mcp` 병행 인증**: `Authorization: Bearer <token>` 헤더에서 `auth.mcp_api_key`와 상수 시간 비교(`hmac.compare_digest`)가 일치하면 `admin` 수준(`role="mcp"`)으로 인증하고, 그 외 토큰은 OAuth Access Token 검증 경로로 처리해 활성 연결·만료 여부·화이트리스트 실시간 역할을 확인하고 `last_used_at`을 갱신한다.
  - **도구 권한 격리**: `admin` 역할과 `auth.mcp_api_key`는 22개 전체 도구를 허용하고, `viewer` 역할은 시스템 DB·로그 4개 도구(`get_db_tables`, `get_db_schema`, `execute_db_query`, `get_system_logs`) 호출만 차단하며 `refresh_market_prices`를 포함한 나머지 18개 도구는 허용한다.
  - **REST `/api/*` 격리 및 레거시 제거**: REST `/api/*`에서는 OAuth Bearer 토큰을 일절 허용하지 않으며, 기존 `X-API-Key` 인증 경로와 로컬 stdio MCP 실행 경로를 제거한다.
- **연결 관리 API 및 설정 UI**:
  - 본인 연결 관리 API(`/api/oauth/connections`): 로그인 사용자 본인의 OAuth 연결 목록 조회 및 즉시 해제.
  - Admin 관리 API(`/api/admin/oauth-connections`): 전체 사용자의 OAuth 연결 목록 조회 및 강제 해제.
  - 화이트리스트(`admin_emails` / `viewer_emails`)에서 이메일 제거 시 기존 세션 폐기와 함께 해당 이메일의 활성 OAuth 연결도 연쇄 폐기한다.
  - 데스크탑 시스템 설정(Admin 전용)에 사전 등록 OAuth 클라이언트 관리(1회성 Secret 복사)·전체 OAuth 연결 조회/강제 해제 UI를 추가하고, 모바일 설정(`/m/settings`, Admin/Viewer 공용)에 본인 OAuth 연결 조회/해제 UI를 추가한다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 구현 세부사항이 아닌 HTTP/OAuth/MCP 프로토콜 및 UI 사용자 관점의 외부 관찰 동작을 검증한다.
- **사전 합의 테스트 심(Pre-agreed Seams — `/ticket-runner`에서 그대로 사용)**:
  - **백엔드 HTTP / OAuth / MCP 통합 심** (FastAPI `TestClient` + 격리 SQLite·Alembic 마이그레이션): Catches `/mcp` Streamable HTTP 22개 도구 인프로세스 호출, `Authorization: Bearer` 정적 키+OAuth 병행 인증, 실시간 화이트리스트·역할 상속(`viewer` 시스템 4종 차단 / `refresh_market_prices` 허용), OAuth 2.1 Discovery(`/.well-known/*`), SPA fallback 미간섭, DCR/사전 등록 CRUD, Google 로그인 `next` 복귀·동의 화면·CSRF·PKCE(`S256`), 토큰 교환·수명·Rotation·재사용 탐지·`revoke`, `WWW-Authenticate` 401 챌린지, IP rate-limit, REST `/api/*` 격리(`X-API-Key` 제거·OAuth Bearer 차단), 연결 관리 API 및 화이트리스트 제거 연쇄 폐기 회귀 / Misses 실제 Tailscale Funnel 리버스 프록시의 TLS/헤더 전달, 실제 Gemini 앱의 외부 네트워크 및 OAuth 클라이언트 UI 동작
  - **프론트엔드 설정 UI 통합 심** (Vitest + React Testing Library로 데스크탑 시스템 설정 및 모바일 설정 컴포넌트 렌더링, API 서비스/fetch 모킹): Catches Admin의 사전 등록 OAuth 클라이언트 발급·1회성 Secret 복사·삭제 및 전체 사용자 OAuth 연결 조회·강제 해제, Admin/Viewer의 모바일 설정 본인 OAuth 연결 목록(`last_used_at`)·연결 해제 흐름과 에러/빈 상태 회귀 / Misses 실제 브라우저 클립보드 권한 정책, 백엔드 응답 스키마와의 런타임 계약 불일치(백엔드 심으로 보완)
- **참고할 기존 테스트 패턴 (Prior art)**:
  - 백엔드 격리 SQLite + `TestClient` 기반 인증·MCP 통합 테스트 패턴
  - 프론트엔드 데스크탑 시스템 설정·모바일 설정 Vitest + React Testing Library 통합 테스트 패턴

## Out of Scope (범위 제외 사항)

- MCP 쓰기/수정/삭제 도구 추가(기존 22개 도구 범위 유지)
- 도구·계좌 단위의 세분화 OAuth 스코프 선택
- DB 기반 다중 정적 API Key 발급 시스템(기존 단일 `auth.mcp_api_key` 유지)
- 기존 REST `/api/*` 엔드포인트의 OAuth Bearer 토큰 인증 허용
- 외부 IdP(Auth0, Keycloak 등) 연동

## Further Notes (기타 참고사항)

- 모든 저장 토큰(`client_secret`, Authorization Code, Access Token, Refresh Token)은 원문을 저장하지 않고 SHA-256 해시로만 DB에 보관한다.
- 공개 `/oauth/register`, `/oauth/authorize`, `/oauth/token`, `/oauth/revoke` 및 `/mcp` 엔드포인트에는 기존 인증 엔드포인트와 일관된 IP 기반 rate-limit을 적용한다.
- Tailscale Funnel 환경에서 별도 포트 분리 없이 기존 단일 포트 FastAPI 서버로 동작한다.
