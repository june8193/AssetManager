# 04 — MCP API Key 최소 권한 인증 및 클라이언트 연동

**Spec:** [spec.md](../spec.md)

**What to build:** 백엔드 `X-API-Key` 상수 시간 검증 및 MCP 최소 권한 스코프(조회 `GET`, `POST /api/dashboard/refresh`, `POST /api/system/db/query`, `/api/system/db/*`, `/api/system/logs` 허용, `/api/system/settings*` 및 모든 쓰기·삭제·재시작 차단)를 구현하고, 원격 HTTP 어댑터가 `ASSET_MANAGER_API_KEY` 환경변수를 헤더로 전송하도록 연동하며 MCP 설정 가이드를 갱신한다.

**Blocked by:** 01-auth-config-sessions-and-fail-closed-guard

**Status:** ready-for-agent

- [ ] 백엔드 인증 계층이 `X-API-Key` 헤더를 `hmac.compare_digest` 상수 시간 비교로 검증하며, 누락되거나 잘못된 키 또는 서버에 `mcp_api_key`가 미설정된 상태에서 요청 시 `401`을 반환한다.
- [ ] 유효한 MCP API Key는 모든 MCP 도구가 사용하는 조회 `GET` 엔드포인트와 `POST /api/dashboard/refresh`, `POST /api/system/db/query`, `/api/system/db/tables`, `/api/system/db/schema/*`, `/api/system/logs` 호출을 정상 수행한다.
- [ ] 유효한 MCP API Key라도 `/api/system/settings*`, `/api/system/restart`, 및 자산·거래·스냅샷·지출·관심종목·시뮬레이션 프리셋·키움 동기화 등 모든 쓰기/삭제 엔드포인트는 `403`으로 차단된다.
- [ ] 원격 HTTP 어댑터(`HttpAssetQueryAdapter`)가 `ASSET_MANAGER_API_KEY` 환경변수가 설정된 경우 모든 요청 헤더에 `X-API-Key`를 자동 포함하며, `ASGITransport` 기반 통합 테스트로 허용/차단 경계가 검증된다.
- [ ] MCP 설정 가이드 문서에 `ASSET_MANAGER_API_KEY` 설정 예시와 퍼블릭 Tailscale URL(`https://seongeuns-macbook-air.tail9df66b.ts.net`) 연동 방법이 반영된다.
