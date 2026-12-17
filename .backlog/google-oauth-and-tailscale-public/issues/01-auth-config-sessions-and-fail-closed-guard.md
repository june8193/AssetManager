# 01 — 인증 설정, DB 세션 모델 및 Fail-Closed 인증 가드

**Spec:** [spec.md](../spec.md)

**What to build:** `settings.toml`의 `[auth]` 설정 로더(환경변수 오버라이드 포함), `auth_sessions` DB 테이블(Alembic 마이그레이션), `assetmanager_session` 쿠키 기반 세션 검증, `GET /api/auth/me` 및 `POST /api/auth/logout` 엔드포인트, 그리고 운영(`APP_ENV=production`) Fail-Closed 글로벌 인증 가드와 개발/E2E(`APP_ENV=development|e2e`) 우회 경계를 E2E로 동작하게 구현한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] `[auth]` 설정 섹션(`google_client_id`, `google_client_secret`, `google_redirect_uri`, `session_cookie_name` 기본값 `assetmanager_session`, `session_ttl_days` 기본값 `180`, `session_cookie_secure` 기본값 `true`, `oauth_state_secret`, `admin_emails`, `viewer_emails`, `mcp_api_key`, `dev_auth_bypass`) 및 대응 환경변수 오버라이드가 로드되고, 이메일은 소문자·공백 제거로 정규화된다.
- [ ] `auth_sessions` 테이블(`token_hash`, `email`, `name`, `picture`, `created_at`, `expires_at`, `revoked_at`)이 SQLite 배치 모드 지원 Alembic 마이그레이션으로 추가되며 서버 기동 시 정상 적용된다.
- [ ] 세션 생성·검증·만료·폐기 로직이 동작하며, 쿠키 토큰은 SHA-256 해시로 비교하고 현재 화이트리스트(`admin_emails`/`viewer_emails`)에서 역할을 동적 판정한다(화이트리스트에서 제거된 이메일의 세션은 즉시 거부).
- [ ] `APP_ENV=production`에서 미인증 요청은 보호된 `/api/*` 엔드포인트에서 `401`을 반환하며, `dev_auth_bypass` 설정이나 `127.0.0.1` 로컬 요청으로 우회되지 않는다.
- [ ] `APP_ENV=production`에서 OAuth/화이트리스트 필수 설정이 누락된 경우 Fail-Closed로 보호 API 접근을 차단한다.
- [ ] `GET /api/auth/me`는 미인증 시 `200`으로 `{authenticated: false, ...}`를, 인증 시 사용자 이메일·이름·역할·인증 방식을 반환하고, `POST /api/auth/logout`은 DB 세션을 폐기하고 `assetmanager_session` 쿠키를 삭제한다.
- [ ] 개발/E2E/pytest 환경(`APP_ENV=development|e2e` 또는 `pytest`)에서는 기존 테스트 호환성을 유지하면서, 운영 모드 인증 테스트가 FastAPI ASGI 테스트 심으로 검증되고 전체 `uv run pytest` 스위트가 통과한다.
