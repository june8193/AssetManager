# 05 — 데스크탑 인증·권한 설정 및 MCP API Key 관리 UI

**Spec:** [spec.md](../spec.md)

**What to build:** Admin 전용 시스템 설정 API와 데스크탑 시스템 설정 화면에 인증 관리 섹션을 추가하여, `admin_emails`/`viewer_emails` 확인·편집(본인 Admin 이메일 삭제 방지 가드 및 권한 회수 시 세션 즉시 무효화)과 `mcp_api_key` 마스킹 조회 및 원클릭 발급/재발급(1회 원문 표시·복사)을 E2E로 완성한다.

**Blocked by:** 03-rbac-viewer-restrictions-and-dev-role-switcher, 04-mcp-api-key-scoped-auth-and-client-integration

**Status:** ready-for-agent

- [ ] 시스템 설정 조회 응답에 `[auth]` 상태(이메일 화이트리스트 목록, OAuth 설정 여부, 마스킹된 `google_client_secret` 및 `mcp_api_key`)가 포함되며 비밀키 원문은 노출되지 않는다.
- [ ] Admin이 이메일 화이트리스트(`admin_emails`, `viewer_emails`)를 수정해 저장하면 `settings.toml`의 기존 섹션(키움·텔레그램·네이버·DB·백업)과 주석이 손상 없이 보존된다.
- [ ] 현재 로그인한 Admin 본인의 이메일을 `admin_emails`에서 제거하려는 요청은 `400`으로 차단되어 자가 잠금(Lockout)이 방지된다.
- [ ] 화이트리스트에서 이메일이 제거되면 해당 이메일에 연결된 모든 활성 `auth_sessions` 레코드가 즉시 폐기(`revoked_at` 설정)된다.
- [ ] Admin 전용 MCP API Key 발급/재발급 엔드포인트가 `secrets.token_urlsafe(32)` 기반 키를 생성해 `settings.toml`에 저장하고 응답으로 1회 원문을 반환하며, 재발급 즉시 기존 키는 무효화된다.
- [ ] 데스크탑 시스템 설정 UI에서 이메일 화이트리스트 편집, 본인 삭제 방지 피드백, MCP API Key 원클릭 발급/재발급 및 복사 버튼이 동작하며 백엔드·프론트엔드 통합 테스트가 통과한다.
