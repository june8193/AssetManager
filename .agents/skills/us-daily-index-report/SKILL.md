---
name: us-daily-index-report
description: 미국(S&P500/NASDAQ/DOW/VIX) 일일 지수 마감 보고서 작성 스킬. Use when executing scheduled US daily market report task or requested to generate US daily briefing.
---

# 미국 시장 일일 지수 현황 보고서 작성 (US Daily Index Report)

미국 3대 주가지수(S&P 500, NASDAQ, DOW JONES) 및 CBOE 변동성 지수(VIX) 데이터를 수집하여 당일 등락률과 VIX 4단계 리스크 상태를 진단하고, 최신 뉴스 요약을 결합한 일일 보고서를 Google Drive에 Google Docs로 생성하는 스킬입니다.

> [!IMPORTANT]
> **저장 위치 (SSOT)**:
> - 대상 폴더(`us_market/daily`): `1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24` (https://drive.google.com/drive/folders/1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24)
> - 마스터 인덱스: `AssetManager_storage/00_AssetManager_Master_Index`

⚠️ **계획 모드 및 승인 생략**: 구현 계획서 작성 없이 즉시 워크플로우를 실행합니다.

---

## Workflows

### 0단계: 휴장일 여부 확인 (Pre-check)
- `check_market_holiday` MCP 도구 호출:
  - 인자: `country="US"` (생략 시 미국 뉴욕 현지 시각 자동 적용)
  - 반환값의 `is_holiday` 및 `description` 확인
  - **시차 및 요일 기준**:
    - 한국 시간 **화~토요일 아침**: 직전 미국 평일(월~금) 장의 영업 여부를 검사 (정상 개장일이면 `is_holiday: False`, 미국 공휴일이면 `is_holiday: True`)
    - 한국 시간 **일요일 아침**: 미국 현지 토요일(주말 휴장) ➔ `is_holiday: True` (`description: "주말"`)
    - 한국 시간 **월요일 아침**: 미국 현지 일요일(주말 휴장) ➔ `is_holiday: True` (`description: "주말"`)
- **분기 처리**:
  - **휴장일(`is_holiday == True`)인 경우**:
    - **지수/VIX/뉴스 수집(1단계)을 일절 수행하지 않고**, 직전 거래일 데이터를 재사용하지 않습니다.
    - [2단계 - 휴장일 보고서 양식]으로 Google Docs를 생성하고 종료합니다.
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] 휴장일 여부 판정이 정상 완료되었는가?

### 1단계: 시장 데이터(지수·VIX) 및 뉴스 수집 (영업일 전용)
- **영업일(`is_holiday == False`)인 경우에만 수행**:
  1. **지수 및 VIX 데이터 수집 (MCP 단일 호출)**:
     - `get_market_history` MCP 도구를 단일 호출하여 최근 5일간의 일별 시계열을 수집합니다.
     - 인자: `tickers="^GSPC,^IXIC,^DJI,^VIX"`, `start_date="YYYY-MM-DD"`(조회일 기준 5~7일 전)
  2. **마감 수치 및 등락률 계산 로직**:
     - 각 티커별 시계열 데이터에서 날짜순으로 정렬된 가장 최근 2개 거래일 종가를 추출합니다:
       - 전 거래일 종가: `C_prev`
       - 당일(최근 거래일) 종가: `C_today`
     - **3대 지수(`^GSPC`, `^IXIC`, `^DJI`) 변동폭 및 등락률 계산**:
       - 변동폭(Change) = `C_today - C_prev`
       - 등락률(%) = `((C_today - C_prev) / C_prev) * 100`
       - 부호 표기 원칙: 상승 시 `+` 부호 필수 기재 (예: `+1.23%`, `+50.25pt`), 하락 시 `-` 부호 (예: `-0.45%`, `-12.30pt`), 보합 시 `0.00%`, `0.00pt`
     - **VIX 지수(`^VIX`) 변동폭 계산**:
       - VIX는 변동률(%)의 의미가 없으므로 **전일대비 % 등락률은 따지지 않으며**, 당일 마감 수치(레벨)와 전일 대비 변동폭(pt = `C_today - C_prev`)만 산출합니다.
  3. **VIX 4단계 리스크 등급 분류**:
     - 당일 VIX 마감 수치를 기준으로 아래 4단계 리스크 영역으로 분류하고 시장 심리를 진단합니다:
       - 🟢 **안정**: VIX < 20 (시장 심리 안정)
       - 🟡 **주의**: 20 ≤ VIX < 25 (단기 변동성 확대 주의)
       - 🟠 **경고**: 25 ≤ VIX < 30 (시장 불안 심리 고조)
       - 🔴 **위기**: VIX ≥ 30 (극심한 공포 및 위기 국면)
  4. **뉴스 수집 및 요약 (기사 원문 포함)**:
     - `uv run python scripts/query_us_news.py --limit 5` 실행
     - 스크립트가 출력하는 **영문 기사 원문 본문(`- 원문: ...`)**을 읽고 핵심 시황·등락 배경 위주로 자연스러운 한국어로 번역 및 요약합니다 (원문 추출 실패 시 `요약` 스니펫 활용).
