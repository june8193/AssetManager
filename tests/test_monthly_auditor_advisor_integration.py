# -*- coding: utf-8 -*-
"""스킬 마크다운 본문 유지 및 Google Drive / Google Docs 이관 정합성 검증 테스트입니다."""

from pathlib import Path
import re


ROOT_DIR = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT_DIR / ".agents" / "skills"
REPORT_INDEX_PATH = ROOT_DIR / "docs" / "reports" / "README.md"
ADR_DIR = ROOT_DIR / "docs" / "adr"

MASTER_INDEX_DOC_ID = "1GBz-_UIYBVzP6-Du22zF4fXKVr6IQFGxuU42JN_bMyc"
PRINCIPLES_DOC_ID = "1N40Fhd0S0r2z0dDknzzf1lv1w_gwO49b_pZy9IO_sY4"
TRADE_CASES_INDEX_DOC_ID = "1TMjkABqhEXjVyEdvczubEqQxNu8jGgTSNHGdKquahIU"
AUDIT_JOURNAL_DOC_ID = "1F9T67a7iHq-BIaMcHnAy3LAHYG1aNumGE3F3SLRwBUI"

GDRIVE_FOLDERS = {
    "AssetManager_storage": "1tOuca2Fta2TEqUI4c7TA7Pv6MlwoCxOg",
    "principles": "1l4_vthE4uIH7rzTGByakQ_mg1B_By89d",
    "theses": "1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy",
    "audits": "1i-2T93vXgj3yi2cy154TumAryBoGpBsf",
    "audits/reports": "1FLsfuoJQP2BfHFZHCD7utgCdfjw3Dmdp",
    "reports": "1KnP1YfifySxvTQ4b4qindeElUU_jzbsD",
    "reports/asset_monthly": "1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f",
    "reports/stocks": "1O-__bd-z7xBD_KNtBlZlwAvNA21e812W",
    "reports/korea_market": "14sO8eTG7gsXmxmxYewh83-bXelh02h38",
    "reports/us_market": "1aY2l727Phih_sPuS6_i2aHfRm4xojOVL",
}

SKILL_REQUIRED_REFS = {
    "korea-daily-index-report": ("1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4", "gdocs mutate import-md"),
    "korea-weekly-index-report": ("1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4", "18yZtRC6BY4QDA8ccdw8aL5Uos8V2JyXz", "gdocs mutate import-md"),
    "us-daily-index-report": ("1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24", "gdocs mutate import-md"),
    "us-weekly-index-report": ("1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24", "1BDgHxsJXNhGTpXntWL3mNmOkmnNbKatg", "gdocs mutate import-md"),
    "stock-weekly-report": (GDRIVE_FOLDERS["reports/stocks"], GDRIVE_FOLDERS["theses"], AUDIT_JOURNAL_DOC_ID, "gdocs mutate import-md"),
    "asset-monthly-report": (GDRIVE_FOLDERS["reports/asset_monthly"], GDRIVE_FOLDERS["reports/stocks"], PRINCIPLES_DOC_ID, "gdocs mutate import-md"),
    "asset-advisor": (PRINCIPLES_DOC_ID, TRADE_CASES_INDEX_DOC_ID, GDRIVE_FOLDERS["theses"], GDRIVE_FOLDERS["reports/stocks"]),
    "asset-auditor": (PRINCIPLES_DOC_ID, TRADE_CASES_INDEX_DOC_ID, AUDIT_JOURNAL_DOC_ID, GDRIVE_FOLDERS["audits/reports"], GDRIVE_FOLDERS["theses"]),
}


def test_all_eight_skills_keep_inline_instructions_and_gdrive_refs():
    """8종 스킬 SKILL.md가 Google Docs 포인터가 아닌 전체 실행 지침 본문과 Drive 참조를 직접 포함하는지 검증합니다."""
    for skill_name, required_refs in SKILL_REQUIRED_REFS.items():
        skill_path = SKILLS_DIR / skill_name / "SKILL.md"
        assert skill_path.exists(), f"스킬 파일이 존재하지 않습니다: {skill_path}"
        content = skill_path.read_text(encoding="utf-8")

        assert content.startswith("---\n"), f"{skill_name}: YAML 프론트매터로 시작해야 합니다."
        frontmatter_match = re.match(r"^---\n(.*?)\n---\n", content, flags=re.DOTALL)
        assert frontmatter_match, f"{skill_name}: 유효한 YAML 프론트매터 블록이 있어야 합니다."

        frontmatter = frontmatter_match.group(1)
        assert f"name: {skill_name}" in frontmatter
        assert "description:" in frontmatter
        assert "disable-model-invocation" not in frontmatter

        assert "이 스킬의 실제 지침" not in content, f"{skill_name}: 포인터 문구가 제거되어야 합니다."
        assert "send_telegram.py" not in content, f"{skill_name}: 텔레그램 발송이 제거되어야 합니다."
        assert "get_storage_dir.py" not in content, f"{skill_name}: STORAGE_DIR 로컬 쓰기가 제거되어야 합니다."

        for ref in required_refs:
            assert ref in content, f"{skill_name}: 필수 Drive/Docs 참조({ref})가 누락되었습니다."


def test_legacy_repo_investment_docs_and_split_templates_removed():
    """SSOT 충돌 방지를 위해 레포 내 이관 완료 문서 및 분리 템플릿 3종이 제거되었는지 검증합니다."""
    removed_paths = (
        ROOT_DIR / "docs" / "references",
        ROOT_DIR / "docs" / "theses",
        ROOT_DIR / "docs" / "audits",
        ROOT_DIR / "docs" / "reports" / "monthly",
        SKILLS_DIR / "asset-monthly-report" / "references" / "report-template.md",
        SKILLS_DIR / "stock-weekly-report" / "references" / "report-template.md",
        SKILLS_DIR / "asset-auditor" / "OUTPUT-TEMPLATES.md",
    )
    for path in removed_paths:
        assert not path.exists(), f"이관 완료 후 제거되어야 할 경로가 남아 있습니다: {path}"


def test_report_index_contains_master_index_and_folders():
    """docs/reports/README.md가 마스터 인덱스, 전체 Drive 폴더 ID 및 스킬 레포 유지 안내를 포함하는지 검증합니다."""
    assert REPORT_INDEX_PATH.exists()
    content = REPORT_INDEX_PATH.read_text(encoding="utf-8")

    assert MASTER_INDEX_DOC_ID in content
    assert ".agents/skills/" in content
    for folder_name, folder_id in GDRIVE_FOLDERS.items():
        assert folder_id in content, (
            f"리포트 인덱스에 {folder_name} 폴더 ID({folder_id})가 누락되었습니다."
        )


def test_adr_0003_exists_and_updates_adr_0001_0002():
    """ADR-0003이 존재하고 ADR-0001(부분 대체) 및 ADR-0002(대체) 상태가 올바른지 검증합니다."""
    adr_0003 = ADR_DIR / "0003-migrate-investment-docs-and-skills-to-google-drive-docs.md"
    adr_0001 = ADR_DIR / "0001-keep-skill-policies-in-markdown-and-local-batch-cli.md"
    adr_0002 = ADR_DIR / "0002-tiered-report-storage-and-gdrive-readonly-fallback.md"

    assert adr_0003.exists()
    assert "Accepted" in adr_0003.read_text(encoding="utf-8")
    assert "Partially Superseded by" in adr_0001.read_text(encoding="utf-8")
    assert "Superseded by" in adr_0002.read_text(encoding="utf-8")
