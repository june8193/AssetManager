# ADR-0004: 인터랙티브 상담·감사 스킬 2종(`asset-advisor`, `asset-auditor`)의 글로벌 플러그인(`jun-agy-plugins`) 이관

- **상태**: 대체됨 (Superseded by [ADR-0005](0005-migrate-report-skills-and-news-mcp.md))
- **일자**: 2026-12-23
- **대체함 (Supersedes)**: [ADR-0003](0003-migrate-investment-docs-and-skills-to-google-drive-docs.md) *(부분 대체)*

## 컨텍스트 (Context)

[ADR-0003](0003-migrate-investment-docs-and-skills-to-google-drive-docs.md)에서 투자 지식 문서·리포트 산출물을 Google Drive/Docs로 이관하고 8종 스킬 지침을 `.agents/skills/` 마크다운에 유지하기로 결정한 이후, `asset-advisor`와 `asset-auditor`는 로컬 스크립트나 레포지토리 파일 의존성 없이 오직 원격 `assetmanager` MCP 서버와 `gdrive`/`gdocs`만 사용하여 동작하는 구조가 완성되었다.

반면 두 스킬은 AssetManager 개발 워크스페이스뿐만 아니라 일상 대화나 다른 프로젝트 워크스페이스에서도 수시로 호출되는 개인 자산 상담·정기 감사 스킬이다. 이를 글로벌 플러그인 모노레포(`jun-agy-plugins/plugins/asset-manager/skills/`)로 이관하면 어느 환경에서나 동일하게 사용할 수 있으며, 원본을 AssetManager 레포에서 제거해야 스킬 중복 로딩과 단일 진실 공급원(SSOT) 분열을 방지할 수 있다.

## 결정 (Decision)

1. **`asset-advisor`, `asset-auditor` 2종을 `jun-agy-plugins`로 완전 이관한다.**
   - 두 스킬(`SKILL.md`)을 `jun-agy-plugins/plugins/asset-manager/skills/`로 이관하고, AssetManager 레포의 `.agents/skills/asset-advisor/`, `.agents/skills/asset-auditor/` 디렉토리는 삭제해 단일 SSOT를 유지한다.
   - 이관된 글로벌 스킬에는 타 워크스페이스 워킹 트리 오염 방지를 위해 OS 임시 디렉토리(`$env:TEMP` / `/tmp`) 또는 아티팩트 `scratch/` 경로 사용 규칙과 `assetmanager`(`asset-manager_assetmanager`) MCP 미연결·호출 실패 가드레일을 포함한다.

2. **정기 리포트 6종 스킬은 AssetManager `.agents/skills/`에 유지한다.**
   - `korea-daily-index-report`, `korea-weekly-index-report`, `us-daily-index-report`, `us-weekly-index-report`, `stock-weekly-report`, `asset-monthly-report` 6종은 로컬 CLI(`scripts/query_news.py`, `scripts/query_us_news.py`, `scripts/query_stock_fundamentals.py`)에 의존하거나 AssetManager 문맥에서 정기 배치 리포트를 생성하는 성격이므로 레포지토리 내 마크다운 유지를 계속한다.

## 근거 및 트레이드오프 (Rationale & Trade-offs)

- **중복 로딩 및 SSOT 분열 방지**: 글로벌 플러그인과 워크스페이스 `.agents/skills/`에 동일 이름의 스킬이 공존하면 두 버전이 충돌하거나 한쪽만 수정되어 지침이 어긋날 수 있으므로 완전 이관(원본 삭제)을 선택했다.
- **실행 환경 적합성**: 원격 MCP와 Google Drive/Docs만 사용하는 인터랙티브 스킬은 글로벌 플러그인으로 분리해 범용성을 확보하고, 로컬 배치 CLI와 결합된 리포트 스킬은 프로젝트 레포에 남겨 경계를 명확히 했다.

## 결과 (Consequences)

- `ADR-0003`은 본 결정으로 부분 대체(`Partially Superseded`)되며, 투자 지식·리포트의 Google Drive/Docs 이관 및 리포트 6종 스킬의 레포 마크다운 유지 정책은 계속 유효하다.
- `docs/reports/README.md`는 정기 리포트 6종(AssetManager `.agents/skills/`)과 인터랙티브 상담·감사 2종(`jun-agy-plugins/plugins/asset-manager/skills/`)의 관리 위치를 분리 안내한다.
- 계약 테스트(`tests/test_monthly_auditor_advisor_integration.py`)는 레포 내 6종 리포트 스킬 유지, 이관된 2종 스킬의 레포 미존재, 및 `ADR-0004` 존재 여부를 검증하도록 갱신한다.
