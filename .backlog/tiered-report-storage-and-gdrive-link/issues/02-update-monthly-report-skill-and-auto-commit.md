# 02 — 월간 리포트 스킬 레포 단독 저장·Drive 폴백·자동 커밋 적용

**Spec:** [spec.md](../spec.md)

**What to build:** `asset-monthly-report` 스킬을 갱신하여 주간 시황 수집 시 로컬 우선 + 리포트 인덱스 문서 기반 `gdrive readonly` 폴백을 지원하고, 월간 리포트를 레포지토리 월간 디렉터리에 단독 저장 → 해당 경로로 텔레그램 발송 → 생성 파일 1건만 단일 스테이징하여 자동 `git commit & push`(비-main 브랜치 또는 push 충돌 시 안전 종료 가드레일 포함)하도록 워크플로우를 완성한다.

**Blocked by:** 01-migrate-monthly-reports-and-drive-index

**Status:** ready-for-agent

## Acceptance Criteria

- [ ] 주간 시황 수집 단계가 로컬 `STORAGE_DIR` 우선 탐색 후 경로 미존재 시 리포트 인덱스 문서의 Drive 폴더 ID로 `gdrive readonly` 폴백 조회하도록 명시된다.
- [ ] 보고서 생성 단계가 레포지토리 월간 리포트 디렉터리에 단독 저장하도록 갱신되고, 텔레그램 발송 단계가 해당 레포지토리 파일 경로를 인자로 전달한다.
- [ ] Git 반영 단계가 신규 추가되어 생성된 파일 1건만 명시적 스테이징(`git add .` 금지) 후 한국어 커밋 메시지로 커밋·푸시하며, 비-main 브랜치이거나 push 충돌 시 강제 푸시 없이 로컬 커밋만 유지하고 경고 종료하는 가드레일이 명시된다.
- [ ] `uv run pytest tests/test_report_scripts.py`가 모두 통과한다.
