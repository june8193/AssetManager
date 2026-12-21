# 05 — OAuth 연결 관리 API 및 데스크탑/모바일 설정 관리 UI

**Spec:** [spec.md](../spec.md)

**What to build:** 로그인 사용자가 모바일 설정(`/m/settings`)에서 본인 OAuth 연결 목록을 확인·해제하고, Admin이 데스크탑 시스템 설정에서 사전 등록 OAuth 클라이언트 발급·삭제 및 전체 사용자 OAuth 연결 조회·강제 해제를 수행할 수 있는 API와 설정 UI를 구축한다.

**Blocked by:** 04-oauth-token-exchange-mcp-dual-auth-and-cleanup

**Status:** resolved

- [x] 로그인한 사용자(Admin/Viewer)가 본인 OAuth 연결 목록(클라이언트명, 생성일, `last_used_at`, 폐기 여부)을 조회하고 특정 연결을 즉시 해제하는 API(`/api/oauth/connections`)가 제공되며, 타 사용자의 연결은 조회·해제할 수 없다.
- [x] Admin 전용으로 전체 사용자의 OAuth 연결 목록을 조회하고 임의의 연결을 강제 해제하는 API(`/api/admin/oauth-connections`)가 제공되며, Viewer 등 비관리자 호출은 403으로 거부된다.
- [x] 화이트리스트(`admin_emails` / `viewer_emails`)에서 이메일을 제거하면 기존 웹 세션과 함께 해당 이메일의 활성 OAuth 연결도 연쇄적으로 즉시 폐기된다.
- [x] 데스크탑 시스템 설정(Admin 전용)에 사전 등록 OAuth 클라이언트 생성(1회성 `client_secret` 복사 안내)·목록·삭제 UI와 전체 사용자 OAuth 연결 조회·강제 해제 UI가 추가된다.
- [x] 모바일 설정(`/m/settings`, Admin/Viewer 공용)에 본인 OAuth 연결 목록(`last_used_at` 표시)·연결 해제 UI가 추가된다.
- [x] 백엔드 통합 심(격리 SQLite + `TestClient`)과 프론트엔드 설정 UI 통합 심(Vitest + React Testing Library)에서 위 API·연쇄 폐기 및 UI 흐름이 모두 검증된다.
