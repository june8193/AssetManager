---
name: asset-monthly-report
description: 월간 자산·포트폴리오 종합 보고서 작성 및 텔레그램 발송. Use for scheduled monthly asset reports or on-demand monthly portfolio reviews.
---

# 자산 및 포트폴리오 월간 종합 보고서 작성 (Asset Monthly Report)

즉시 1단계부터 워크플로우를 실행합니다.

## 1단계: 분석 대상 월간 범위 판정
1. 사용자 인자(`YYYY-MM`)가 주어지면 해당 월 1일 ~ 말일을 설정합니다.
2. 인자가 없으면 오늘이 해당 월의 말일일 때 당월 1일 ~ 말일, 그 외에는 직전 마감 월 1일 ~ 말일을 설정합니다.
3. `TARGET_MONTH` (`YYYY-MM`), `START_DATE`, `END_DATE`를 확정합니다(보고서 파일명에는 하이픈을 제거한 `YYYYMM` 사용).
- **완료 검증 조건**:
  - [ ] `TARGET_MONTH` (`YYYY-MM`), `START_DATE`, `END_DATE` 확정 완료

## 2단계: 주간 시장·종목 보고서 수집 및 파싱
1. `uv run python scripts/get_storage_dir.py`로 `STORAGE_DIR`을 획득합니다.
   - **공통 조회 규칙**: 로컬 `STORAGE_DIR/reports/` 하위 경로가 존재하면 직접 읽고, 미존재 시에만 [리포트 인덱스 문서](../../../docs/reports/README.md) §4 절차를 따라 `gdrive readonly` 폴백 조회를 수행합니다(`gdrive mutate` 금지).
2. **주간 시장 시황**: 대상 월(`START_DATE`~`END_DATE`) 내 `reports/korea_market/weekly/Korea_market_weekly_report_*.md`와 `reports/us_market/weekly/US_market_weekly_report_*.md`를 수집해 미국 시장, 국내 시장, 거시·섹터 동향 3개 축으로 종합합니다.
3. **종목별 주간 리포트**: 대상 월(`START_DATE`~`END_DATE`) 내 `reports/stocks/*/{TICKER}_weekly_report_YYYYMMDD.md`를 스캔·파싱합니다(기말 잔고 0주인 당월 중도 청산 종목 `status: "CLOSED"`의 월중 리포트 포함).
   - 종목별로 당월 핵심 펀더멘털·실적 이슈와 가설 점검 상태(`🟢`/`🟡`/`🔴`/`⚠️`)를 2~3줄로 요약합니다(해당 월 리포트가 없으면 미발행 안내 문구 확정).
- **완료 검증 조건**:
  - [ ] 로컬 우선 또는 `gdrive readonly` 폴백으로 대상 월 내 국내/미국 주간 시황 보고서 목록 확인(누락 주차 시 보고서에 명시) 및 3개 축 요약 추출 완료
  - [ ] 로컬 우선 또는 `gdrive readonly` 폴백으로 대상 월 내 `reports/stocks/*/` 종목별 주간 리포트(당월 중도 청산 종목 포함) 탐색·요약 완료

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

## 5단계: 월간 종합 마크다운 보고서 생성
1. 보고서 작성 전 반드시 아래 두 문서를 읽어 포맷과 리밸런싱 기준을 확인합니다:
   - [report-template.md](references/report-template.md) (섹션 구조, 서식 규칙, VIX 4단계 등급 기준)
   - [investment-principles.md](../../../docs/references/investment-principles.md) (S&P 500 MDD + VIX 동적 리밸런싱 단계 및 국면별 `1Y 목표 변동성 배수` 기준)
2. `docs/reports/monthly/Asset_monthly_report_YYYYMM.md` 경로에 보고서를 단독 저장합니다(Google Drive 이중 저장 안 함).
- **완료 검증 조건**:
  - [ ] `references/report-template.md`와 `docs/references/investment-principles.md` 기준을 반영한 보고서 파일 `docs/reports/monthly/Asset_monthly_report_YYYYMM.md` 저장 완료

## 6단계: 텔레그램 발송
1. PowerShell 특수문자·줄바꿈 깨짐 방지를 위해 생성한 레포지토리 마크다운 파일 경로를 첫 번째 인자로 전달합니다:
   ```powershell
   uv run python scripts/send_telegram.py "docs/reports/monthly/Asset_monthly_report_YYYYMM.md"
   ```
2. 출력 로그에서 `"Telegram message sent successfully..."`를 확인합니다.
- **완료 검증 조건**:
  - [ ] 텔레그램 전송 성공 로그 확인 완료

## 7단계: Git 반영 (단일 파일 커밋 및 푸시)
1. 생성된 월간 리포트 파일 1건만 명시적으로 스테이징하고 한국어 커밋 메시지로 커밋합니다(`git add .` 및 `git add -A` 금지):
   ```powershell
   git add "docs/reports/monthly/Asset_monthly_report_YYYYMM.md"
   git commit -m "docs(reports): YYYY년 M월 자산 월간 종합 보고서 추가"
   ```
2. `git branch --show-current`로 현재 브랜치를 확인합니다:
   - **`main` 브랜치인 경우**: `git push`를 실행합니다.
   - **가드레일 (비-`main` 브랜치 또는 push 충돌 시)**: 현재 브랜치가 `main`이 아니거나 원격 충돌 등으로 `git push`가 실패하면 강제 푸시(`--force`), 자동 리베이스, 자동 병합을 시도하지 않고 **로컬 커밋만 유지한 채 경고 메시지를 출력하고 안전하게 종료**합니다.
- **완료 검증 조건**:
  - [ ] `docs/reports/monthly/Asset_monthly_report_YYYYMM.md` 1건만 단독 커밋 완료
  - [ ] `main` 브랜치 원격 푸시 완료 또는 비-`main`·충돌 시 로컬 커밋 유지 후 경고 종료 확인
