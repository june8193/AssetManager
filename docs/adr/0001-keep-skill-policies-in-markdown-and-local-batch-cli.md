# ADR-0001: 스킬 정책·포맷의 마크다운 유지 및 서버 로컬 배치 CLI 유지

- **상태**: 부분 대체됨 (Partially Superseded by [ADR-0003](0003-migrate-investment-docs-and-skills-to-google-drive-docs.md), [ADR-0005](0005-migrate-report-skills-and-news-mcp.md): 뉴스·실적 로컬 CLI는 ADR-0005로 원격 MCP 이관 완료)
- **일자**: 2026-11-28

## 컨텍스트 (Context)

AssetManager의 에이전트 스킬(`asset-advisor`, `asset-auditor`, 정기 리포트 5종)이 포트폴리오 원장 및 시장 데이터 조회를 `assetmanager` 원격 MCP 서버 도구로 전환하면서, 레포지토리에 남아 있던 레거시 CLI 스크립트와 스킬 지침의 경계를 재정비할 필요가 생겼다.

이 과정에서 호출자가 없는 고아 CLI 4종(`query_asset`, `query_market`, `query_stock`, `resolve_url`)은 제거하기로 결정했으나, 다음 두 영역에 대해서는 Python/MCP 코드로 이관할지 현재 형태를 유지할지 명확한 아키텍처 기준이 요구되었다.

1. 투자 원칙 판정, VIX 리스크 해석, 리포트·저널 포맷 등 스킬 마크다운에 서술된 도메인 정책 및 표현 규칙
2. 여전히 스킬이 호출하는 로컬 실행 CLI 4종(`query_news.py`, `query_us_news.py`, `get_storage_dir.py`, `send_telegram.py`)

## 결정 (Decision)

1. **도메인 정책, 해석 규칙, 출력 포맷은 스킬/레퍼런스 마크다운에 유지한다.**
   - 투자 원칙(`7:3` 평시 목표 자산배분, `6:3:1` 주식 내 코어·알파·배당주 비중, S&P 500 MDD·VIX 기반 동적 리밸런싱, 최소 2주 매매 간격 등 `docs/references/investment-principles.md` 및 `asset-advisor`/`asset-auditor` 규칙)
   - VIX 4단계 리스크 등급 해석(안정/주의/경고/위기) 및 시장 심리 진단 기준
   - 정기 리포트 템플릿(모바일 텔레그램 표 서식 금지 규칙 포함) 및 `docs/audits/journal.md` 표 포맷

2. **서버 PC 로컬 배치 I/O 유틸리티 4종은 `scripts/` CLI로 유지한다.**
   - `scripts/get_storage_dir.py` (로컬/Google Drive 저장 경로 해석)
   - `scripts/send_telegram.py` (로컬에 생성된 마크다운 보고서 파일을 읽어 텔레그램으로 발송)
   - `scripts/query_news.py` (네이버 뉴스 API 기반 국내 시황 뉴스 수집)
   - `scripts/query_us_news.py` (yfinance 기반 미국 시황 뉴스 수집)

## 근거 및 트레이드오프 (Rationale & Trade-offs)

- **유연성과 변경 비용**: 투자 원칙의 세부 수치, VIX 해석 뉘앙스, 보고서 문체는 시장 환경과 사용자 취향에 따라 수시로 조정된다. 이를 Python 모듈이나 MCP 스키마에 하드코딩하면 배포·테스트·스키마 변경 비용이 증가하고, LLM 에이전트가 맥락에 맞게 문장을 조율하는 강점이 저하된다.
- **책임 경계 분리**: `assetmanager` 원격 MCP 서버는 포트폴리오 원장 DB, 시세 캐시, 성과·리스크 지표(`get_benchmark_attribution` 등)를 제공하는 **원격 데이터 진실 공급원**이다. 반면 `scripts/`의 로컬 배치 CLI 4종은 에이전트가 실행되는 서버 PC의 로컬 파일시스템 경로(`STORAGE_DIR`), 로컬 배치 환경의 외부 뉴스 스크래핑, 텔레그램 발송 I/O를 담당하므로 MCP 서버로 승격할 실익이 없다.
- **트레이드오프 수용**: 마크다운 기반 정책은 정적 타입 검증을 받지 않지만, 대신 가독성과 수정 민첩성을 확보한다. 단, `send_telegram.py` 호출 시 PowerShell 줄바꿈·특수문자 이스케이프 깨짐을 막기 위해 마크다운 전문 문자열 대신 생성된 파일 경로를 인자로 전달하는 규칙으로 안전성을 보완한다. 또한 `asset-monthly-report`의 종목별 기여도처럼 원장 기반 정량 산출이 이미 MCP(`get_benchmark_attribution`)로 구현된 경우에는 수동 근사 계산을 두지 않고 MCP 도구를 직접 사용한다.

## 결과 (Consequences)

- 향후 아키텍처 리뷰나 리팩토링 시 위 두 영역(투자 원칙·VIX 해석·리포트 포맷의 코드화, 로컬 배치 CLI 4종의 MCP 전환)은 의도적 제외(Out of Scope) 대상으로 취급한다.
- 유지되는 로컬 배치 CLI 4종의 동작은 `tests/test_report_scripts.py`에서 단위 테스트로 계속 검증한다.
