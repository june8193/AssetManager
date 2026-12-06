# 01 — 기존 월간 리포트 이관 및 Google Drive 리포트 인덱스 문서 작성

**Spec:** [spec.md](../spec.md)

**What to build:** Google Drive(`AssetManager_storage/reports/asset_monthly`)의 기존 자산 월간 리포트 3건(`202608`, `202609`, `202610`)을 레포지토리 내부 월간 리포트 디렉터리로 이관하고, 월간 리포트 위치와 외부 Google Drive 시황 리포트 폴더 ID/URL 및 `gdrive readonly` 폴백 조회 규칙을 담은 단일 인덱스 문서를 작성한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

## Acceptance Criteria

- [ ] 기존 월간 리포트 3건(`Asset_monthly_report_202608.md`, `Asset_monthly_report_202609.md`, `Asset_monthly_report_202610.md`)이 레포지토리 월간 리포트 디렉터리에 UTF-8 무손실로 이관되고 원본과 내용이 일치한다.
- [ ] Google Drive 원본 파일은 삭제하지 않고 아카이브로 유지한다.
- [ ] 리포트 인덱스 문서에 월간 리포트 경로, 실제 운영 Google Drive 폴더 ID/URL(`AssetManager_storage/reports`, `korea_market`, `us_market`), 그리고 로컬 `STORAGE_DIR` 우선 → 미존재 시 `gdrive readonly` 폴백 조회 절차가 명시된다.
- [ ] 구 폴더(`Asset_jun_bot_storage`) ID가 인덱스 문서에 혼입되지 않는다.
