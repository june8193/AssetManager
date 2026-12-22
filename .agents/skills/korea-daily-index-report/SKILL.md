---
name: korea-daily-index-report
description: 국내(KOSPI/KOSDAQ) 일일 지수 마감 보고서 작성 스킬. Use when executing scheduled Korea daily market report task or requested to generate Korea daily briefing.
---

# 국내 시장 일일 지수 현황 보고서 작성 (Korea Daily Index Report)

국내 시장(KOSPI, KOSDAQ)의 지수 및 핵심 뉴스 데이터를 수집하여 일일 보고서를 생성하고 Google Drive에 Google Docs로 저장하는 스킬입니다.

> [!IMPORTANT]
> **저장 위치 (SSOT)**:
> - 대상 폴더(`korea_market/daily`): `1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4` (https://drive.google.com/drive/folders/1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4)
> - 마스터 인덱스: `AssetManager_storage/00_AssetManager_Master_Index`

⚠️ **계획 모드 및 승인 생략**: 구현 계획서 작성 없이 즉시 워크플로우를 실행합니다.

---

## Workflows

### 0단계: 주말 및 휴장일 여부 확인 (Pre-check)
- `check_market_holiday` MCP 도구 호출:
  - 인자: `country="KR"` (특정 일자 조회 필요 시 `date="YYYY-MM-DD"`, 생략 시 오늘)
  - 반환값의 `is_holiday` 및 `description` 확인
- `is_holiday == True`인 경우: 지수/뉴스 수집을 건너뛰고 간이 휴장일 안내 보고서 작성 후 2단계로 이동.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 휴장일 여부 판정이 정상 완료되었는가?

### 1단계: 지수 데이터 및 뉴스 수집
- 평일(`is_holiday == False`):
  1. **지수 데이터 수집 (MCP 단일 호출)**:
     - `get_market_history` MCP 도구를 단일 호출하여 최근 5일간(주말/휴장일 고려)의 일별 시계열을 수집합니다.
     - 인자: `tickers="^KS11,^KQ11"`, `start_date="YYYY-MM-DD"`(조회일 기준 5~7일 전)
  2. **마감 수치 및 등락률 계산 로직**:
     - 각 티커(`^KS11`, `^KQ11`)별 시계열 데이터에서 날짜순으로 정렬된 가장 최근 2개 거래일 종가를 추출합니다:
       - 전 거래일 종가: `C_prev`
       - 당일(최근 거래일) 종가: `C_today`
     - 변동폭 및 등락률 계산:
       - 변동폭(Change) = `C_today - C_prev`
       - 등락률(%) = `((C_today - C_prev) / C_prev) * 100`
     - 부호 표기 원칙:
       - 상승 시 `+` 부호 필수 기재 (예: `+1.23%`, `+30.50pt`)
       - 하락 시 `-` 부호 기재 (예: `-0.45%`, `-12.30pt`)
       - 보합 시 `0.00%`, `0.00pt`
  3. **뉴스 수집 (기사 원문 포함)**: CLI 스크립트 실행 (최소 2회, 최대 4회)
     - `uv run python scripts/query_news.py --query "코스피 마감" --date "YYYY-MM-DD"`
     - `uv run python scripts/query_news.py --query "코스닥 마감" --date "YYYY-MM-DD"`
     - (선택/보조) `uv run python scripts/query_news.py --query "국내 증시 마감" --date "YYYY-MM-DD"`
     - 각 스크립트가 출력하는 **기사 원문 본문(`- 원문: ...`)**을 읽고 핵심 시황·등락 배경을 요약합니다 (원문 추출 실패 시 `요약` 스니펫 활용).
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `get_market_history` MCP 도구를 통해 코스피/코스닥 최근 2거래일 종가 및 변동률 계산이 완료되었는가?
  - [ ] 뉴스 2건 이상의 링크/제목이 확보되었는가?

### 2단계: Google Docs 보고서 생성 및 저장
1. 임시 마크다운 파일(예: `scratch/Korea_market_daily_report_YYYYMMDD.md`)에 보고서 초안을 작성합니다.
   - 서식 규칙: 지수 등락률은 상승 시 `+` 표기(예: `+1.23%`). Google Docs 네이티브 표(Table)·리스트·이모지를 자유롭게 활용해 가독성 높게 작성합니다.
2. `gdocs mutate import-md`로 대상 폴더에 Google Docs를 직접 생성합니다:
   ```powershell
   gdocs mutate import-md "scratch/Korea_market_daily_report_YYYYMMDD.md" --folder 1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4 --title "Korea_market_daily_report_YYYYMMDD" --render-math=false
   ```
3. 생성 완료 후 임시 마크다운 파일을 삭제하고, 생성된 Google Docs 링크를 출력합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `korea_market/daily` 폴더(`1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4`)에 `Korea_market_daily_report_YYYYMMDD` Google Docs 생성이 완료되었는가?
  - [ ] 생성된 Google Docs URL이 확인되었는가?
