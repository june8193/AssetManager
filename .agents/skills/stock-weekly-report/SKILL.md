---
name: stock-weekly-report
description: 보유 중인 알파(성장) 주식·ETF의 주간 펀더멘털·실적·가설 점검 리포트를 종목별로 생성하고 텔레그램으로 발송합니다. Use when executing scheduled weekly alpha stock monitoring or when requested to generate a weekly briefing for a specific ticker.
---

# 보유 알파 종목 주간 모니터링 (Stock Weekly Report)

주 1회(실행일 기준 직전 7일 범위) 현재 보유 중인 `'주식 > 알파(성장)'` 종목을 식별해 4대 섹션 기반의 개별 주간 마크다운 리포트를 외부 스토리지에 생성하고 종목별로 텔레그램 발송합니다.

즉시 1단계부터 워크플로우를 실행합니다.

## 1단계: 분석 기간 및 대상 종목 확정
1. **분석 기간 산정**: 특정 요일·시각을 가정하지 않고 실행일(`END_DATE`, `YYYY-MM-DD`) 기준 직전 7일(`START_DATE = END_DATE - 6일`)을 분석 범위로 확정합니다.
2. **대상 종목 필터링**:
   - **수동 단독 티커 지정 시**: 사용자가 특정 티커를 지정해 호출한 경우 해당 티커만 대상으로 확정합니다.
   - **정기/전체 실행 시**: `get_portfolio_status()` MCP 도구를 호출해 `major_category == "주식"`, `sub_category == "알파(성장)"`, `quantity > 0`인 현재 보유 종목만 추출합니다(`'코어(지수)'`, `'채권'`, `'현금'`, 미보유 `'관심종목'` 제외).
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `START_DATE`~`END_DATE`(직전 7일) 및 대상 종목 목록(`ticker`, `name`, `country`) 확정 완료

## 2단계: 저장소 경로 및 종목별 데이터 수집
1. `uv run python scripts/get_storage_dir.py`를 실행해 `STORAGE_DIR`을 획득하고, `<STORAGE_DIR>/reports/stocks/{TICKER}_{종목명}` 디렉터리 존재를 보장합니다(기존 `{TICKER}_*` 폴더가 있으면 우선 재사용하고, 신규 생성 시 `name`에서 파일시스템 금지 문자 `\ / : * ? " < > |` 및 끝 마침표(`.`)를 제거하고 공백은 `_`로 치환).
2. 각 대상 종목마다 아래 세 가지 데이터를 수집합니다:
   - **주간 주가 흐름**: `get_stock_history(ticker=TICKER, start_date=START_DATE, end_date=END_DATE)` MCP 도구를 호출해 기간 내 첫 거래일·마지막 거래일 종가 및 주간 등락률을 산출합니다.
   - **실적 & 어닝 일정**: `uv run python scripts/query_stock_fundamentals.py --ticker {TICKER}`를 실행해 차기 실적발표 예정일과 최근 분기 핵심 재무(매출액, 영업이익, 순이익, FCF)를 조회합니다.
   - **주간 뉴스**:
     - 국내 종목: `uv run python scripts/query_news.py --query "{종목명}" --days 7 --sort date`
     - 미국 종목: `uv run python scripts/query_us_news.py --ticker {TICKER} --days 7`
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `STORAGE_DIR` 확인 및 대상 종목별 주가·실적·주간 뉴스 수집 완료

## 3단계: 투자 가설 및 감사 저널 읽기 전용 대조
1. `docs/theses/{TICKER}_*.md` (및 필요 시 `docs/theses/README.md`, `docs/audits/journal.md`)를 조회해 핵심 가설(Core Thesis)과 Exit 트리거 조건을 확인합니다.
2. **가드레일 (읽기 전용 & 포지션 판정 배제)**:
   - `docs/theses/`와 `docs/audits/journal.md`는 **100% 읽기 전용**으로만 참조하며 본문·상태 수정이나 Git 커밋을 수행하지 않습니다(가설 수립·갱신은 `asset-auditor` 전담).
   - 가설 문서가 없는 신규 알파 종목도 1~3번 섹션은 정상 작성하되, 4번 섹션은 `report-template.md`에 정의된 `'⚠️ 가설 미등록 종목'` 경고 양식으로 작성합니다.
   - 계좌 포지션 트리거 판정(평단가·수익률·비중 등)을 배제하고 펀더멘털과 주가 흐름만 기재합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 대상 종목별 가설 문서 대조 또는 미등록 경고 분기 확정 완료

## 4단계: 종목별 주간 리포트 생성 및 텔레그램 발송
1. 작성 전 [report-template.md](references/report-template.md)를 읽어 4대 섹션 구조, ETF 예외 처리, 시장 소음 제외 선언, 표 서식 금지 규칙을 확인합니다.
2. 각 대상 종목마다 `<STORAGE_DIR>/reports/stocks/{TICKER}_{종목명}/{TICKER}_weekly_report_YYYYMMDD.md` 경로에 개별 마크다운 파일을 저장합니다(`YYYYMMDD`는 `END_DATE` 기준).
3. 저장한 파일 경로를 첫 번째 인자로 전달해 종목별로 텔레그램 발송을 실행하고 성공 로그를 확인합니다:
   ```powershell
   uv run python scripts/send_telegram.py "<STORAGE_DIR>/reports/stocks/{TICKER}_{종목명}/{TICKER}_weekly_report_YYYYMMDD.md"
   ```
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 모든 대상 종목 리포트 파일 저장 및 `send_telegram.py` 성공 로그 확인 완료
