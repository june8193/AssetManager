---
name: stock-weekly-report
description: 보유 중인 알파(성장) 주식·ETF의 주간 펀더멘털·실적·가설 점검 리포트를 종목별로 생성합니다. Use when executing scheduled weekly alpha stock monitoring or when requested to generate a weekly briefing for a specific ticker.
---

# 보유 알파 종목 주간 모니터링 (Stock Weekly Report)

주 1회(실행일 기준 직전 7일 범위) 현재 보유 중인 `'주식 > 알파(성장)'` 종목을 식별해 4대 섹션 기반의 개별 주간 리포트를 Google Drive에 Google Docs로 생성하는 스킬입니다.

> [!IMPORTANT]
> **저장 및 참조 위치 (SSOT)**:
> - 종목별 주간 리포트 루트(`reports/stocks`): `1O-__bd-z7xBD_KNtBlZlwAvNA21e812W` (https://drive.google.com/drive/folders/1O-__bd-z7xBD_KNtBlZlwAvNA21e812W)
> - 투자 가설 폴더(`theses`): `1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy` (https://drive.google.com/drive/folders/1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy)
> - 감사 저널(`audit_journal`): `1F9T67a7iHq-BIaMcHnAy3LAHYG1aNumGE3F3SLRwBUI` (https://docs.google.com/document/d/1F9T67a7iHq-BIaMcHnAy3LAHYG1aNumGE3F3SLRwBUI/edit)

즉시 1단계부터 워크플로우를 실행합니다.

## 1단계: 분석 기간 및 대상 종목 확정
1. **분석 기간 산정**: 특정 요일·시각을 가정하지 않고 실행일(`END_DATE`, `YYYY-MM-DD`) 기준 직전 7일(`START_DATE = END_DATE - 6일`)을 분석 범위로 확정합니다.
2. **대상 종목 필터링**:
   - **수동 단독 티커 지정 시**: 사용자가 특정 티커를 지정해 호출한 경우 해당 티커만 대상으로 확정합니다.
   - **정기/전체 실행 시**: `get_portfolio_status()` MCP 도구를 호출해 `major_category == "주식"`, `sub_category == "알파(성장)"`, `quantity > 0`인 현재 보유 종목만 추출합니다(`'코어(지수)'`, `'채권'`, `'현금'`, 미보유 `'관심종목'` 제외).
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `START_DATE`~`END_DATE`(직전 7일) 및 대상 종목 목록(`ticker`, `name`, `country`) 확정 완료

## 2단계: 대상 Google Drive 폴더 확인 및 종목별 데이터 수집
1. `reports/stocks` 폴더(`1O-__bd-z7xBD_KNtBlZlwAvNA21e812W`) 하위에서 `{TICKER}_*` 폴더를 `gdrive readonly ls 1O-__bd-z7xBD_KNtBlZlwAvNA21e812W --max 50`으로 확인합니다.
   - 기존 `{TICKER}_*` 폴더가 있으면 그 폴더 ID를 재사용하고, 없으면 `gdrive mutate mkdir "{TICKER}_{종목명}" --parent 1O-__bd-z7xBD_KNtBlZlwAvNA21e812W`로 생성합니다(폴더명 금지 문자 `\ / : * ? " < > |` 및 끝 마침표(`.`) 제거, 공백 `_` 치환).
2. 각 대상 종목마다 아래 세 가지 데이터를 수집합니다:
   - **주간 주가 흐름**: `get_stock_history(ticker=TICKER, start_date=START_DATE, end_date=END_DATE)` MCP 도구를 호출해 기간 내 첫 거래일·마지막 거래일 종가 및 주간 등락률을 산출합니다.
   - **실적 & 어닝 일정**: `uv run python scripts/query_stock_fundamentals.py --ticker {TICKER}`를 실행해 차기 실적발표 예정일과 최근 분기 핵심 재무(매출액, 영업이익, 순이익, FCF)를 조회합니다.
   - **주간 뉴스**:
     - 국내 종목: `uv run python scripts/query_news.py --query "{종목명}" --days 7 --sort date`
     - 미국 종목: `uv run python scripts/query_us_news.py --ticker {TICKER} --days 7`
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 대상 종목별 Google Drive 폴더 ID 확보 및 주가·실적·주간 뉴스 수집 완료

## 3단계: 투자 가설 및 감사 저널 읽기 전용 대조
1. `theses/` 폴더(`1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy`)에서 `{TICKER}_*` Google Doc을 `gdrive readonly ls 1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy`로 찾고 `gdocs readonly read <DOC_ID>`로 조회합니다(필요 시 `audit_journal` `1F9T67a7iHq-BIaMcHnAy3LAHYG1aNumGE3F3SLRwBUI` 함께 조회).
2. **가드레일 (읽기 전용 & 포지션 판정 배제)**:
   - `theses/` 가설 문서와 `audit_journal`은 **100% 읽기 전용**으로만 참조하며 본문·상태 수정을 수행하지 않습니다(가설 수립·갱신은 `asset-auditor` 전담).
   - 가설 문서가 없는 신규 알파 종목도 1~3번 섹션은 정상 작성하되, 4번 섹션은 아래 템플릿에 정의된 `'⚠️ 가설 미등록 종목'` 경고 양식으로 작성합니다.
   - 계좌 포지션 트리거 판정(평단가·미실현 수익률·보유 비중·비중 상한 등)을 배제하고 펀더멘털과 주가 흐름만 기재합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 대상 종목별 가설 문서 대조 또는 미등록 경고 분기 확정 완료

## 4단계: 종목별 주간 Google Docs 리포트 생성
1. 아래 출력 템플릿과 작성 기준을 확인합니다.
2. 각 대상 종목마다 임시 마크다운 파일(예: `scratch/{TICKER}_weekly_report_YYYYMMDD.md`)에 리포트를 작성한 뒤 `gdocs mutate import-md`로 해당 `{TICKER}_*` 폴더에 Google Docs를 생성합니다(`YYYYMMDD`는 `END_DATE` 기준):
   ```powershell
   gdocs mutate import-md "scratch/{TICKER}_weekly_report_YYYYMMDD.md" --folder <종목_폴더_ID> --title "{TICKER}_weekly_report_YYYYMMDD" --render-math=false
   ```
3. 생성 완료 후 임시 마크다운 파일을 삭제하고, 생성된 Google Docs 링크 목록을 출력합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 모든 대상 종목 주간 리포트 Google Docs 생성 및 URL 확인 완료

---

## 출력 템플릿 및 작성 기준

### 1. 서식 및 콘텐츠 불변식
- **레이아웃**: Google Docs 네이티브 표·이모지·불릿 리스트를 자유롭게 활용합니다.
- **포지션 트리거 배제**: 계좌 평단가 회복, 미실현 수익률, 보유 비중, 비중 상한 판정은 기재하지 않고 펀더멘털과 주가 흐름만 다룹니다.
- **등락률 부호**: 상승 시 `+` 부호, 하락 시 `-` 부호를 필수 표기합니다(예: `+3.42%`, `-1.15%`).
- **ETF 예외 처리**: `SOXQ` 등 ETF 종목의 2번 섹션(`📊 실적 & 어닝 일정 스냅샷`)은 기업 재무제표 대신 주요 편입 종목·섹터 어닝 및 섹터 펀더멘털 흐름으로 대체합니다.
- **시장 소음 제외 선언**: 3번 섹션(`📰 주간 핵심 기업·산업 동향`)에서 단순 주가 등락, 외인/기관 수급, 차트, 목표주가 변경 등 단기 소음만 있는 주간에는 억지로 기사를 요약하지 않고 `'당주 투자 가설에 영향을 주는 유의미한 펀더멘털 이슈 없음 (단기 시황·수급 소음 제외)'`으로 명시 선언합니다.
- **가설 점검 상태 표기**:
  - `🟢 가설 견고 유지`: 핵심 가설과 실적·사업 흐름이 부합하며 Exit 트리거 신호 없음
  - `🟡 주의 관찰`: 일시적 역풍 또는 단기 변수 발생으로 차기 실적·가설 재확인 필요
  - `🔴 가설 훼손 신호 — 점검 권고`: 사전 정의된 Exit 트리거 조건에 저촉되는 펀더멘털 변화 감지
  - `⚠️ 가설 미등록 종목 — 차기 자산 감사(asset-auditor)에서 독립적 가설 및 Exit 조건 수립 필요`: `theses/` 폴더에 해당 종목 가설 문서가 없는 경우

### 2. 표준 4대 섹션 템플릿
```markdown
# 📌 {종목명} ({TICKER}) 주간 모니터링 (YYYY-MM-DD ~ YYYY-MM-DD)
> 기준일: YYYY-MM-DD | 자산군: 주식 > 알파(성장)

### 📈 주간 주가 흐름
- **기간 종가**: {시작 종가} → {마감 종가} ({통화}, 주간 {+X.XX%})
- **주간 흐름 참고**: [거래일 기준 고점/저점 또는 특이 변동 1줄 요약]

### 📊 실적 & 어닝 일정 스냅샷
- **차기 실적발표 예정일**: [YYYY-MM-DD 또는 미정 안내]
- **최근 분기 핵심 실적**: [매출액·영업이익·순이익·FCF 요약 / ETF인 경우 주요 편입 종목 어닝 및 섹터 펀더멘털 흐름]

### 📰 주간 핵심 기업·산업 동향
- **[이슈 제목]**: [사업·기술·설비투자(CapEx)·경쟁 구도 중심 팩트 요약] ([출처](URL))
- *(유의미한 펀더멘털 이슈가 없는 주간에는 위 불릿 대신 아래 문구만 기재)*
- 당주 투자 가설에 영향을 주는 유의미한 펀더멘털 이슈 없음 (단기 시황·수급 소음 제외)

### 🧭 투자 가설(Thesis) & Exit 조건 점검
- **점검 판정**: 🟢 가설 견고 유지 (또는 🟡 주의 관찰 / 🔴 가설 훼손 신호 — 점검 권고 / ⚠️ 가설 미등록 종목 — 차기 자산 감사(asset-auditor)에서 독립적 가설 및 Exit 조건 수립 필요)
- **핵심 가설 대조**: [가설 문서의 Core Thesis 및 Exit 조건 기준 주간 팩트 대조 1~2줄 요약]
```
