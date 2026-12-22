# ADR-0003: 투자 지식 문서·리포트 및 스킬 지침의 Google Drive / Google Docs 전면 이관

- **상태**: 채택됨 (Accepted)
- **일자**: 2026-12-22
- **대체함 (Supersedes)**: [ADR-0001](0001-keep-skill-policies-in-markdown-and-local-batch-cli.md), [ADR-0002](0002-tiered-report-storage-and-gdrive-readonly-fallback.md)

## 컨텍스트 (Context)

기존 AssetManager는 투자 원칙(`docs/references/`), 종목별 투자 가설(`docs/theses/`), 감사 저널·리포트(`docs/audits/`), 월간 자산 리포트(`docs/reports/monthly/`) 및 8종의 투자·시황 스킬 지침(`.agents/skills/`)을 Git 레포지토리 내부 마크다운으로 관리하고, 고빈도 일간·주간 시황 및 종목 주간 리포트만 Google Drive 로컬 마운트(`STORAGE_DIR`)에 저장한 뒤 텔레그램으로 발송해 왔다(ADR-0001, ADR-0002).

그러나 Gemini 등 외부 AI 클라이언트에서도 `assetmanager` 원격 MCP 서버 연동이 가능해짐에 따라, Git 레포지토리의 역할을 **웹앱·백엔드·MCP 인프라 코드 관리**로 명확히 한정하고, **투자 원칙·가설·감사·리포트 작성 등 투자 활동 및 산출물은 모두 Google Drive / Google Docs 기반으로 일원화**할 필요가 생겼다.

## 결정 (Decision)

1. **Google Drive(`AssetManager_storage/`) 단일 루트 아래 Google Docs로 전면 이관한다.**
   - **`00_AssetManager_Master_Index`** *(Google Doc)*: 전체 폴더 ID/URL과 핵심 지식 문서·스킬 지침 Google Doc 링크를 관리하는 단일 인덱스(SSOT).
   - **`principles/`**: 투자 원칙(`investment-principles`), 매매 사례 색인(`trade-cases-index`), 개별 사례 문서를 Google Docs로 이관한다.
   - **`theses/`**: 가설 인덱스(`theses_index`) 및 종목별 투자 가설 문서를 Google Docs로 이관한다.
   - **`audits/`**: 마스터 저널(`audit_journal`)은 Google Docs로 이관하고, 과거 회차별 상세 리포트 7건은 `audits/reports/`에 `.md` 원본 그대로 보존하며, 신규 감사 리포트는 Google Docs로 생성한다.
   - **`skills/`**: 투자·시황 스킬 8종(`korea-daily-index-report`, `korea-weekly-index-report`, `us-daily-index-report`, `us-weekly-index-report`, `stock-weekly-report`, `asset-monthly-report`, `asset-advisor`, `asset-auditor`)의 지침과 출력 템플릿을 **스킬당 1개 Google Doc**(단일 본문)으로 작성한다.
   - **`reports/`**: 기존에 Google Drive에 저장된 `.md` 리포트들은 수정 없이 그대로 유지하고, 레포지토리의 월간 리포트(`202611` 등)는 `asset_monthly/` 아카이브와 통합 유지한다. 향후 모든 신규 일·주·월간·종목 리포트는 해당 Drive 폴더에 Google Docs로 직접 생성한다.

2. **레포지토리 `.agents/skills/<name>/SKILL.md`는 얇은 포인터로 전환한다.**
   - 대상 8종 스킬의 `SKILL.md`는 YAML frontmatter(`name`, `description`)와 해당 스킬의 Google Doc URL/ID, 그리고 `gdocs readonly read <DOC_ID>`로 최신 지침을 읽어 실행하라는 안내만 유지한다.
   - `release-assetmanager`는 레포지토리 개발·릴리즈 전담 스킬이므로 레포에 그대로 유지한다.

3. **로컬 스토리지 쓰기, 텔레그램 발송 및 월간 리포트 Git 자동 커밋을 중단한다.**
   - 신규 리포트 생성은 로컬 `STORAGE_DIR`에 쓰지 않고 `gdocs mutate import-md`를 통해 Google Drive 대상 폴더에 Google Docs를 직접 생성한다.
   - 텔레그램 발송 단계(`scripts/send_telegram.py`)와 이에 따른 모바일 표(Table) 금지 제약을 제거한다.
   - 월간 리포트 생성 후 레포지토리 자동 커밋·푸시 단계를 제거한다.
   - 단, 뉴스·기업 실적 수집용 로컬 CLI(`scripts/query_news.py`, `scripts/query_us_news.py`, `scripts/query_stock_fundamentals.py`)는 향후 MCP 이관 전까지 현행대로 유지한다.

4. **레포지토리 내 이관 완료 문서를 제거하여 SSOT 충돌을 방지한다.**
   - `docs/references/`, `docs/theses/`, `docs/audits/`, `docs/reports/monthly/` 및 스킬 내부 보조 템플릿 3종을 삭제한다(과거 이력은 Git 히스토리에 보존).
   - `docs/reports/README.md`는 Google Drive 마스터 인덱스 및 폴더·문서 링크 안내서로 갱신한다.

## 근거 및 트레이드오프 (Rationale & Trade-offs)

- **인프라와 투자 활동의 관심사 분리**: 코드 변경과 무관한 투자 문서·월간 리포트 커밋이 레포에서 제거되어 개발 브랜치 충돌과 노이즈가 사라지며, Gemini/Antigravity 어느 환경에서든 동일한 Google Drive/Docs SSOT에 접근할 수 있다.
- **공존 기간 조회 비용**: 과거 `.md` 리포트는 `gdrive readonly download`, 신규 Google Docs는 `gdocs readonly read`로 조회 방식이 이원화되지만, 기존 산출물을 변환하지 않고 보존하는 원칙을 지키면서 점진적으로 Google Docs로 수렴할 수 있다.
- **API 쿼터 및 네트워크 의존성**: 로컬 마운트 대신 `gdocs`/`gdrive` CLI를 직접 사용하므로 공용 OAuth 프로젝트의 분당 쿼터 제한(`RATE_LIMIT_EXCEEDED`)에 영향을 받을 수 있으나, 마스터 인덱스 및 개별 스킬 문서에 대상 폴더/문서 ID를 직접 명시해 불필요한 탐색 호출을 최소화한다.

## 결과 (Consequences)

- `ADR-0001`과 `ADR-0002`는 본 결정으로 대체(`Superseded`)된다.
- 스킬 계약 테스트(`tests/test_monthly_auditor_advisor_integration.py`, `tests/test_stock_weekly_report_skill.py`)는 포인터 `SKILL.md`, `docs/reports/README.md` 마스터 인덱스, 레포 내 이관 문서 미존재 및 `ADR-0003` 정합성을 검증하도록 갱신한다.
- `scripts/send_telegram.py`, `scripts/get_storage_dir.py` 및 백엔드 텔레그램 봇(`src/backend/telegram/`)은 기존 테스트(`tests/test_report_scripts.py` 등)와 함께 당분간 유지한다.
