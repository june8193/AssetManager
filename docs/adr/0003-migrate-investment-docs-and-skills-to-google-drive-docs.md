# ADR-0003: 투자 지식 문서 및 리포트 산출물의 Google Drive / Google Docs 이관 (스킬 지침은 레포 마크다운 유지)

- **상태**: 부분 대체됨 (Partially Superseded by [ADR-0004](0004-migrate-interactive-skills-to-jun-agy-plugins.md): 투자 지식·리포트의 Google Drive/Docs 이관 및 리포트 6종 스킬의 레포 마크다운 유지는 유효)
- **일자**: 2026-12-22
- **대체함 (Supersedes)**: [ADR-0002](0002-tiered-report-storage-and-gdrive-readonly-fallback.md), [ADR-0001](0001-keep-skill-policies-in-markdown-and-local-batch-cli.md) *(부분 대체)*

## 컨텍스트 (Context)

기존 AssetManager는 투자 원칙(`docs/references/`), 종목별 투자 가설(`docs/theses/`), 감사 저널·리포트(`docs/audits/`), 월간 자산 리포트(`docs/reports/monthly/`)를 Git 레포지토리 내부 마크다운으로 관리하고, 고빈도 일간·주간 시황 및 종목 주간 리포트만 Google Drive 로컬 마운트(`STORAGE_DIR`)에 저장한 뒤 텔레그램으로 발송해 왔다(ADR-0001, ADR-0002).

투자 원칙·가설·감사·리포트 산출물을 Google Drive / Google Docs로 통합 관리해 Git 레포지토리의 역할을 **웹앱·백엔드·MCP 인프라 및 에이전트 스킬 정의**로 정리하되, 8종 AI 스킬 지침(`.agents/skills/`) 자체는 에이전트 툴 호출 안정성(스킬 포인터 경유 시 툴 호출 누락 방지)을 위해 레포지토리 마크다운에 직접 유지할 필요가 있다.

## 결정 (Decision)

1. **투자 지식 문서 및 리포트 산출물을 Google Drive(`AssetManager_storage/`) Google Docs로 이관한다.**
   - **`00_AssetManager_Master_Index`** *(Google Doc)*: 전체 폴더 ID/URL과 핵심 지식 문서 Google Doc 링크를 관리하는 단일 인덱스(SSOT).
   - **`principles/`**: 투자 원칙(`investment-principles`), 매매 사례 색인(`trade-cases-index`), 개별 사례 문서를 Google Docs로 이관한다.
   - **`theses/`**: 가설 인덱스(`theses_index`) 및 종목별 투자 가설 문서를 Google Docs로 이관한다.
   - **`audits/`**: 마스터 저널(`audit_journal`)은 Google Docs로 이관하고, 과거 회차별 상세 리포트 7건은 `audits/reports/`에 `.md` 원본 그대로 보존하며, 신규 감사 리포트는 Google Docs로 생성한다.
   - **`reports/`**: 기존에 Google Drive에 저장된 `.md` 리포트들은 수정 없이 그대로 유지하고, 레포지토리의 월간 리포트(`202611` 등)는 `asset_monthly/` 아카이브와 통합 유지한다. 향후 모든 신규 일·주·월간·종목 리포트는 해당 Drive 폴더에 Google Docs로 직접 생성한다.

2. **AI 스킬 지침 8종(`.agents/skills/*/SKILL.md`)은 레포지토리 마크다운에 직접 유지한다 (ADR-0001 정책 유지).**
   - `korea-daily-index-report`, `korea-weekly-index-report`, `us-daily-index-report`, `us-weekly-index-report`, `stock-weekly-report`, `asset-monthly-report`, `asset-advisor`, `asset-auditor`의 전체 실행 지침과 출력 템플릿을 각 `SKILL.md` 본문에 직접 통합 유지한다.
   - 스킬을 Google Docs 포인터로 분리하지 않고, 스킬 본문 내에서 Google Drive 폴더 ID 및 지식 문서 ID(`investment-principles`, `audit_journal`, `theses/` 등)를 직접 참조한다.

3. **로컬 스토리지 쓰기, 텔레그램 발송 및 월간 리포트 Git 자동 커밋을 중단한다.**
   - 신규 리포트 생성은 로컬 `STORAGE_DIR`에 쓰지 않고 `gdocs mutate import-md`를 통해 Google Drive 대상 폴더에 Google Docs를 직접 생성한다.
   - 텔레그램 발송 단계(`scripts/send_telegram.py`)와 이에 따른 모바일 표(Table) 금지 제약을 제거한다.
   - 월간 리포트 생성 후 레포지토리 자동 커밋·푸시 단계를 제거한다.
   - 단, 뉴스·기업 실적 수집용 로컬 CLI(`scripts/query_news.py`, `scripts/query_us_news.py`, `scripts/query_stock_fundamentals.py`)는 향후 MCP 이관 전까지 현행대로 유지한다(ADR-0001 부분 유지).

4. **레포지토리 내 이관 완료 문서를 제거하여 SSOT 충돌을 방지한다.**
   - `docs/references/`, `docs/theses/`, `docs/audits/`, `docs/reports/monthly/` 및 스킬 내부 분리 템플릿 3종을 삭제한다(과거 이력은 Git 히스토리에 보존).
   - `docs/reports/README.md`는 Google Drive 마스터 인덱스 및 폴더·문서 링크 안내서로 갱신한다.

## 근거 및 트레이드오프 (Rationale & Trade-offs)

- **에이전트 툴 호출 안정성 확보**: 스킬 지침을 Google Docs 포인터로 위임하면 에이전트가 지침 로드 단계에서 툴 호출을 누락하거나 오동작할 위험이 있으므로, 스킬 본문을 `.agents/skills/*/SKILL.md`에 직접 유지하여 즉시 실행 가능성을 보장한다.
- **인프라와 투자 산출물의 관심사 분리**: 투자 지식과 리포트 산출물은 Google Drive/Docs로 일원화되어 레포지토리 커밋 노이즈와 개발 브랜치 충돌이 제거된다.
- **공존 기간 조회 비용**: 과거 `.md` 리포트는 `gdrive readonly download`, 신규 Google Docs는 `gdocs readonly read`로 조회 방식이 이원화되지만, 기존 산출물을 변환하지 않고 보존하는 원칙을 지키면서 점진적으로 Google Docs로 수렴할 수 있다.

## 결과 (Consequences)

- `ADR-0002`는 본 결정으로 대체(`Superseded`)되며, `ADR-0001`은 스킬 마크다운 유지 및 뉴스·실적 CLI 유지 부분을 제외하고 부분 대체(`Partially Superseded`)된다.
- 스킬 계약 테스트(`tests/test_monthly_auditor_advisor_integration.py`, `tests/test_stock_weekly_report_skill.py`)는 레포 내 8종 `SKILL.md` 직접 본문 유지, Google Drive/Docs 참조 정합성, 레포 내 이관 문서 미존재 및 `ADR-0003`을 검증하도록 갱신한다.
- `scripts/send_telegram.py`, `scripts/get_storage_dir.py` 및 백엔드 텔레그램 봇(`src/backend/telegram/`)은 기존 테스트(`tests/test_report_scripts.py` 등)와 함께 당분간 유지한다.
