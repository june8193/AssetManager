# 04 — OAuth 토큰 교환·Rotation, `/mcp` 병행 인증·역할 상속 및 레거시 stdio/`X-API-Key` 제거

**Spec:** [spec.md](../spec.md)

**What to build:** `POST /oauth/token`·`/oauth/revoke`로 1시간 Access Token과 180일 슬라이딩 Refresh Token(Rotation·재사용 탐지)을 발급·갱신·폐기하고, `/mcp`가 `auth.mcp_api_key`와 OAuth Access Token 병행 인증·`WWW-Authenticate` 401 챌린지·실시간 역할 상속(`viewer` 시스템 4종 차단)을 수행하며, REST `/api/*`의 `X-API-Key` 및 기존 로컬 stdio MCP를 제거한다.

**Blocked by:** 01-remote-mcp-streamable-http-endpoint, 03-oauth-authorization-and-consent-flow

**Status:** resolved

- [x] `POST /oauth/token`의 `authorization_code` grant가 1회용 `code` 만료·중복 사용·PKCE `code_verifier`(S256)·`redirect_uri`·(기밀 클라이언트의 경우) `client_secret`을 검증하고 Access Token(1시간)과 Refresh Token(180일 슬라이딩)을 발급한다.
- [x] `POST /oauth/token`의 `refresh_token` grant가 Refresh Token Rotation과 180일 슬라이딩 만료 연장을 수행하며, 이미 교체된 이전 Refresh Token 재사용이 탐지되면 해당 연결(grant) 전체를 즉시 폐기한다.
- [x] `POST /oauth/revoke` (RFC 7009)로 전달된 Access/Refresh Token 및 연결을 즉시 폐기할 수 있고, `/oauth/token`·`/oauth/revoke`에 IP 기반 rate-limit이 적용된다.
- [x] `/mcp` 엔드포인트가 `auth.mcp_api_key`와 OAuth Access Token을 병행 수용해 `last_used_at`을 갱신하고 매 요청마다 이메일 기반 화이트리스트 역할(`admin` / `viewer`)을 실시간 상속하며, 미인증·만료 요청에는 `WWW-Authenticate: Bearer resource_metadata="..."` 헤더가 포함된 401을 반환한다.
- [x] `/mcp` 도구 실행 시 `admin` 및 `auth.mcp_api_key`는 전체 22개 도구를 허용하고, `viewer`는 시스템 DB/로그 4개 도구(`get_db_tables`, `get_db_schema`, `execute_db_query`, `get_system_logs`)만 차단하며 `refresh_market_prices`를 포함한 나머지 18개 도구를 허용한다. 화이트리스트에서 제거된 이메일의 토큰은 즉시 거부된다.
- [x] REST `/api/*` 요청에서 OAuth Bearer 토큰과 기존 `X-API-Key` 헤더 인증 경로가 모두 제거/차단되며(세션 쿠키 전용 유지), 기존 로컬 stdio MCP 코드·테스트가 정리되고 MCP 설정 가이드가 원격 URL/OAuth 방식으로 갱신된다.
- [x] 백엔드 통합 심(격리 SQLite + `TestClient`)에서 토큰 교환·갱신·Rotation 재사용 차단·폐기, `/mcp` 병행 인증·역할 상속·도구 권한 격리·401 챌린지, REST `/api/*` 격리가 모두 검증된다.
