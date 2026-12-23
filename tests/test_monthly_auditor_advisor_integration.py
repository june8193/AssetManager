# -*- coding: utf-8 -*-
"""스킬 글로벌 이관, ADR 상태 및 Google Drive / Google Docs 인덱스 정합성 검증 테스트입니다."""

from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT_DIR / ".agents" / "skills"
SCRIPTS_DIR = ROOT_DIR / "scripts"
REPORT_INDEX_PATH = ROOT_DIR / "docs" / "reports" / "README.md"
ADR_DIR = ROOT_DIR / "docs" / "adr"

MASTER_INDEX_DOC_ID = "1GBz-_UIYBVzP6-Du22zF4fXKVr6IQFGxuU42JN_bMyc"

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

MIGRATED_SKILLS = (
    "korea-daily-index-report",
    "korea-weekly-index-report",
    "us-daily-index-report",
    "us-weekly-index-report",
    "stock-weekly-report",
    "asset-monthly-report",
    "asset-advisor",
    "asset-auditor",
)

RETIRED_CLI_SCRIPTS = (
    "query_news.py",
    "query_us_news.py",
    "query_stock_fundamentals.py",
    "article_extractor.py",
)


def test_only_release_skill_remains_in_repo():
    """이관 완료된 자산·리포트 스킬 8종이 제거되고 release-assetmanager만 로컬에 유지되는지 검증합니다."""
    skill_dirs = {p.name for p in SKILLS_DIR.iterdir() if p.is_dir()}
    assert skill_dirs == {"release-assetmanager"}, (
        f".agents/skills/에는 release-assetmanager만 남아야 합니다: {sorted(skill_dirs)}"
    )
    assert (SKILLS_DIR / "release-assetmanager" / "SKILL.md").exists()

    for skill_name in MIGRATED_SKILLS:
        assert not (SKILLS_DIR / skill_name).exists(), (
            f"글로벌 플러그인으로 이관된 스킬이 로컬에 남아 있습니다: {skill_name}"
        )


def test_legacy_repo_investment_docs_and_retired_clis_removed():
    """SSOT 충돌 방지를 위해 레포 내 이관 완료 문서 및 제거된 레거시 CLI 4종이 없는지 검증합니다."""
    removed_paths = [
        ROOT_DIR / "docs" / "references",
        ROOT_DIR / "docs" / "theses",
        ROOT_DIR / "docs" / "audits",
        ROOT_DIR / "docs" / "reports" / "monthly",
        *(SCRIPTS_DIR / script for script in RETIRED_CLI_SCRIPTS),
    ]
    for path in removed_paths:
        assert not path.exists(), f"제거되어야 할 경로가 남아 있습니다: {path}"


def test_report_index_contains_master_index_folders_and_global_plugin_notice():
    """docs/reports/README.md가 마스터 인덱스, 전체 Drive 폴더 ID 및 8종 스킬 글로벌 플러그인 관리를 안내하는지 검증합니다."""
    assert REPORT_INDEX_PATH.exists()
    content = REPORT_INDEX_PATH.read_text(encoding="utf-8")

    assert MASTER_INDEX_DOC_ID in content
    assert "jun-agy-plugins/plugins/asset-manager/skills/" in content
    assert "0005-migrate-report-skills-and-news-mcp.md" in content
    for skill_name in MIGRATED_SKILLS:
        assert skill_name in content, f"리포트 인덱스에 스킬명({skill_name})이 누락되었습니다."
    for script_name in RETIRED_CLI_SCRIPTS:
        assert script_name not in content, (
            f"리포트 인덱스에 제거된 레거시 CLI({script_name}) 참조가 남아 있습니다."
        )
    for folder_name, folder_id in GDRIVE_FOLDERS.items():
        assert folder_id in content, (
            f"리포트 인덱스에 {folder_name} 폴더 ID({folder_id})가 누락되었습니다."
        )


def test_adr_0005_exists_and_updates_adr_0001_to_0004():
    """ADR-0005가 존재하고 ADR-0001~0004 상태가 올바른지 검증합니다."""
    adr_0005 = ADR_DIR / "0005-migrate-report-skills-and-news-mcp.md"
    adr_0004 = ADR_DIR / "0004-migrate-interactive-skills-to-jun-agy-plugins.md"
    adr_0003 = ADR_DIR / "0003-migrate-investment-docs-and-skills-to-google-drive-docs.md"
    adr_0002 = ADR_DIR / "0002-tiered-report-storage-and-gdrive-readonly-fallback.md"
    adr_0001 = ADR_DIR / "0001-keep-skill-policies-in-markdown-and-local-batch-cli.md"

    assert adr_0005.exists()
    adr_0005_text = adr_0005.read_text(encoding="utf-8")
    assert "Accepted" in adr_0005_text
    assert "search_kr_news" in adr_0005_text
    assert "search_us_news" in adr_0005_text
    assert "get_stock_fundamentals" in adr_0005_text

    adr_0004_text = adr_0004.read_text(encoding="utf-8")
    assert "Superseded by" in adr_0004_text
    assert "0005-migrate-report-skills-and-news-mcp.md" in adr_0004_text

    assert "Partially Superseded by" in adr_0003.read_text(encoding="utf-8")
    assert "Superseded by" in adr_0002.read_text(encoding="utf-8")

    adr_0001_text = adr_0001.read_text(encoding="utf-8")
    assert "Partially Superseded by" in adr_0001_text
    assert "0005-migrate-report-skills-and-news-mcp.md" in adr_0001_text
