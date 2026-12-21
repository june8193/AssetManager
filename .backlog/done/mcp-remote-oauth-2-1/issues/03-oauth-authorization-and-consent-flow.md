# 03 — OAuth 2.1 인가 엔드포인트, Google 로그인 `next` 복귀 및 권한 동의 화면

**Spec:** [spec.md](../spec.md)

**What to build:** `GET/POST /oauth/authorize`에서 PKCE(`S256`)·`redirect_uri`·`resource`를 검증하고, 미로그인 사용자는 Google OAuth 로그인 후 안전하게 `/oauth/authorize`로 복귀(`DEV_AUTH_BYPASS` 호환 포함)한 뒤, 명시적 권한 동의 화면에서 승인 시 1회용 Authorization Code(5분 만료)를 발급하게 한다.

**Blocked by:** 02-oauth-discovery-and-client-registration

**Status:** resolved

- [x] `GET /oauth/authorize`가 등록된 `client_id`·`redirect_uri` 정확 일치, `response_type=code`, PKCE `code_challenge_method=S256`, 및 선택적 RFC 8707 `resource` 파라미터를 검증한다.
- [x] 유효한 세션이 없는 경우 Google OAuth 로그인(`/api/auth/google/login`·`/callback`)을 거친 뒤 안전한 내부 상대 경로(`next`, `/oauth/authorize?...` 형태만 허용하고 외부 URL·프로토콜 상대 URL 차단)로 자동 복귀하며, `DEV_AUTH_BYPASS` 개발 환경과도 호환된다.
- [x] 화이트리스트 사용자(`admin` 또는 `viewer`)에게 클라이언트 이름, 리디렉션 호스트, MCP 권한 범위를 안내하는 HTML 권한 동의 화면(CSRF 토큰 검증 포함)을 제공하고, 승인 시 1회용 Authorization Code(5분 만료, SHA-256 해시 저장)를 발급하며 거절 시 `error=access_denied`로 리디렉션한다.
- [x] `/oauth/authorize` 경로에 IP 기반 rate-limit이 적용된다.
- [x] 백엔드 통합 심(격리 SQLite + `TestClient`)에서 PKCE/`redirect_uri`/`resource` 검증, Google 로그인 `next` 복귀 및 오픈 리디렉션 차단, CSRF 검증, 코드 발급·거절이 모두 검증된다.
