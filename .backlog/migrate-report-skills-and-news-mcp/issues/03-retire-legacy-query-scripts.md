# 03 — 레거시 CLI 스크립트 제거 및 MCP 25종 통합 테스트 완성

**Spec:** [spec.md](../spec.md)

**What to build:** 기존 로컬 뉴스·펀더멘털·원문 추출 CLI 스크립트 4종과 레거시 테스트를 완전 삭제하고, Streamable HTTP `/mcp` 엔드포인트 통합 테스트가 신규 3종을 포함한 전체 25개 MCP 도구의 목록·인프로세스 호출·어노테이션·안내 지침을 모두 검증하도록 완성한다.

**Blocked by:** 01-kr-us-news-mcp-tools, 02-stock-fundamentals-mcp-tool

**Status:** ready-for-agent

- [ ] 기존 로컬 뉴스·미국 뉴스·종목 펀더멘털·원문 추출 CLI 스크립트 4종 및 구 CLI 전용 테스트를 삭제하고, 원문 추출 테스트가 신규 공용 서비스를 검증하도록 전환한다.
- [ ] `MCP_SERVER_INSTRUCTIONS`에 신규 3종 도구(`search_kr_news`, `search_us_news`, `get_stock_fundamentals`) 안내 문구를 반영한다.
- [ ] Streamable HTTP `/mcp` 통합 테스트의 기대 도구 집합을 22종에서 25종으로 갱신하고, 신규 3종 서비스 호출을 mock 처리해 외부 네트워크 없이 25개 전체 도구 인프로세스 호출 및 `readOnlyHint` 어노테이션·지침 검증을 통과시킨다.
- [ ] 코드베이스 전체에서 삭제된 레거시 스크립트 4종에 대한 잔존 참조가 0건임을 확인한다.
