# -*- coding: utf-8 -*-
"""보유 알파 종목 주간 모니터링 Google Docs 조회·생성 워크플로우 검증 테스트입니다."""

from tests.test_monthly_auditor_advisor_integration import (
    GDRIVE_FOLDERS,
    MIGRATED_SKILLS,
    REPORT_INDEX_PATH,
)


def test_report_index_documents_gdocs_workflow_for_stocks():
    """리포트 인덱스(docs/reports/README.md)에 stocks 폴더와 gdocs 조회·생성 명령이 문서화되었는지 검증합니다."""
    content = REPORT_INDEX_PATH.read_text(encoding="utf-8")

    assert GDRIVE_FOLDERS["reports/stocks"] in content
    assert MIGRATED_SKILLS["stock-weekly-report"] in content
    assert "gdocs readonly read" in content
    assert "gdocs mutate import-md" in content
