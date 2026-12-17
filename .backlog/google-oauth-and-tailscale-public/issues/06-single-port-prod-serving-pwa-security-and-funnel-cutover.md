# 06 — 단일 포트 운영 서빙, PWA 보안 강화 및 Tailscale Funnel 전환

**Spec:** [spec.md](../spec.md)

**What to build:** FastAPI 단일 포트(`8000`)에서 빌드된 프론트엔드 정적 자산(`dist`) 및 SPA fallback을 직접 서빙하도록 운영 실행 스크립트를 전환하고, PWA Workbox의 `/api/` 캐시 제거, 보안 응답 헤더 추가, 그리고 `family-time`(:8443)과 충돌 없는 Tailscale Funnel `:443` 안전 전환 운영 가이드를 완성한다.

**Blocked by:** 02-google-oauth-pkce-login-and-frontend-gate, 04-mcp-api-key-scoped-auth-and-client-integration

**Status:** ready-for-agent

- [ ] 운영 환경에서 FastAPI(`8000`)가 빌드된 프론트엔드 정적 자산과 SPA 경로 fallback을 직접 서빙하며, `/api/*` 라우터가 우선 매칭되고 미존재 API 경로는 `index.html`이 아닌 `404` JSON을 반환한다.
- [ ] 운영 실행 스크립트에서 `vite preview` 프로세스 기동이 제거되고 프론트엔드 빌드 후 단일 백엔드 프로세스로 동작한다.
- [ ] PWA 빌드 설정에서 `/api/.*$` 런타임 캐시가 제거되어 로그아웃 및 세션 만료 후 서비스워커에 자산 API 응답이 캐시되지 않는다.
- [ ] 모든 HTTP 응답에 보안 헤더(`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`)가 포함된다.
- [ ] `settings.toml.example`에 `[auth]` 설정 템플릿과 Google OAuth·Tailscale 공존 안내가 추가된다.
- [ ] `family-time`(:8443, `familytime_session`)과 포트·쿠키·OAuth 클라이언트가 완전히 분리된 Tailscale Funnel `:443` 전환 및 롤백 체크리스트 문서가 작성되며, 백엔드·프론트엔드·단일 포트 Playwright E2E 테스트가 모두 통과한다.
