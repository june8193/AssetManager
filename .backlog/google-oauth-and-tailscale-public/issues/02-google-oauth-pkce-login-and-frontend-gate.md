# 02 — Google OAuth PKCE 로그인 및 프론트엔드 로그인 게이트

**Spec:** [spec.md](../spec.md)

**What to build:** Google OAuth 2.0(Authorization Code + PKCE + 서명된 `state` + IP 기반 Rate Limiting) 로그인/콜백 엔드포인트와 프론트엔드 전역 `AuthProvider`, 데스크탑/모바일 로그인 게이트, 로그아웃 및 `401` 세션 만료 복구 흐름을 E2E로 완성한다.

**Blocked by:** 01-auth-config-sessions-and-fail-closed-guard

**Status:** ready-for-agent

- [ ] `GET /api/auth/google/login`이 PKCE `code_verifier`/`code_challenge`(S256)와 서명된 `state`를 생성해 단기 HttpOnly 쿠키에 저장하고 Google 인가 URL로 리다이렉트한다.
- [ ] `GET /api/auth/google/callback`이 `state` 서명·만료 및 PKCE를 검증한 뒤 주입 가능한 OAuth 클라이언트 어댑터로 토큰 교환 및 사용자 정보를 조회하며, `email_verified`가 거짓이거나 화이트리스트에 없는 계정은 `403`으로 차단한다.
- [ ] 콜백 검증 성공 시 `auth_sessions` 레코드를 생성하고 `assetmanager_session` 쿠키(`HttpOnly`, `SameSite=Lax`, `Secure=session_cookie_secure`)를 발급해 루트(`/`)로 리다이렉트한다.
- [ ] `/api/auth/*` 엔드포인트에 IP 기반 Rate Limiting이 적용되어 과도한 요청 시 `429`를 반환한다.
- [ ] 프론트엔드 전역 `AuthProvider`가 앱 부팅 시 `GET /api/auth/me`를 조회하여 미인증 시 데스크탑·모바일 공통 로그인 화면을 렌더링하고, 인증 시 기존 앱 라우트를 표시한다.
- [ ] 공통 API 클라이언트가 `401` 응답을 수신하면 인증 상태를 초기화해 로그인 화면으로 전환하며, 사이드바/모바일 설정의 로그아웃 동작이 `POST /api/auth/logout` 호출 후 로그인 화면으로 복귀한다.
- [ ] Fake OAuth 어댑터 심 기반 백엔드 테스트와 Vitest 프론트엔드 통합 테스트가 모두 통과한다.
