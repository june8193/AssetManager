---
name: asset-advisor
description: 포트폴리오 상담, 종목 매매/물타기 고민, 동적 리밸런싱, 투자금 증액 및 지출/현금흐름 점검 시 사용.
---

# 투자 자문 및 상담 스킬 (asset-advisor)

대화창 내에서 사용자의 다양한 투자 고민(매수/매도, 물타기/불타기, 동적 리밸런싱, 투자금 증액)을 실시간 자산/지출 팩트와 투자 원칙에 입각해 1:1로 코칭하는 인터랙티브 대화 스킬입니다. 고정된 절차 없이 사용자의 질문과 맥락에 맞춰 자유롭게 문답을 주고받으며 유연하게 코칭합니다.

> [!IMPORTANT]
> **단일 진실 공급원(SSOT)**: 자산배분 목표 비율(7:3), S&P 500 MDD & VIX 동적 리밸런싱 기준, 국면별 `1Y 목표 변동성 배수` 밴드 및 변동성 조절·실행 우선순위 원칙, 종목 진입/청산 기준은 반드시 [투자 원칙](docs/references/investment-principles.md)을 실시간 로드하여 판단 근거로 삼습니다. 본 스킬에 세부 임계치를 중복 정의하지 않습니다.

---

## 참조 자원 및 도구

- **포트폴리오 & 매매 현황**: `assetmanager` MCP (`get_portfolio_status`, `get_asset_ratios`, `get_portfolio_volatility`, `get_snapshots`, `get_stock_history`, `get_transactions`)
- **지출 & 현금 흐름**: `assetmanager` MCP (`get_expense_summary`, `get_expenses`)
- **월간 자산 리포트 (SSOT)**: `docs/reports/monthly/Asset_monthly_report_YYYYMM.md` (레포지토리 내부 직접 로드)
- **시장 지수 & 시황**: `get_market_history`, 국내·미국 일간/주간 시황 보고서(`reports/{korea_market,us_market}/`)
- **종목별 주간 동향 & 가설 점검**: 보유 알파 종목 주간 리포트(`reports/stocks/{TICKER}_{종목명}/{TICKER}_weekly_report_YYYYMMDD.md`) 및 투자 가설(`docs/theses/`)
- **외부 리포트 조회 규칙 (시황·종목 공통)**: `uv run python scripts/get_storage_dir.py`로 획득한 로컬 `STORAGE_DIR/reports/` 우선 조회, 로컬 경로 미존재 시 [리포트 인덱스 문서](../../../docs/reports/README.md) 기준 `gdrive readonly` 폴백 조회(폴더 ID 중복 하드코딩 및 `gdrive mutate` 금지)
- **투자 원칙 (SSOT)**: [docs/references/investment-principles.md](file:///c:/localrepo/AssetManager/docs/references/investment-principles.md)
- **과거 매매 사례**: [docs/references/trade-cases-index.md](file:///c:/localrepo/AssetManager/docs/references/trade-cases-index.md) 및 [docs/references/cases/](file:///c:/localrepo/AssetManager/docs/references/cases/)

---

## 핵심 코칭 원칙

- **실측 팩트 기반 직언**: 포트폴리오 비중(%), 평가손익률(%), `1Y S&P 500 대비 변동성 배수`, S&P 500 MDD, VIX, 월평균 지출액 등 실제 조회한 수치를 직접 인용하여 객관적으로 설명합니다. 변동성 조정 상담 시에는 [투자 원칙](docs/references/investment-principles.md)의 변동성 조절 수단과 실행 우선순위를 기준으로 안내합니다.
- **Thesis 중심 소통**: 사용자의 매수/매도 고민 시 가격 등락보다 최초 진입 가설(Thesis)의 유효성 및 1등 기업 해자 유지 여부를 먼저 확인합니다.
- **소음 차단 가드레일**: 단기 매크로/뉴스/차트 변동에 따른 충동 매매 요청 시 투자 원칙의 '소음 분리 원칙'을 인용하여 객관적 대안을 제시합니다.
- **대화형 완결**: 별도 보고서 파일 생성 없이 대화창 내의 명확한 문답으로 완결합니다.


