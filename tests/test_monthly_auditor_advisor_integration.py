# -*- coding: utf-8 -*-
"""월간 자산 리포트·감사·자문 스킬의 종목별 주간 리포트 연동 계약 검증 테스트입니다."""

from pathlib import Path
import re


ROOT_DIR = Path(__file__).resolve().parent.parent
MONTHLY_SKILL_PATH = ROOT_DIR / ".agents" / "skills" / "asset-monthly-report" / "SKILL.md"
MONTHLY_TEMPLATE_PATH = (
    ROOT_DIR / ".agents" / "skills" / "asset-monthly-report" / "references" / "report-template.md"
)
AUDITOR_SKILL_PATH = ROOT_DIR / ".agents" / "skills" / "asset-auditor" / "SKILL.md"
ADVISOR_SKILL_PATH = ROOT_DIR / ".agents" / "skills" / "asset-advisor" / "SKILL.md"
REPORT_INDEX_PATH = ROOT_DIR / "docs" / "reports" / "README.md"

GDRIVE_FOLDER_IDS = (
    "1KnP1YfifySxvTQ4b4qindeElUU_jzbsD",
    "14sO8eTG7gsXmxmxYewh83-bXelh02h38",
    "1aY2l727Phih_sPuS6_i2aHfRm4xojOVL",
)


def test_monthly_report_skill_collects_stock_weekly_reports_including_closed():
    """월간 리포트 스킬이 당월 종목별 주간 리포트(중도 청산 포함)를 로컬 우선 + gdrive readonly 폴백으로 수집하는지 검증합니다."""
    content = MONTHLY_SKILL_PATH.read_text(encoding="utf-8")

    assert "reports/stocks/*/" in content
    assert "{TICKER}_weekly_report_YYYYMMDD.md" in content
    assert "START_DATE" in content and "END_DATE" in content
    assert "중도 청산" in content and "CLOSED" in content
    assert "STORAGE_DIR" in content
    assert "docs/reports/README.md" in content
    assert "gdrive readonly" in content
    assert "gdrive mutate" in content


def test_monthly_report_template_has_alpha_holdings_summary_without_tables():
    """월간 리포트 템플릿에 표 없는 '보유 알파 종목 월간 동향 & 가설 요약' 섹션과 누락 안내 규칙이 있는지 검증합니다."""
    content = MONTHLY_TEMPLATE_PATH.read_text(encoding="utf-8")

    # 마크다운 표(Table) 서식 금지
    assert not re.search(r"^\s*\|[\s:-]+\|", content, flags=re.MULTILINE), (
        "월간 리포트 템플릿에 마크다운 표 서식이 포함되어서는 안 됩니다."
    )

    for required in (
        "보유 알파 종목 월간 동향 & 가설 요약",
        "2~3줄",
        "[청산]",
        "당월 발행된 보유 알파 종목 주간 리포트 없음",
        "🟢 가설 견고 유지",
        "🟡 주의 관찰",
        "🔴 가설 훼손 신호",
        "⚠️ 가설 미등록",
    ):
        assert required in content, f"월간 리포트 템플릿에 필수 항목이 누락되었습니다: {required}"


def test_asset_auditor_skill_integrates_stock_weekly_reports():
    """자산 감사 스킬이 직전 감사일 이후 종목별 주간 리포트를 로컬 우선 + gdrive readonly 폴백으로 통합하는지 검증합니다."""
    content = AUDITOR_SKILL_PATH.read_text(encoding="utf-8")

    assert "LAST_AUDIT_DATE" in content
    assert "reports/stocks/" in content
    assert "{TICKER}_weekly_report_YYYYMMDD.md" in content
    assert "STORAGE_DIR/reports/stocks/*/" in content
    assert "docs/reports/README.md" in content
    assert "gdrive readonly" in content
    assert "gdrive mutate" in content
    assert "예비 진단" in content and "가설 점검 인터뷰" in content


def test_asset_advisor_skill_references_stock_weekly_reports():
    """자산 자문 스킬의 참조 자원 및 조회 안내에 종목별 주간 리포트(로컬 우선 + gdrive readonly 폴백)가 반영되었는지 검증합니다."""
    content = ADVISOR_SKILL_PATH.read_text(encoding="utf-8")

    assert "reports/stocks/{TICKER}_{종목명}/" in content
    assert "{TICKER}_weekly_report_YYYYMMDD.md" in content
    assert "docs/theses/" in content
    assert "STORAGE_DIR/reports/" in content
    assert "docs/reports/README.md" in content
    assert "gdrive readonly" in content
    assert "gdrive mutate" in content


def test_skills_use_report_index_ssot_without_hardcoding_folder_ids():
    """월간·감사·자문 스킬이 Google Drive 폴더 ID를 중복 하드코딩하지 않고 단일 리포트 인덱스(SSOT)만 참조하는지 검증합니다."""
    index_content = REPORT_INDEX_PATH.read_text(encoding="utf-8")
    for folder_id in GDRIVE_FOLDER_IDS:
        assert folder_id in index_content

    for skill_path in (MONTHLY_SKILL_PATH, AUDITOR_SKILL_PATH, ADVISOR_SKILL_PATH):
        skill_content = skill_path.read_text(encoding="utf-8")
        assert "docs/reports/README.md" in skill_content
        for folder_id in GDRIVE_FOLDER_IDS:
            assert folder_id not in skill_content, (
                f"{skill_path.name}에 Google Drive 폴더 ID({folder_id})가 중복 하드코딩되어 있습니다."
            )
