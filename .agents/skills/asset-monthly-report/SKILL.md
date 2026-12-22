---
name: asset-monthly-report
description: 월간 자산·포트폴리오 종합 보고서 작성. Use for scheduled monthly asset reports or on-demand monthly portfolio reviews.
---

# 자산 및 포트폴리오 월간 종합 보고서 작성 (Asset Monthly Report)

> [!IMPORTANT]
> **저장 및 참조 위치 (SSOT)**:
> - 월간 보고서 저장 폴더(`reports/asset_monthly`): `1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f` (https://drive.google.com/drive/folders/1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f)
> - 국내 시황 폴더(`korea_market`): `14sO8eTG7gsXmxmxYewh83-bXelh02h38` (weekly: `18yZtRC6BY4QDA8ccdw8aL5Uos8V2JyXz`)
> - 미국 시황 폴더(`us_market`): `1aY2l727Phih_sPuS6_i2aHfRm4xojOVL` (weekly: `1BDgHxsJXNhGTpXntWL3mNmOkmnNbKatg`)
> - 종목 주간 리포트 루트(`reports/stocks`): `1O-__bd-z7xBD_KNtBlZlwAvNA21e812W`
> - 투자 원칙(`investment-principles`): `1N40Fhd0S0r2z0dDknzzf1lv1w_gwO49b_pZy9IO_sY4` (https://docs.google.com/document/d/1N40Fhd0S0r2z0dDknzzf1lv1w_gwO49b_pZy9IO_sY4/edit)

즉시 1단계부터 워크플로우를 실행합니다.

## 1단계: 분석 대상 월간 범위 판정
1. 사용자 인자(`YYYY-MM`)가 주어지면 해당 월 1일 ~ 말일을 설정합니다.
2. 인자가 없으면 오늘이 해당 월의 말일일 때 당월 1일 ~ 말일, 그 외에는 직전 마감 월 1일 ~ 말일을 설정합니다.
3. `TARGET_MONTH` (`YYYY-MM`), `START_DATE`, `END_DATE`를 확정합니다(보고서 문서명에는 하이픈을 제거한 `YYYYMM` 사용).
- **완료 검증 조건**:
  - [ ] `TARGET_MONTH` (`YYYY-MM`), `START_DATE`, `END_DATE` 확정 완료

## 2단계: 주간 시장·종목 보고서 수집 및 파싱 (Google Drive 조회)
- **공존 조회 규칙**: 각 Drive 폴더를 `gdrive readonly ls`로 조회한 뒤, **신규 Google Docs**는 `gdocs readonly read <DOC_ID>`로, **과거 `.md` 파일**은 `gdrive readonly download <FILE_ID> --out <임시경로>`로 내려받아 읽습니다.
1. **주간 시장 시황**: 대상 월(`START_DATE`~`END_DATE`) 내 `korea_market/weekly` (`18yZtRC6BY4QDA8ccdw8aL5Uos8V2JyXz`)와 `us_market/weekly` (`1BDgHxsJXNhGTpXntWL3mNmOkmnNbKatg`)에서 주간 보고서를 수집해 미국 시장, 국내 시장, 거시·섹터 동향 3개 축으로 종합합니다.
2. **종목별 주간 리포트**: `reports/stocks` (`1O-__bd-z7xBD_KNtBlZlwAvNA21e812W`) 하위 종목별 폴더에서 대상 월(`START_DATE`~`END_DATE`) 내 `{TICKER}_weekly_report_YYYYMMDD` 리포트를 스캔·파싱합니다(기말 잔고 0주인 당월 중도 청산 종목 `status: "CLOSED"`의 월중 리포트 포함).
   - 종목별로 당월 핵심 펀더멘털·실적 이슈와 가설 점검 상태(`🟢`/`🟡`/`🔴`/`⚠️`)를 2~3줄로 요약합니다(해당 월 리포트가 없으면 미발행 안내 문구 확정).
- **완료 검증 조건**:
  - [ ] 대상 월 내 국내/미국 주간 시황 보고서 목록 확인(누락 주차 시 보고서에 명시) 및 3개 축 요약 추출 완료
  - [ ] 대상 월 내 `reports/stocks/*/` 종목별 주간 리포트(당월 중도 청산 종목 포함) 탐색·요약 완료

## 3단계: 월간 지수·VIX, 포트폴리오 성과·리스크 및 종목별 기여도 수집
각 영역은 아래 단일 정본(SSOT) MCP 도구를 호출해 수집합니다.

1. **시장 지수·VIX 및 S&P 500 MDD (`get_market_history`)**:
   - `get_market_history(tickers="^GSPC,^IXIC,^KS11,^VIX", start_date=START_DATE, end_date=END_DATE)` 호출 ➔ 캘린더 월 첫 거래일~마지막 거래일 종가 기준으로 S&P 500·NASDAQ·KOSPI 등락률 산출.
   - VIX는 월말 종가, 월초 대비 변동폭(pt), 월간 고저 범위(High-Low) 및 주의/경고/위기 구간 진입 스파이크 이력을 분석합니다.
   - 동적 리밸런싱 판정용 **S&P 500 고점 대비 MDD**는 최근 1년 `get_market_history(tickers="^GSPC")` 고점 대비 기말 낙폭(또는 `get_portfolio_volatility`의 벤치마크 S&P 500 `max_mdd`)을 사용합니다.
2. **포트폴리오 월간 성과 정본 (`get_monthly_stats`)**:
   - `get_monthly_stats()`에서 `month == TARGET_MONTH` 항목의 월간 손익, ROI, 당월 순입출금, 월말 평가액을 추출합니다.
   - 해당 월이 아직 미집계된 경우에만 `get_daily_stats(start_date=START_DATE, end_date=END_DATE)`로 폴백합니다.
   - S&P 500·KOSPI·NASDAQ 대비 Alpha는 `get_monthly_stats`의 ROI와 `get_market_history`의 지수 등락률 차이로 산출합니다.
3. **기말 상태 및 동적 자산 배분 (`get_portfolio_status`, `get_asset_ratios`)**:
   - `get_portfolio_status(date=END_DATE)`로 기말 총 평가금액, 현금 잔고, 보유 종목을 조회합니다.
   - `get_asset_ratios()`로 작성 시점의 대분류·소분류별 현재 비중과 `target_percentage`를 조회합니다. 목표 비중은 반드시 `get_asset_ratios`의 `target_percentage`만 단일 기준으로 사용합니다.
4. **포트폴리오 내재 변동성 및 위험 기여도 (`get_portfolio_volatility`)**:
   - `get_portfolio_volatility(period="1Y", top_n=3)`을 호출해 포트폴리오 1Y 연율화·일일 변동성, S&P 500 대비 변동성 배수, **포트폴리오 1Y Max MDD**(`portfolio.max_mdd`), 위험 기여도 Top 3(`top_risk_contributors`)를 추출합니다.
5. **보유 종목별 월간 기여도 (`get_benchmark_attribution`)**:
   - `get_benchmark_attribution(as_of_date=END_DATE)`를 호출해 `top_contributors_1m` 및 `top_detractors_1m`에서 실제 발생 손익(자본+배당), 수익률, 기여도(`%p`)를 추출합니다(당월 전량 매도된 `status: "CLOSED"` 종목 포함).
   - `get_benchmark_attribution`은 종목별 기여도 산출에만 사용하며, 월간 지수·포트폴리오 성과 비교는 위 1~2번의 캘린더 월 정본을 따릅니다.
- **완료 검증 조건**:
  - [ ] `get_market_history`로 지수 등락률, VIX 변동폭·범위·스파이크 이력, S&P 500 MDD 확보 완료
  - [ ] `get_monthly_stats`(미집계 시 `get_daily_stats` 폴백), `get_portfolio_status`, `get_asset_ratios` 조회 완료
  - [ ] `get_portfolio_volatility(period="1Y", top_n=3)` 및 `get_benchmark_attribution(as_of_date=END_DATE)` 조회 완료

## 4단계: 당월 매매 내역 수집
1. `get_transactions(start_date=START_DATE, end_date=END_DATE)`를 호출합니다.
2. 당월 체결된 매수(BUY)·매도(SELL) 내역만 종목명, 매매 구분, 수량, 체결 단가, 총 거래금액으로 정리합니다.
- **완료 검증 조건**:
  - [ ] 당월 BUY/SELL 체결 내역 분류 완료(체결 없으면 유지 문구 확정)

## 5단계: 월간 종합 Google Docs 보고서 생성
1. 보고서 작성 전 반드시 아래 하단의 템플릿과 `investment-principles` (`1N40Fhd0S0r2z0dDknzzf1lv1w_gwO49b_pZy9IO_sY4` — `gdocs readonly read`로 실시간 로드)을 확인하여 동적 리밸런싱 단계 및 국면별 `1Y 목표 변동성 배수` 기준을 반영합니다.
2. 임시 마크다운 파일(예: `scratch/Asset_monthly_report_YYYYMM.md`)을 작성한 뒤 `gdocs mutate import-md`로 `asset_monthly` 폴더(`1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f`)에 Google Docs를 생성합니다:
   ```powershell
   gdocs mutate import-md "scratch/Asset_monthly_report_YYYYMM.md" --folder 1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f --title "Asset_monthly_report_YYYYMM" --render-math=false
   ```
3. 생성 완료 후 임시 마크다운 파일을 삭제하고, 생성된 Google Docs 링크를 출력합니다.
- **완료 검증 조건**:
  - [ ] `asset_monthly` 폴더(`1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f`)에 `Asset_monthly_report_YYYYMM` Google Docs 생성 및 URL 확인 완료

---

## 출력 템플릿 및 서식 기준

### 1. 서식 및 표기 규칙
- **레이아웃**: Google Docs 네이티브 표·불릿 리스트·이모지를 가독성에 맞게 자유롭게 활용합니다.
- **부호**: 상승 등락률은 `+` 부호를 반드시 붙입니다(예: `+2.15%`).
- **VIX 표기**: 월말 종가, 월초 대비 변동폭(pt), 월간 고저 범위(High-Low), 기말 리스크 등급 및 스파이크 이력을 함께 표기합니다.
- **종목 기여도 조건부 표기**:
  - 배당이 발생한 경우에만 괄호로 배당 손익을 병기하고, 배당이 `0원`이면 배당 괄호를 생략합니다.
  - 미국 종목(USD)은 달러 손익 뒤에 원화 환산액(`total_pnl_krw`)을 병기합니다.
  - 당월 중 전량 매도된 종목(`status: "CLOSED"`)은 종목명 뒤에 `[청산]`을 붙입니다.
- **매매 내역**: 당월 체결된 매수(BUY)·매도(SELL)가 모두 없으면 `"당월 체결된 매매 내역 없음 (포지션 유지)"`로 표기합니다.
- **목표 비중**: `get_asset_ratios`의 `target_percentage`를 단일 기준으로 삼아 대분류·소분류별 현재 비중과 괴리(`%p`)를 표기합니다.
- **보유 알파 종목 월간 동향 & 가설 요약**:
  - 당월(`START_DATE`~`END_DATE`) `reports/stocks/*/`에 발행된 주간 리포트를 기반으로 종목별 핵심 펀더멘털·실적 이슈와 가설 점검 상태(`🟢 가설 견고 유지` / `🟡 주의 관찰` / `🔴 가설 훼손 신호` / `⚠️ 가설 미등록`)를 2~3줄로 압축 기술합니다.
  - 기말 잔고가 0주인 당월 중도 청산 종목의 월중 리포트도 누락 없이 포함하고 종목명 뒤에 `[청산]`을 병기합니다.
  - 해당 월에 발행된 종목별 주간 리포트가 없는 경우 `"당월 발행된 보유 알파 종목 주간 리포트 없음"`으로 표기합니다.

### 2. VIX 4단계 리스크 등급 기준
- 🟢 **안정**: VIX < 20 (시장 심리 안정)
- 🟡 **주의**: 20 ≤ VIX < 25 (단기 변동성 확대 주의)
- 🟠 **경고**: 25 ≤ VIX < 30 (시장 불안 심리 고조)
- 🔴 **위기**: VIX ≥ 30 (극심한 공포 및 위기 국면)

### 3. 보고서 템플릿
```markdown
# 🌐 월간 자산 및 포트폴리오 종합 보고서 (YYYY년 M월)
> 대상 기간: YYYY-MM-DD ~ YYYY-MM-DD | 작성일: YYYY-MM-DD

### 1. 🌐 월간 글로벌 & 국내·미국 시장 동향 요약
- **미국 시장**: [주간 보고서 종합 요약 내용]
- **국내 시장**: [주간 보고서 종합 요약 내용]
- **주요 거시 경제 및 섹터 동향**: [월간 핵심 이슈 및 매크로 요약 (누락 주차가 있으면 명시)]

### 2. 📊 월간 포트폴리오 성과 및 리스크 진단
- **월말 총 평가액**: X,XXX,XXX원 (당월 순입출금: +X,XXX,XXX원)
- **포트폴리오 수익률 (ROI)**: +X.XX% (월간 손익: +X,XXX,XXX원)
- **S&P 500**: +X.XX% (Alpha: +X.XX%p)
- **KOSPI**: +X.XX% (Alpha: +X.XX%p)
- **NASDAQ**: +X.XX% (Alpha: +X.XX%p)
- **🌡️ 시장 변동성 지표 (VIX)**:
  - **월말 마감**: 15.20 (+0.80pt)
  - **월간 변동 범위**: 13.80 ~ 21.50 (변동폭: 7.70pt)
  - **기말 리스크 등급**: 🟢 안정 (시장 심리 안정)
  - **월간 변동성 스파이크 이력**: 당월 중순 CPI 발표 직후 일시적으로 주의 구간(21.50)까지 급등했으나, 이후 하향 안정화되어 15선에서 마감함
- **🛡️ 포트폴리오 내재 변동성 (1Y)**:
  - **연율화 / 일일 변동성**: 14.82% / 0.93% (₩930,000)
  - **S&P 500 대비 배수 / 1Y Max MDD**: 1.09x / -9.85%
  - **위험 기여도 Top 3**:
    - **[종목명 1]**: 자산 비중 XX.X% / 위험 기여도 XX.X% (위험·비중 배수 X.XXx)
    - **[종목명 2]**: 자산 비중 XX.X% / 위험 기여도 XX.X% (위험·비중 배수 X.XXx)
    - **[종목명 3]**: 자산 비중 XX.X% / 위험 기여도 XX.X% (위험·비중 배수 X.XXx)

### 3. 🏆 주요 보유 종목 성과 및 기여도
- **Top 기여 종목**:
  - **[국내종목명]**: 수익률 +XX.X% / 기여도 +X.XX%p / 총손익 +X,XXX,XXX원 (배당 +XX,XXX원 포함)
  - **[미국종목명]**: 수익률 +XX.X% / 기여도 +X.XX%p / 총손익 +$XXX (₩XXX,XXX)
- **Bottom 부진 종목**:
  - **[종목명] [청산]**: 수익률 -XX.X% / 기여도 -X.XX%p / 총손익 -X,XXX,XXX원

### 4. 🧭 보유 알파 종목 월간 동향 & 가설 요약
- **[종목명 (TICKER)]** (가설 상태: 🟢 가설 견고 유지 / 🟡 주의 관찰 / 🔴 가설 훼손 신호 / ⚠️ 가설 미등록):
  - **핵심 펀더멘털·실적**: [당월 주간 리포트에서 추출한 실적·사업·산업 핵심 이슈 1~2줄 압축 요약]
  - **가설 점검 요약**: [투자 가설 및 Exit 조건 유효성 점검 결과 1줄 요약]
- **[청산종목명 (TICKER)] [청산]** (가설 상태: 🟢 가설 견고 유지 / 🟡 주의 관찰 / 🔴 가설 훼손 신호 / ⚠️ 가설 미등록):
  - **핵심 펀더멘털·실적**: [당월 중도 청산 전까지 발행된 월중 주간 리포트 핵심 이슈 1~2줄 압축 요약]
  - **가설 점검 요약**: [청산 당시 또는 직전 주간 리포트의 가설 점검 결과 1줄 요약]
*(해당 월 종목별 주간 리포트가 없는 경우: "당월 발행된 보유 알파 종목 주간 리포트 없음")*

### 5. 📝 당월 매매 내역 (Trading Summary)
- **매수 (BUY)**:
  - [종목명] / [수량]주 / [체결단가]원 / 총 [거래금액]원
- **매도 (SELL)**:
  - [종목명] / [수량]주 / [체결단가]원 / 총 [거래금액]원
*(체결 내역이 없는 경우: "당월 체결된 매매 내역 없음 (포지션 유지)")*

### 6. 💡 자산 배분 현황 및 총평
- **자산 배분 현황 (작성 시점 목표 비중 대비)**:
  - **주식**: 현재 XX.X% / 목표 XX.X% (괴리 ±X.X%p) — 코어 XX.X%(목표 XX.X%), 알파 XX.X%(목표 XX.X%)
  - **안전자산**: 현재 XX.X% / 목표 XX.X% (괴리 ±X.X%p) — 채권 XX.X%(목표 XX.X%), 현금 XX.X%(목표 XX.X%)
- **동적 리밸런싱 및 리스크 환경 진단**:
  - **동적 리밸런싱 단계**: S&P 500 고점 대비 MDD(-X.XX%) 및 VIX(XX.XX) 기준 [평시 유지 / 공포 1·2·3단계 / 기본 비중 복귀] 구간 해당
  - **변동성·목표 배수 진단**: 당월 VIX 안정(🟢)과 별개로 포트폴리오 `1Y S&P 500 대비 변동성 배수`(X.XXx)가 `investment-principles` 문서의 현재 동적 리밸런싱 국면 `1Y 목표 변동성 배수` 밴드 내에 있는지 점검하고, 위험 기여도 상위 종목([종목명])의 흔들림 원인을 참고로 기술
  - **현금 비중 및 익월 운용 관전 포인트**: [목표 비중 괴리 해소 방향, 목표 변동성 배수 밴드 이탈 시 `investment-principles` 문서의 변동성 조절 수단·실행 우선순위 관점의 익월 대응 포인트 기술]
```
