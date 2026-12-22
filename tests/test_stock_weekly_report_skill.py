# -*- coding: utf-8 -*-
"""보유 알파 종목 주간 모니터링 스킬 본문 및 Google Docs 워크플로우 검증 테스트입니다."""

from tests.test_monthly_auditor_advisor_integration import (
    GDRIVE_FOLDERS,
    REPORT_INDEX_PATH,
    SKILLS_DIR,
)


def test_stock_weekly_report_skill_contains_core_workflow_and_guardrails():
    """stock-weekly-report SKILL.md가 직전 7일, 알파 필터링, 읽기 전용 가드레일 및 출력 템플릿을 포함하는지 검증합니다."""
    content = (SKILLS_DIR / "stock-weekly-report" / "SKILL.md").read_text(encoding="utf-8")

    for required in (
        "직전 7일",
        "알파(성장)",
        "get_portfolio_status",
        "읽기 전용",
        "포지션 트리거",
        "⚠️ 가설 미등록 종목",
        "gdocs mutate import-md",
        GDRIVE_FOLDERS["reports/stocks"],
        GDRIVE_FOLDERS["theses"],
    ):
        assert required in content, f"stock-weekly-report SKILL.md에 필수 항목이 누락되었습니다: {required}"


def test_report_index_documents_gdocs_workflow_for_stocks():
    """리포트 인덱스(docs/reports/README.md)에 stocks 폴더와 gdocs 조회·생성 명령이 문서화되었는지 검증합니다."""
    content = REPORT_INDEX_PATH.read_text(encoding="utf-8")

    assert GDRIVE_FOLDERS["reports/stocks"] in content
    assert "gdocs readonly read" in content
    assert "gdocs mutate import-md" in content
