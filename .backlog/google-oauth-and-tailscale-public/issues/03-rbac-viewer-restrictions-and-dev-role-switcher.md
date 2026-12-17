# 03 — RBAC 뷰어 권한 제한 및 개발용 역할 전환기

**Spec:** [spec.md](../spec.md)

**What to build:** 백엔드 Admin/Viewer 역할 기반 접근 제어(Viewer는 조회 `GET` 및 시뮬레이션 계산 `POST /api/simulation/run*`만 허용, `/api/system/*` 및 모든 쓰기 `403` 차단)와 프론트엔드 Viewer 전용 UI 제한(관리·설정·편집 메뉴/버튼 숨김 및 비허용 경로 리다이렉트), 개발/E2E 전용 원클릭 Admin/Viewer 역할 전환기를 E2E로 완성한다.

**Blocked by:** 02-google-oauth-pkce-login-and-frontend-gate

**Status:** ready-for-agent

- [ ] 백엔드 RBAC 가드가 `viewer` 역할의 `GET` 요청(단 `/api/system/*` 제외)과 비파괴 시뮬레이션 계산 `POST /api/simulation/run`, `/api/simulation/run-recurring`, `/api/simulation/run-dynamic`만 허용한다.
- [ ] `viewer` 역할이 `/api/system/*` 또는 자산·거래·스냅샷·지출·관심종목·시뮬레이션 프리셋·키움 동기화 등 모든 쓰기(`POST`/`PUT`/`PATCH`/`DELETE`)를 요청하면 `403`을 반환한다.
- [ ] 화이트리스트에서 사용자의 역할이 변경되거나 제거되면 기존 세션에 즉시 반영된다(재로그인 불필요).
- [ ] 프론트엔드 Viewer 역할일 때 데스크탑 사이드바 및 모바일 네비게이션에서 관리·편집·시스템 설정 메뉴가 숨겨지고, 비허용 URL 직접 접근 시 대시보드로 리다이렉트되며, 화면 내 쓰기/편집/삭제 버튼이 숨겨진다.
- [ ] 개발/E2E 환경(`APP_ENV=development|e2e`)에서만 동작하는 Admin/Viewer 역할 전환기가 제공되어 UI와 백엔드 요청 모두에서 Viewer 동작을 즉시 테스트할 수 있으며, `APP_ENV=production`에서는 전환 API와 UI가 완전히 비활성화된다.
- [ ] 백엔드 RBAC 경계 테스트와 프론트엔드 Viewer UI/라우트 가드 Vitest 테스트가 모두 통과한다.