- **완료 검증 조건 (Completion Criterion)**:
  - [ ] (영업일인 경우) 3대 지수의 종가·등락률 및 VIX 마감 수치·변동폭(pt) 계산이 완료되었는가?
  - [ ] (영업일인 경우) VIX 4단계 리스크 등급 판정이 정상적으로 도출되었는가?
  - [ ] (영업일인 경우) 한글 번역 뉴스 요약이 확보되었는가?

### 2단계: Google Docs 보고서 생성 및 저장
1. 임시 마크다운 파일(예: `scratch/US_market_daily_report_YYYYMMDD.md`)에 상태별 보고서를 작성합니다. (Google Docs 네이티브 표·리스트·이모지 활용 가능)
2. `gdocs mutate import-md`로 `us_market/daily` 폴더(`1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24`)에 Google Docs를 직접 생성합니다:
   ```powershell
   gdocs mutate import-md "scratch/US_market_daily_report_YYYYMMDD.md" --folder 1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24 --title "US_market_daily_report_YYYYMMDD" --render-math=false
   ```
3. 생성 완료 후 임시 마크다운 파일을 삭제하고, 생성된 Google Docs 링크를 출력합니다.

#### Case A. 휴장일 보고서 양식 (`is_holiday == True`)
```markdown
# 🇺🇸 미국 시장 일일 마감 보고서 (YYYY-MM-DD)

📅 **일자**: YYYY년 MM월 DD일 (한국 시간: YYYY-MM-DD HH:MM / 현지 기준: YYYY-MM-DD)
🔴 **증시 상태**: 휴장일 ({description})

---

### 📢 안내 사항
미국 현지 시장(NYSE / NASDAQ)이 **{description}**(으)로 인해 **휴장**입니다.
지수 데이터 및 뉴스 수집, 리포트 생성을 건너뜁니다.

즐거운 하루 보내시기 바랍니다! 🎈
```

#### Case B. 영업일 보고서 양식 (`is_holiday == False`)
```markdown
# 🇺🇸 미국 시장 일일 지수 현황 (YYYY-MM-DD)
> 한국 시간: YYYY-MM-DD HH:MM / 현지 기준: YYYY-MM-DD

### 📊 3대 주요 지수 마감 현황
- **S&P 500**: 5,550.00 (+50.00pt, +0.91%)
- **NASDAQ**: 18,200.00 (+200.00pt, +1.11%)
- **DOW JONES**: 40,200.00 (+200.00pt, +0.50%)

### 🌡️ 변동성 지수 (VIX) 모니터링
- **VIX 지수**: 14.80 (-0.70pt)
- **리스크 등급**: 🟢 안정 (시장 심리 안정)
- **시장 심리 진단**: VIX 지수가 20 미만으로 안정권에 머물며 시장 참여자들의 불안 심리가 낮고 변동성이 통제되고 있습니다.

### 📰 주요 뉴스 및 시황 요약
- **[뉴스 헤드라인 1]**: 요약 내용
- **[뉴스 헤드라인 2]**: 요약 내용
- **[뉴스 헤드라인 3]**: 요약 내용
```

- **완료 검증 조건 (Completion Criterion)**:
  - [ ] `us_market/daily` 폴더(`1bmPiFQtnSeKSRS-mKQ6uP8XxApmsRL24`)에 상태별(휴장일 안내 또는 영업일 현황) Google Docs 생성이 완료되었는가?
  - [ ] 생성된 Google Docs URL이 확인되었는가?
