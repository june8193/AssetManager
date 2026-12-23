# ADR-0005: 정기 리포트 스킬 6종 글로벌 플러그인(`jun-agy-plugins`) 이관 및 뉴스·펀더멘털 원격 MCP 전환

- **상태**: 채택됨 (Accepted)
- **일자**: 2026-12-23
- **대체함 (Supersedes)**: [ADR-0004](0004-migrate-interactive-skills-to-jun-agy-plugins.md), [ADR-0001](0001-keep-skill-policies-in-markdown-and-local-batch-cli.md) *(부분 대체)*

## 컨텍스트 (Context)

[ADR-0004](0004-migrate-interactive-skills-to-jun-agy-plugins.md)에서는 인터랙티브 상담·감사 스킬 2종(`asset-advisor`, `asset-auditor`)만 글로벌 플러그인(`jun-agy-plugins`)으로 이관하고, 정기 리포트 스킬 6종(`korea-daily-index-report`, `korea-weekly-index-report`, `us-daily-index-report`, `us-weekly-index-report`, `stock-weekly-report`, `asset-monthly-report`)은 로컬 CLI(`scripts/query_news.py`, `scripts/query_us_news.py`, `scripts/query_stock_fundamentals.py`) 의존성 때문에 AssetManager `.agents/skills/`에 유지했다.

이로 인해 두 가지 한계가 남아 있었다.
1. AssetManager 워크스페이스 외부나 macOS/Windows 간 범용 실행이 불가능하고, 동일 도메인의 자산·리포트 스킬이 두 저장소에 이원화되어 관리되었다.
2. 네이버 뉴스 API 키 설정 및 외부 뉴스·실적 크롤링이 클라이언트 로컬 CLI에 의존해 실행 환경마다 동작 편차가 발생했다.

## 결정 (Decision)

1. **뉴스·펀더멘털 조회 및 원문 추출을 백엔드 공용 서비스와 원격 MCP 도구 3종으로 승격한다.**
   - AssetManager 원격 Streamable HTTP MCP 서버에 읽기 전용(`readOnlyHint=True`) 도구 3종(`search_kr_news`, `search_us_news`, `get_stock_fundamentals`)을 추가한다.
   - 동기 `yfinance` 호출은 `asyncio.to_thread`로 격리하고, 기존 로컬 CLI 4종(`scripts/query_news.py`, `scripts/query_us_news.py`, `scripts/query_stock_fundamentals.py`, `scripts/article_extractor.py`) 및 전용 레거시 테스트는 완전 제거한다.

2. **정기 리포트 스킬 6종을 `jun-agy-plugins`로 완전 이관하고 로컬 중복본을 삭제한다.**
   - 6종 리포트 스킬을 `jun-agy-plugins/plugins/asset-manager/skills/`로 이관하여 전체 자산·리포트 스킬 8종을 글로벌 플러그인에서 단일 진실 공급원(SSOT)으로 관리한다.
   - 이관된 스킬은 원격 `assetmanager`(`asset-manager_assetmanager`) MCP 도구를 사용하며, 미연결 또는 오류 반환 시 임의 웹검색 폴백·수치 추정 없이 즉시 중단하는 엄격 모드 가드레일과 OS 임시 디렉토리/아티팩트 `scratch/` 경로 사용 규칙을 따른다.
   - AssetManager 로컬 `.agents/skills/`에서는 이관된 6종을 삭제하고, 레포지토리 개발·배포 전용인 `release-assetmanager`만 유지한다.

## 근거 및 트레이드오프 (Rationale & Trade-offs)

- **실행 환경 독립성 및 단일 SSOT**: 외부 API 키(네이버 Open API)와 크롤링 로직이 원격 MCP 서버로 일원화되므로, 어떤 OS·워크스페이스에서든 동일한 품질로 리포트를 생성할 수 있다.
- **중복 로딩 방지**: 로컬 `.agents/skills/`에서 이관 완료 스킬을 제거함으로써 글로벌 플러그인과의 지침 충돌 및 버전 드리프트를 원천 차단한다.
- **범위 경계 유지**: 로컬 배치 I/O 유틸리티(`scripts/get_storage_dir.py`, `scripts/send_telegram.py`)와 개발·배포 전용 스킬(`release-assetmanager`)은 레포지토리 고유 역할로 유지한다.

## 결과 (Consequences)

- `ADR-0004`는 본 결정으로 대체(`Superseded`)되며, `ADR-0001`은 뉴스·실적 로컬 CLI 유지 부분이 추가로 대체되어 부분 대체(`Partially Superseded`) 상태를 유지한다.
- `docs/reports/README.md`는 전체 자산·리포트 스킬 8종이 글로벌 플러그인(`jun-agy-plugins/plugins/asset-manager/skills/`)에서 관리됨을 명시한다.
- 계약 테스트(`tests/test_monthly_auditor_advisor_integration.py`, `tests/test_stock_weekly_report_skill.py`)는 `.agents/skills/`에 `release-assetmanager`만 남고 이관 8종 및 제거된 CLI 4종이 부재하며 `ADR-0005` 및 인덱스 정합성이 유지되는지 검증한다.
