---
name: us-weekly-index-report
description: 미국(S&P500/NASDAQ/DOW/VIX) 주간 지수 현황 보고서 작성 스킬. Use when executing scheduled US weekly market report task or requested to generate US weekly briefing.
---

# 미국 시장 주간 지수 현황 보고서 작성 (US Weekly Index Report)

최근 1주일간의 미국 시장 일일 보고서를 요약하고 미국 3대 주가지수(S&P 500, NASDAQ, DOW JONES) 및 CBOE 변동성 지수(VIX) 주간 변동 데이터를 수집·분석하여, VIX 4단계 리스크 기준 및 주간 변동 범위(High-Low) 기반의 주간 보고서를 Google Drive에 Google Docs로 생성하는 스킬입니다.

> [!IMPORTANT]
> **저장 및 조회 위치 (SSOT)**:
> - 일일 보고서 조회 폴더(`us_market/daily`): `1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24` (https://drive.google.com/drive/folders/1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24)
> - 주간 보고서 저장 폴더(`us_market/weekly`): `1BDgHxsJXNhGTpXntWL3mNmOkmnNbKatg` (https://drive.google.com/drive/folders/1BDgHxsJXNhGTpXntWL3mNmOkmnNbKatg)
> - 마스터 인덱스: `AssetManager_storage/00_AssetManager_Master_Index`

⚠️ **계획 모드 및 승인 생략**: 구현 계획서 작성 없이 즉시 워크플로우를 실행합니다.

---

## Workflows

### 1단계: 분석 대상 주간 범위 판정
- 오늘 요일 확인 후 최근 마감된 주간(일요일~토요일) 시작일/종료일 산출 (`YYYY-MM-DD`)
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 주간 시작일(일)과 종료일(토) 날짜 계산 완료

### 2단계: 일일 보고서 수집 및 파싱 (Google Drive 조회)
- `us_market/daily` 폴더(`1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24`)에서 대상 주간 7일치 일일 보고서(`US_market_daily_report_YYYYMMDD`)를 조회합니다:
  ```powershell
  gdrive readonly ls 1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24 --max 20
  ```
- **공존 조회 규칙**:
  - **신규 Google Docs**: `gdocs readonly read <DOC_ID>`로 내용을 읽습니다.
  - **과거 `.md` 파일**: `gdrive readonly download <FILE_ID> --out <임시경로>`로 내려받아 읽은 뒤 임시 파일을 삭제합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 대상 기간 내 존재하는 미국 일일 보고서 내용 요약 완료

### 3단계: 주간 지수 변동 및 VIX 데이터 조회 & 계산
1. **지수 및 VIX 시계열 데이터 조회 (MCP 도구 호출)**:
   - `get_market_history` MCP 도구를 호출하여 대상 주간의 일별 시계열을 수집합니다.
   - 인자: `tickers="^GSPC,^IXIC,^DJI,^VIX"`, `start_date="[시작일]"`, `end_date="[종료일]"`
2. **3대 지수 주간 변동률 계산 로직**:
   - 각 지수(`^GSPC`, `^IXIC`, `^DJI`)의 주간 첫 거래일 종가(시작가)와 마지막 거래일 종가(종료가)를 추출합니다:
     - 주간 변동폭 = `종료가 - 시작가`
     - 주간 등락률(%) = `((종료가 - 시작가) / 시작가) * 100`
     - 부호 표기 원칙: 상승 시 `+` 부호 필수 기재 (예: `+2.15%`, `+110.50pt`), 하락 시 `-` 부호
3. **주간 VIX 데이터 분석 로직 (High-Low Range 및 리스크 평가)**:
   - VIX는 지수와 달리 등락률(%)의 의미가 없으므로 **주간 % 변동률은 따지지 않으며**, 주간 마감 종가 및 주간 시작일 대비 변동폭(pt = `종료가 - 시작가`)만 산출합니다.
   - **주간 변동 범위(High-Low Range) 산출**:
     - 주간 기간 내 일별 종가 중 최고치(High)와 최저치(Low)를 산출하여 주간 변동폭(`Range = High - Low`) 파악
     - 예: 주간 최저 14.20 ~ 주간 최고 17.80 (변동폭: 3.60pt)
   - **VIX 4단계 리스크 등급 분류**:
     - 주간 마감 VIX 수치 및 주중 최고치를 기준으로 리스크 단계를 진단합니다:
       - 🟢 **안정**: VIX < 20 (시장 심리 안정)
       - 🟡 **주의**: 20 ≤ VIX < 25 (단기 변동성 확대 주의)
       - 🟠 **경고**: 25 ≤ VIX < 30 (시장 불안 심리 고조)
       - 🔴 **위기**: VIX ≥ 30 (극심한 공포 및 위기 국면)
   - **주간 공포/안정 추세 진단**:
     - 마감 등급뿐 아니라 주간 변동 범위(High-Low)를 바탕으로 주간 시장 공포 심리의 전개 추세를 진단합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `get_market_history` MCP 도구를 통해 3대 지수 및 `^VIX` 주간 데이터 조회 완료
  - [ ] 3대 지수 주간 변동률 및 VIX 주간 변동폭(pt) 계산 완료
  - [ ] 주간 VIX 최고치/최저치(High-Low Range) 산출 및 변동폭 분석 완료
  - [ ] VIX 4단계 리스크 기준 기반 주간 공포/안정 추세 진단 완료

### 4단계: Google Docs 주간 보고서 생성 및 저장
1. 임시 마크다운 파일(예: `scratch/US_market_weekly_report_YYYYMMDD.md`)에 주간 보고서를 작성합니다.
   - Google Docs 네이티브 표·리스트·이모지를 자유롭게 활용하되, VIX 모니터링은 독립된 섹션으로 구성하여 주간 마감가, 변동폭(pt), 주간 변동 범위(최저~최고), 리스크 등급 이모지(🟢/🟡/🟠/🔴) 및 공포/안정 추세 진단을 명확히 표시합니다(VIX는 % 변동률 미기재).
2. `gdocs mutate import-md`로 `us_market/weekly` 폴더(`1BDgHxsJXNhGTpXntWL3mNmOkmnNbKatg`)에 Google Docs를 직접 생성합니다:
   ```powershell
   gdocs mutate import-md "scratch/US_market_weekly_report_YYYYMMDD.md" --folder 1BDgHxsJXNhGTpXntWL3mNmOkmnNbKatg --title "US_market_weekly_report_YYYYMMDD" --render-math=false
   ```
3. 생성 완료 후 임시 마크다운 파일을 삭제하고, 생성된 Google Docs 링크를 출력합니다.

- **보고서 템플릿 양식**:
```markdown
# 🇺🇸 미국 시장 주간 지수 현황 (YYYY-MM-DD ~ YYYY-MM-DD)
> 한국 시간: YYYY-MM-DD HH:MM

### 📊 3대 주요 지수 주간 마감 현황
- **S&P 500**: 5,550.00 (+110.50pt, +2.03%)
- **NASDAQ**: 18,200.00 (+450.00pt, +2.54%)
- **DOW JONES**: 40,200.00 (+350.00pt, +0.88%)

### 🌡️ 변동성 지수 (VIX) 주간 동향
- **주간 마감**: 14.80 (-1.50pt)
- **주간 변동 범위**: 14.20 ~ 17.80 (변동폭: 3.60pt)
- **리스크 등급**: 🟢 안정 (시장 심리 안정)
- **주간 공포/안정 추세 진단**: 주간 내내 VIX 지수가 14~17선에 머물며 20 미만의 안정권을 확고히 유지했습니다. 주중 돌발 악재에 따른 변동성 스파이크 없이 시장 심리가 안정적인 상승세를 지지하고 있습니다.

### 📅 주간 시황 및 일일 보고서 핵심 요약
- **[MM/DD (요일)]**: 핵심 시황 요약 내용
- **[MM/DD (요일)]**: 핵심 시황 요약 내용
- **[MM/DD (요일)]**: 핵심 시황 요약 내용
```
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `us_market/weekly` 폴더(`1BDgHxsJXNhGTpXntWL3mNmOkmnNbKatg`)에 주간 Google Docs 저장 완료
  - [ ] 생성된 Google Docs URL 확인 완료
