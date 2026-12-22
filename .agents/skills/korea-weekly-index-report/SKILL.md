---
name: korea-weekly-index-report
description: 국내(KOSPI/KOSDAQ) 주간 지수 현황 보고서 작성 스킬. Use when executing scheduled Korea weekly market report task or requested to generate Korea weekly briefing.
---

# 국내 시장 주간 지수 현황 보고서 작성 (Korea Weekly Index Report)

최근 1주일간의 국내 시장 일일 보고서를 요약하고 주간 지수 변동률(KOSPI, KOSDAQ)을 수집하여 주간 보고서를 Google Drive에 Google Docs로 생성하는 스킬입니다.

> [!IMPORTANT]
> **저장 및 조회 위치 (SSOT)**:
> - 일일 보고서 조회 폴더(`korea_market/daily`): `1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4` (https://drive.google.com/drive/folders/1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4)
> - 주간 보고서 저장 폴더(`korea_market/weekly`): `18yZtRC6BY4QDA8ccdw8aL5Uos8V2JyXz` (https://drive.google.com/drive/folders/18yZtRC6BY4QDA8ccdw8aL5Uos8V2JyXz)
> - 마스터 인덱스: `AssetManager_storage/00_AssetManager_Master_Index`

⚠️ **계획 모드 및 승인 생략**: 구현 계획서 작성 없이 즉시 워크플로우를 실행합니다.

---

## Workflows

### 1단계: 분석 대상 주간 범위 판정
- 오늘 요일 확인 후 최근 마감된 주간(일요일~토요일) 시작일/종료일 산출 (`YYYY-MM-DD`)
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 주간 시작일(일)과 종료일(토) 날짜 계산 완료

### 2단계: 일일 보고서 수집 및 파싱 (Google Drive 조회)
- `korea_market/daily` 폴더(`1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4`)에서 대상 주간 7일치 일일 보고서(`Korea_market_daily_report_YYYYMMDD`)를 조회합니다:
  ```powershell
  gdrive readonly ls 1Yh8VVcpvJtPTLcX3yaqRCylTDZJ7B_P4 --max 20
  ```
- **공존 조회 규칙**:
  - **신규 Google Docs**: `gdocs readonly read <DOC_ID>`로 내용을 읽습니다.
  - **과거 `.md` 파일**: `gdrive readonly download <FILE_ID> --out <임시경로>`로 내려받아 읽은 뒤 임시 파일을 삭제합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 대상 기간 내 존재하는 일일 보고서 내용 요약 완료

### 3단계: 주간 지수 변동 데이터 조회 & 계산
1. **지수 시계열 데이터 조회 (MCP 도구 호출)**:
   - `get_market_history` MCP 도구를 호출하여 대상 주간의 일별 시계열을 수집합니다.
   - 인자: `tickers="^KS11,^KQ11"`, `start_date="[시작일]"`, `end_date="[종료일]"`
2. **KOSPI/KOSDAQ 주간 변동률 계산 로직**:
   - 각 지수(`^KS11`, `^KQ11`)의 주간 첫 거래일 종가(시작가)와 마지막 거래일 종가(종료가)를 추출합니다:
     - 주간 변동폭 = `종료가 - 시작가`
     - 주간 등락률(%) = `((종료가 - 시작가) / 시작가) * 100`
     - 부호 표기 원칙: 상승 시 `+` 부호 필수 기재 (예: `+1.23%`, `+30.50pt`), 하락 시 `-` 부호
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `get_market_history` MCP 도구를 통해 KOSPI/KOSDAQ 주간 데이터 조회 완료
  - [ ] KOSPI/KOSDAQ 주간 변동률 계산 완료

### 4단계: Google Docs 주간 보고서 생성 및 저장
1. 임시 마크다운 파일(예: `scratch/Korea_market_weekly_report_YYYYMMDD.md`)에 주간 보고서를 작성합니다. (Google Docs 네이티브 표·리스트·이모지 활용 가능)
2. `gdocs mutate import-md`로 `korea_market/weekly` 폴더(`18yZtRC6BY4QDA8ccdw8aL5Uos8V2JyXz`)에 Google Docs를 직접 생성합니다:
   ```powershell
   gdocs mutate import-md "scratch/Korea_market_weekly_report_YYYYMMDD.md" --folder 18yZtRC6BY4QDA8ccdw8aL5Uos8V2JyXz --title "Korea_market_weekly_report_YYYYMMDD" --render-math=false
   ```
3. 생성 완료 후 임시 마크다운 파일을 삭제하고, 생성된 Google Docs 링크를 출력합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `korea_market/weekly` 폴더(`18yZtRC6BY4QDA8ccdw8aL5Uos8V2JyXz`)에 주간 Google Docs 저장 완료
  - [ ] 생성된 Google Docs URL 확인 완료
