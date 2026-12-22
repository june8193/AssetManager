# 03 — 인프로세스 MCP 22개 도구 전체 회귀 및 어댑터 계약 테스트

**Spec:** [spec.md](../spec.md)

**What to build:** Streamable HTTP `/mcp` 엔드포인트에 등록된 전체 22개 MCP 도구를 모두 1회 이상 호출하여 인프로세스 경로의 회귀를 방지하고, `AssetQueryPort` 양대 어댑터(`InProcessAssetQueryAdapter` vs `HttpAssetQueryAdapter`) 간 응답 스키마 및 필드 타입 동등성을 검증하는 회귀 테스트 스위트를 구축합니다.

**Blocked by:** 01-fix-market-and-stock-inprocess-tools, 02-fix-risk-benchmark-ratio-expense-inprocess-tools

**Status:** resolved

- [ ] 사전 합의된 **Streamable HTTP `/mcp` JSON-RPC 통합 심**을 통해 등록된 전체 22개 MCP 도구를 모두 호출하고, JSON-RPC `error` 또는 `isError` 없이 유효한 응답을 반환함을 검증합니다.
- [ ] 사전 합의된 **`AssetQueryPort` 양대 어댑터 계약 대조 심**(`InProcessAssetQueryAdapter` vs `HttpAssetQueryAdapter` over `httpx.ASGITransport`)에서 HTTP 루프백 없이 핵심 도메인 메서드들의 반환 스키마와 필드 타입(ISO 날짜/시각 문자열 포함)이 일치함을 검증합니다.
- [ ] `uv run pytest` 전체 백엔드 테스트 스위트가 순차 실행으로 모두 통과합니다.
