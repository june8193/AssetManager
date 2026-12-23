# 04 — 정기 리포트 스킬 6종을 jun-agy-plugins로 이관

**Spec:** [spec.md](../spec.md)

**What to build:** AssetManager의 정기 리포트 스킬 6종을 글로벌 `asset-manager` 플러그인(`jun-agy-plugins`)으로 이관하여 로컬 CLI 스크립트 대신 신규 원격 MCP 도구 3종을 호출하도록 전환하고, 엄격 모드 가드레일과 OS 임시 경로 규칙 및 플러그인 버전을 갱신한다.

**Blocked by:** 01-kr-us-news-mcp-tools, 02-stock-fundamentals-mcp-tool

**Status:** ready-for-agent

- [ ] 리포트 스킬 6종(`asset-monthly-report`, `korea-daily-index-report`, `korea-weekly-index-report`, `stock-weekly-report`, `us-daily-index-report`, `us-weekly-index-report`)을 글로벌 `asset-manager` 플러그인 스킬 디렉토리로 이관한다.
- [ ] `korea-daily-index-report`, `us-daily-index-report`, `stock-weekly-report`의 로컬 파이썬 스크립트 호출을 각각 `search_kr_news`, `search_us_news`, `get_stock_fundamentals` 원격 MCP 도구 호출로 치환한다.
- [ ] 이관된 6개 스킬 모두에 `assetmanager` (`asset-manager_assetmanager`) 원격 MCP 식별자, 엄격 모드 가드레일(MCP 미연결·호출 실패 시 임의 웹검색 폴백이나 수치 추정 없이 즉시 중단), OS 임시 디렉토리 또는 아티팩트 `scratch/` 경로 사용 규칙을 적용한다.
- [ ] 글로벌 `asset-manager` 플러그인 매니페스트 버전을 `0.3.0`으로 상향하고, 플러그인 모노레포 `README.md`의 포함된 스킬 목록을 갱신한다.
- [ ] 이관된 6개 스킬 본문에 삭제 예정 레거시 파이썬 스크립트 참조가 남아 있지 않음을 확인한다.
