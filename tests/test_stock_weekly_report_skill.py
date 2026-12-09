# -*- coding: utf-8 -*-
"""보유 알파 종목 주간 모니터링 스킬 및 리포트 인덱스 문서 계약 검증 테스트입니다."""

from pathlib import Path
import re


ROOT_DIR = Path(__file__).resolve().parent.parent
SKILL_PATH = ROOT_DIR / ".agents" / "skills" / "stock-weekly-report" / "SKILL.md"
TEMPLATE_PATH = (
    ROOT_DIR
    / ".agents"
    / "skills"
    / "stock-weekly-report"
    / "references"
    / "report-template.md"
)
REPORT_INDEX_PATH = ROOT_DIR / "docs" / "reports" / "README.md"


def test_stock_weekly_report_skill_exists_and_has_valid_frontmatter():
    """stock-weekly-report SKILL.md 파일이 존재하고 올바른 YAML 프론트매터를 가지는지 검증합니다."""
    assert SKILL_PATH.exists(), f"스킬 파일이 존재하지 않습니다: {SKILL_PATH}"
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert content.startswith("---\n"), "YAML 프론트매터로 시작해야 합니다."
    frontmatter_match = re.match(r"^---\n(.*?)\n---\n", content, flags=re.DOTALL)
    assert frontmatter_match, "유효한 YAML 프론트매터 블록이 있어야 합니다."

    frontmatter = frontmatter_match.group(1)
    assert "name: stock-weekly-report" in frontmatter
    assert "description:" in frontmatter
    assert "disable-model-invocation" not in frontmatter


def test_stock_weekly_report_skill_has_no_hardcoded_schedule_and_supports_single_ticker():
    """스킬 문서에 특정 실행 요일·시각 하드코딩이 없고 직전 7일 및 단독 티커 지정을 지원하는지 검증합니다."""
    content = SKILL_PATH.read_text(encoding="utf-8")

    # 요일·시각 하드코딩 금지
    forbidden_schedule_patterns = [
        r"매주\s*[월화수목금토일]요일",
        r"\b(0?\d|1\d|2[0-3]):[0-5]\d\b",
        r"오전\s*\d+시",
        r"오후\s*\d+시",
    ]
    for pattern in forbidden_schedule_patterns:
        assert not re.search(pattern, content), f"특정 요일/시각 하드코딩이 감지되었습니다: {pattern}"

    assert "주 1회" in content
    assert "직전 7일" in content
    assert "특정 티커" in content or "단독" in content


def test_stock_weekly_report_skill_filtering_and_no_position_triggers():
    """알파(성장) 보유 종목 필터링 및 평단가·수익률·비중 판정 배제 규칙을 검증합니다."""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "get_portfolio_status" in content
    assert "주식" in content
    assert "알파(성장)" in content
    assert "quantity" in content

    # 제외 대상 명시
    for excluded in ("코어(지수)", "채권", "현금", "관심종목"):
        assert excluded in content

    # 포지션 트리거 판정 배제 및 긍정 목표 행동 명시
    assert "포지션 트리거" in content
    assert "펀더멘털과 주가 흐름만" in content

    # 상세 금지 항목 정본은 템플릿(SSOT)에 위치
    template_content = TEMPLATE_PATH.read_text(encoding="utf-8")
    for position_term in ("평단가", "미실현 수익률", "비중 상한"):
        assert position_term in template_content


def test_stock_weekly_report_skill_storage_cli_and_readonly_guardrails():
    """저장 경로, 배치 CLI 호출, 텔레그램 발송, 가설 읽기 전용 및 미등록 종목 경고를 검증합니다."""
    content = SKILL_PATH.read_text(encoding="utf-8")

    assert "scripts/get_storage_dir.py" in content
    assert "reports/stocks/{TICKER}_{종목명}/{TICKER}_weekly_report_YYYYMMDD.md" in content
    assert "{TICKER}_*" in content
    assert "scripts/query_news.py" in content
    assert "--days 7" in content
    assert "scripts/query_us_news.py" in content
    assert "scripts/query_stock_fundamentals.py" in content
    assert "scripts/send_telegram.py" in content

    # 가설 및 감사 저널 읽기 전용 가드레일
    assert "docs/theses/" in content
    assert "docs/audits/journal.md" in content
    assert "읽기 전용" in content
    assert "⚠️ 가설 미등록 종목" in content


def test_stock_weekly_report_template_contract():
    """출력 템플릿에 표 서식 금지, 4대 섹션, 소음 선언, ETF 예외, 가설 상태 판정이 포함되는지 검증합니다."""
    assert TEMPLATE_PATH.exists(), f"템플릿 파일이 존재하지 않습니다: {TEMPLATE_PATH}"
    content = TEMPLATE_PATH.read_text(encoding="utf-8")

    # 마크다운 표(Table) 서식 금지: 실제 파이프 테이블 구분선(| :--- | 등)이 없어야 함
    assert not re.search(r"^\s*\|[\s:-]+\|", content, flags=re.MULTILINE), (
        "템플릿에 마크다운 표 서식이 포함되어서는 안 됩니다."
    )

    # 4대 섹션 헤더 및 핵심 문구 확인
    for required in (
        "📈 주간 주가 흐름",
        "📊 실적 & 어닝 일정 스냅샷",
        "📰 주간 핵심 기업·산업 동향",
        "🧭 투자 가설(Thesis) & Exit 조건 점검",
        "유의미한 펀더멘털 이슈 없음",
        "ETF",
        "🟢 가설 견고 유지",
        "🟡 주의 관찰",
        "🔴 가설 훼손 신호 — 점검 권고",
        "⚠️ 가설 미등록 종목",
    ):
        assert required in content, f"템플릿에 필수 항목이 누락되었습니다: {required}"


def test_report_index_includes_stocks_tier_and_readonly_fallback():
    """단일 리포트 인덱스(docs/reports/README.md)에 stocks 계층과 읽기 전용 폴백이 문서화되었는지 검증합니다."""
    assert REPORT_INDEX_PATH.exists()
    content = REPORT_INDEX_PATH.read_text(encoding="utf-8")

    assert "reports/stocks/{TICKER}_{종목명}/" in content
    assert "{TICKER}_weekly_report_YYYYMMDD.md" in content
    assert "1KnP1YfifySxvTQ4b4qindeElUU_jzbsD" in content
    assert "gdrive readonly" in content
    assert "gdrive mutate" in content
    assert "_weekly_report_" in content
