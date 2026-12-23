# -*- coding: utf-8 -*-
"""종목 주간 모니터링 리포트 인덱스 및 Google Docs 워크플로우 계약 검증 테스트입니다."""

from tests.test_monthly_auditor_advisor_integration import (
    GDRIVE_FOLDERS,
    REPORT_INDEX_PATH,
    SKILLS_DIR,
)


def test_stock_weekly_report_skill_removed_from_local_repo():
    """글로벌 플러그인으로 이관된 stock-weekly-report 스킬이 로컬 레포에서 제거되었는지 검증합니다."""
    assert not (SKILLS_DIR / "stock-weekly-report").exists()


def test_report_index_documents_gdocs_workflow_for_stocks():
    """리포트 인덱스(docs/reports/README.md)에 stocks 폴더와 gdocs 조회·생성 명령이 문서화되었는지 검증합니다."""
    content = REPORT_INDEX_PATH.read_text(encoding="utf-8")

    assert GDRIVE_FOLDERS["reports/stocks"] in content
    assert "gdocs readonly read" in content
    assert "gdocs mutate import-md" in content
