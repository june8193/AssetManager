# 01 — 원격 Streamable HTTP `/mcp` 엔드포인트 내장 및 인프로세스 22개 도구 연결

**Spec:** [spec.md](../spec.md)

**What to build:** 단일 포트 FastAPI 백엔드에 Streamable HTTP `/mcp` 엔드포인트를 내장하고, 인프로세스 어댑터를 통해 기존 22개 MCP 도구(자산·통계·시장·지출·성과·리스크 18종 + 시스템 DB·로그 4종)를 직접 호출할 수 있게 하며, `Authorization: Bearer <auth.mcp_api_key>` 인증·IP rate-limit·SPA fallback 제외를 적용한다.

**Blocked by:** None — can start immediately

**Status:** resolved

- [x] FastAPI 백엔드에 Streamable HTTP `/mcp` 엔드포인트가 내장되고 lifespan에서 세션 매니저가 정상 초기화·종료되며, SPA fallback이 `/mcp` 경로를 가로채지 않는다.
- [x] 인프로세스 어댑터가 기존 22개 MCP 도구(시스템 DB 테이블/스키마/SELECT 쿼리 및 시스템 로그 조회 4종 포함)를 루프백 HTTP 없이 백엔드 도메인 서비스·DB 세션으로 직접 처리한다.
- [x] `/mcp` 요청이 `Authorization: Bearer <token>` 헤더의 `auth.mcp_api_key`를 상수 시간 비교로 검증하고, 미인증·오류 시 401을 반환하며 IP 기반 rate-limit이 적용된다.
- [x] 백엔드 통합 심(격리 SQLite + `TestClient`)에서 `/mcp` Streamable HTTP 프로토콜을 통한 도구 목록 조회·실행, Bearer API Key 인증·차단, SPA fallback 미간섭이 모두 검증된다.
