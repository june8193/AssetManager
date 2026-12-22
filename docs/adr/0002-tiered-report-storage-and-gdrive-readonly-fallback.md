# ADR-0002: 리포트 계층 분리(월간 레포 통합) 및 Google Drive 읽기 전용 폴백

- **상태**: 대체됨 (Superseded by [ADR-0003](0003-migrate-investment-docs-and-skills-to-google-drive-docs.md))
- **일자**: 2026-12-06

## 컨텍스트 (Context)

AssetManager에서 자산 점검(`docs/audits/`), 종목 가설(`docs/theses/`), 투자 원칙(`docs/references/`)은 이미 Git 레포지토리 내부 단일 진실 공급원(SSOT)으로 통합되어 있었으나, 자산 월간 리포트(`asset_monthly`)와 국내·미국 일간/주간 시황 리포트 4종(`korea_market`, `us_market`)은 외부 Google Drive 로컬 마운트(`STORAGE_DIR`)에 분리 저장되어 있었다.

이로 인해 두 가지 상충하는 문제가 발생했다.
1. 장기 자산 의사결정 이력에 해당하는 월간 자산 리포트가 감사·가설 문서와 분리되어 있어, 로컬 Google Drive 마운트(`G:\`)가 없는 PC나 세션에서는 조회가 불가능했다.
2. 반대로 일간·주간 시황 리포트 4종은 이미 491건 이상 누적되어 연 600건 이상 생성되므로, 모든 리포트를 Git 레포지토리에 통합하면 대규모 커밋 노이즈와 진행 중인 개발 브랜치 간 충돌 위험이 크다.

## 결정 (Decision)

1. **리포트 성격에 따른 계층 분리 저장소 전략을 채택한다.**
   - **장기 자산 지식 (월간 자산 리포트)**: Git 레포지토리 내부 `docs/reports/monthly/Asset_monthly_report_YYYYMM.md`에 단독 저장하고 버전 관리한다(Google Drive 이중 저장은 수행하지 않음). 기존 Drive(`asset_monthly`)에 축적된 3건(`202608`, `202609`, `202610`)은 레포지토리로 이관하고, Drive 원본은 읽기 전용 아카이브로 유지(삭제 금지)한다.
   - **고빈도 시장 시황 (국내·미국 일간/주간 4종)**: 기존 Google Drive `AssetManager_storage/reports`에 유지한다.

2. **외부 Drive 링크 단일 인덱스(SSOT) 및 읽기 전용 폴백 규칙을 둔다.**
   - `docs/reports/README.md`를 단일 인덱스로 두어 월간 리포트 목록과 실제 운영 Google Drive 폴더 ID·URL을 중앙 관리한다(개별 스킬에 폴더 ID를 중복 하드코딩하지 않음).
   - 시황 리포트 조회(`asset-monthly-report`, `asset-auditor`, `asset-advisor`)는 **로컬 `STORAGE_DIR` 우선 조회**를 수행하고, 로컬 마운트 경로가 존재하지 않는 환경에서만 인덱스 문서의 폴더 ID를 참조해 `gdrive readonly` CLI(`ls` / `search` / `download`)로 읽기 전용 폴백 조회를 수행한다(`gdrive mutate` 금지).

3. **월간 리포트 자동 커밋 안전장치를 강제한다.**
   - `asset-monthly-report` 스킬은 텔레그램 발송 후 생성된 월간 리포트 파일 1건만 명시적으로 스테이징(`git add "docs/reports/monthly/Asset_monthly_report_YYYYMM.md"`)하여 커밋·푸시한다(`git add .` 금지).
   - 현재 브랜치가 `main`이 아니거나 원격 충돌로 `git push`가 실패하면 강제 푸시(`--force`), 자동 리베이스, 자동 병합을 시도하지 않고 로컬 커밋만 유지한 채 경고 안내로 종료한다.

## 근거 및 트레이드오프 (Rationale & Trade-offs)

- **연 600+ 커밋 노이즈 방지**: 연 600건 이상 발생하는 고빈도 일간·주간 시황 문서를 Git에서 제외함으로써 레포지토리 비대화와 개발 브랜치 충돌을 방지하고, 장기 의사결정 맥락인 월간 자산 리포트만 감사·가설과 함께 버전 관리한다.
- **`gdrive` API 쿼터 제한 완화**: `gdrive` CLI 공용 프로젝트는 일시적인 `RATE_LIMIT_EXCEEDED`가 발생할 수 있다. 로컬 마운트(`STORAGE_DIR`)가 연결된 환경에서는 로컬 파일 시스템으로 즉시 조회하여 API 호출과 네트워크 지연을 회피하고, 폴백 시에도 불필요한 재귀 호출 없이 `--max` 지정 조회를 권장한다.
- **로컬 마운트 무인 안정성 유지**: 정기 일간·주간 시황 리포트 생성(쓰기)은 기존 서버 PC 로컬 마운트(`STORAGE_DIR`)와 `scripts/get_storage_dir.py` 방식을 그대로 유지하여, `gdrive` API 쿼터나 쓰기 권한 팝업 없이 무인 스케줄러가 안정적으로 동작하도록 한다.
- **트레이드오프 수용**: 로컬 마운트가 없는 환경에서 시황을 조회할 때는 `gdrive readonly` 인증 상태 및 API 쿼터에 의존하지만, 월간 자산 리포트와 감사·가설 문서는 Git만으로 100% 독립 조회가 가능하다.

## 결과 (Consequences)

- **범위 제약 (Out of Scope)**: 일간·주간 시황 리포트 4종의 Git 레포지토리 통합 및 쓰기 경로의 `gdrive mutate` 전환, Google Drive 기존 `asset_monthly` 아카이브 원본 삭제는 의도적으로 제외한다.
- **스킬 및 테스트 정합성**: `asset-monthly-report`, `asset-auditor`, `asset-advisor` 스킬은 `docs/reports/monthly/` 직접 참조와 로컬 우선 + `docs/reports/README.md` 기반 `gdrive readonly` 폴백 규칙을 따른다.
- **배치 CLI 유지**: `scripts/get_storage_dir.py` 및 `scripts/send_telegram.py`는 ADR-0001과 동일하게 유지하며 `tests/test_report_scripts.py`로 회귀를 검증한다.
