# 03 — 감사·자문 스킬 리포트 참조 정합화 및 ADR-0002 기록

**Spec:** [spec.md](../spec.md)

**What to build:** `asset-auditor` 및 `asset-advisor` 스킬이 월간 자산 리포트는 레포지토리 내부에서 직접 로드하고 일간·주간 시황 리포트는 로컬 `STORAGE_DIR` 우선 + 미존재 시 리포트 인덱스 문서 기준 `gdrive readonly` 폴백 조회하도록 갱신하며, 이번 리포트 계층 분리 및 Drive 폴백 결정을 `ADR-0002`로 기록한다.

**Blocked by:** 01-migrate-monthly-reports-and-drive-index

**Status:** ready-for-agent

## Acceptance Criteria

- [ ] `asset-auditor` 스킬의 보고서 계층 탐색 지침이 월간 보고서는 레포지토리 내부에서 직접 로드하고, 주간·일간 보고서는 로컬 우선 + 리포트 인덱스 문서 기반 `gdrive readonly` 폴백으로 갱신된다.
- [ ] `asset-advisor` 스킬의 참조 자원 목록에 레포지토리 월간 리포트 및 리포트 인덱스 문서(Drive 폴백)가 반영된다.
- [ ] `ADR-0002` 문서가 기존 `ADR-0001` 한국어 형식을 따라 작성되어 계층 분리 결정, 트레이드오프(연 600+ 커밋 노이즈·`gdrive` API 쿼터 제한·로컬 마운트 무인 안정성), 범위 제약을 기록한다.
- [ ] `uv run pytest tests/test_report_scripts.py`가 모두 통과한다.
