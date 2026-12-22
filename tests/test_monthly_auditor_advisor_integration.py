# -*- coding: utf-8 -*-
"""Google Drive / Google Docs 이관 후 스킬 포인터, 인덱스, ADR 정합성 검증 테스트입니다."""

from pathlib import Path
import re


ROOT_DIR = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT_DIR / ".agents" / "skills"
REPORT_INDEX_PATH = ROOT_DIR / "docs" / "reports" / "README.md"
ADR_DIR = ROOT_DIR / "docs" / "adr"

MASTER_INDEX_DOC_ID = "1GBz-_UIYBVzP6-Du22zF4fXKVr6IQFGxuU42JN_bMyc"

MIGRATED_SKILLS = {
    "korea-daily-index-report": "1ijEJ_4-6heJyFmbGT50CWfpu-XhwPxi11LLJW-iyeY0",
    "korea-weekly-index-report": "1k6mckOuK-3Id5D1HbP0ox1ytjGCZT3B8C3qZzePnJJk",
    "us-daily-index-report": "1_nkOrOOLkIm4rNfHI0Ip6CZwPajBm1Iuy9c1oR8VOQg",
    "us-weekly-index-report": "1BtgB1rGDjnf_FKxM4aTkbMuqSXzMENumWk3739UtmIw",
    "stock-weekly-report": "1DwwCByPyfkz2h08THlvOFvnglWLUdmDyVHHZUckBSEE",
    "asset-monthly-report": "1MAcJFMqRAKWho0e5lem4rTN9HaYRSkffWWpRFmpqSyw",
    "asset-advisor": "1qZINd64WfrKKR4wDpYfumLFaWixCtpiio60l33XD8c8",
    "asset-auditor": "13Zle5OM1ykHI4RXwytOEI6xxRVuvC7s0BNDebH9hqCk",
}

GDRIVE_FOLDERS = {
    "AssetManager_storage": "1tOuca2Fta2TEqUI4c7TA7Pv6MlwoCxOg",
    "principles": "1l4_vthE4uIH7rzTGByakQ_mg1B_By89d",
    "theses": "1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy",
    "audits": "1i-2T93vXgj3yi2cy154TumAryBoGpBsf",
    "audits/reports": "1FLsfuoJQP2BfHFZHCD7utgCdfjw3Dmdp",
    "skills": "1V-5nCBIIsqI-WtWPDq4tGSEwnYX1Ydaz",
    "reports": "1KnP1YfifySxvTQ4b4qindeElUU_jzbsD",
    "reports/asset_monthly": "1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f",
    "reports/stocks": "1O-__bd-z7xBD_KNtBlZlwAvNA21e812W",
    "reports/korea_market": "14sO8eTG7gsXmxmxYewh83-bXelh02h38",
    "reports/us_market": "1aY2l727Phih_sPuS6_i2aHfRm4xojOVL",
}


def test_migrated_skills_are_gdocs_pointers_with_valid_frontmatter():
    """이관된 8종 스킬의 SKILL.md가 유효한 YAML 프론트매터와 Google Docs 포인터를 포함하는지 검증합니다."""
    for skill_name, doc_id in MIGRATED_SKILLS.items():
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

        assert doc_id in content, f"{skill_name}: Google Doc ID({doc_id})가 누락되었습니다."
        assert f"https://docs.google.com/document/d/{doc_id}/edit" in content
        assert MASTER_INDEX_DOC_ID in content
        assert f"gdocs readonly read {doc_id}" in content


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


def test_report_index_contains_master_index_folders_and_skills():
    """docs/reports/README.md가 마스터 인덱스, 전체 Drive 폴더 ID 및 스킬 8종 ID를 포함하는지 검증합니다."""
    assert REPORT_INDEX_PATH.exists()
    content = REPORT_INDEX_PATH.read_text(encoding="utf-8")

    assert MASTER_INDEX_DOC_ID in content
    for folder_name, folder_id in GDRIVE_FOLDERS.items():
        assert folder_id in content, (
            f"리포트 인덱스에 {folder_name} 폴더 ID({folder_id})가 누락되었습니다."
        )
    for skill_name, doc_id in MIGRATED_SKILLS.items():
        assert skill_name in content and doc_id in content, (
            f"리포트 인덱스에 스킬 {skill_name}({doc_id})가 누락되었습니다."
        )


def test_adr_0003_exists_and_supersedes_adr_0001_0002():
    """ADR-0003이 존재하고 ADR-0001/0002가 Superseded 상태인지 검증합니다."""
    adr_0003 = ADR_DIR / "0003-migrate-investment-docs-and-skills-to-google-drive-docs.md"
    adr_0001 = ADR_DIR / "0001-keep-skill-policies-in-markdown-and-local-batch-cli.md"
    adr_0002 = ADR_DIR / "0002-tiered-report-storage-and-gdrive-readonly-fallback.md"

    assert adr_0003.exists()
    assert "Accepted" in adr_0003.read_text(encoding="utf-8")
    assert "Superseded by" in adr_0001.read_text(encoding="utf-8")
    assert "Superseded by" in adr_0002.read_text(encoding="utf-8")
