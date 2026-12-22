---
name: asset-auditor
description: 정기 자산 감사(점검), 포트폴리오 성과·변동성 진단, 매매 복기 및 Grill-Me 투자 원칙 검증 시 사용.
---

# 자산 점검 및 투자 복기 스킬 (asset-auditor)

## 1. 기본 원칙 및 태도
- **원격 MCP 전용 데이터 획득 (Positive Guardrails)**:
  - 모든 포트폴리오 데이터는 오직 `assetmanager` 원격 MCP 도구(`get_benchmark_attribution`, `get_asset_summary`, `get_asset_ratios`, `get_portfolio_volatility`, `get_transactions`, `get_market_history` 등)를 호출하여 서버의 최신 상태를 직접 획득한다.
- **Google Drive / Google Docs 단일 진실 공급원 (SSOT)**:
  - 감사 결과물, 종목별 투자 가설, 투자 원칙 및 리포트는 모두 **Google Drive(`AssetManager_storage`)**에서 직접 읽고 쓴다:
    - **투자 원칙**: `investment-principles` (`1N40Fhd0S0r2z0dDknzzf1lv1w_gwO49b_pZy9IO_sY4`)
    - **과거 매매 사례**: `trade-cases-index` (`1TMjkABqhEXjVyEdvczubEqQxNu8jGgTSNHGdKquahIU`) / `principles/` (`1l4_vthE4uIH7rzTGByakQ_mg1B_By89d`)
    - **마스터 저널**: `audit_journal` (`1F9T67a7iHq-BIaMcHnAy3LAHYG1aNumGE3F3SLRwBUI`)
    - **회차별 상세 리포트 폴더 (`audits/reports`)**: `1FLsfuoJQP2BfHFZHCD7utgCdfjw3Dmdp` (과거 `.md` 7건 보존, 신규는 Google Docs로 생성)
    - **종목별 투자 가설 폴더 (`theses`)**: `1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy`
    - **월간 자산 리포트 폴더 (`asset_monthly`)**: `1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f`
    - **국내/미국 시황·종목 주간 리포트 폴더**: `korea_market` (`14sO8eTG7gsXmxmxYewh83-bXelh02h38`), `us_market` (`1aY2l727Phih_sPuS6_i2aHfRm4xojOVL`), `stocks` (`1O-__bd-z7xBD_KNtBlZlwAvNA21e812W`)
  - **공존 조회 규칙**: 대상 폴더를 `gdrive readonly ls`로 조회한 뒤 **Google Docs**는 `gdocs readonly read <DOC_ID>`, **과거 `.md` 파일**은 `gdrive readonly download <FILE_ID> --out <임시경로>`로 읽는다.
- **엄격한 1질의 1답 (Grill-Me 인터뷰)**:
  - 한 번에 단 하나의 명확한 질문만 던지고 사용자의 답변을 대기한다. 모호한 답변에는 구체적 수치와 근거를 즉시 재질의한다.
- **비판적 가설 감사 (Thesis Auditor)**:
  - `investment-principles` (`1N40Fhd0S0r2z0dDknzzf1lv1w_gwO49b_pZy9IO_sY4`)를 로드하여 핵심 원칙(독립적 Thesis, 대중 센티먼트 역발상, 자산 배분 통제) 부합 여부를 검증하고, 타인 추천이나 단순 소음(매크로/뉴스/차트) 추종 매매는 Bad Trade(🔴)로 비판적 피드백을 제시한다.
- **사례 기반 검증 (On-Demand Cases)**:
  - 장세 판단(2단계) 및 매매 복기(3단계) 시, `trade-cases-index` (`1TMjkABqhEXjVyEdvczubEqQxNu8jGgTSNHGdKquahIU`) 색인을 조회하고 매칭되는 사례 Google Doc을 로드하여 객관적 근거 및 과거 교훈으로 인용한다.

---

## 2. 자산 점검 및 투자 복기 워크플로우 (7단계 파이프라인)

### [1단계] 정보 수집, 가설 로드 및 AI 예비 진단
1. **저널 및 가설 로드**:
   - `audit_journal` (`1F9T67a7iHq-BIaMcHnAy3LAHYG1aNumGE3F3SLRwBUI`) 조회 ➔ `LAST_AUDIT_DATE`, **'현재 활성 전략(Active Strategy)'** 및 **'직전 실행 계획(Action Plan)'** 확인 (미기재 시 30일 전 기본값)
   - `theses/` 폴더(`1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy`)의 종목별 가설 문서 목록 및 내용 로드
2. **미참조 시장/자산/종목 보고서 탐색 및 로드**:
   - `LAST_AUDIT_DATE` 이후 발행된 보고서를 Google Drive에서 수집한다(신규 Google Docs는 `gdocs readonly read`, 과거 `.md`는 `gdrive readonly download`):
     1) **월간 보고서**: `asset_monthly` (`1PzkwuiLpaMgr5qOplL7b7nBLDUGw-o8f`)
     2) **시황·종목 주간 보고서**: `korea_market` (`14sO8eTG7gsXmxmxYewh83-bXelh02h38`), `us_market` (`1aY2l727Phih_sPuS6_i2aHfRm4xojOVL`), `stocks` (`1O-__bd-z7xBD_KNtBlZlwAvNA21e812W`)
   - 수집한 시황 및 종목별 주간 리포트의 펀더멘털 동향·실적·가설 점검 상태를 예비 진단 및 가설 점검 인터뷰(2~3단계) 컨텍스트로 통합
3. **다기간 벤치마크 성과 수집**:
   - `get_benchmark_attribution` MCP 도구를 호출하여 4대 기간(1M, 3M, 1Y, YTD) 벤치마크 수익률(포트폴리오, S&P 500, NASDAQ, KOSPI) 및 초과수익률(`Alpha = portfolio - sp500`) 수집
4. **보유 종목별 다기간 성과 및 기여도(Top/Bottom 3) 분석**:
   - `get_benchmark_attribution` 데이터에서 실제 발생 손익(Actual P&L) 기반 Top 3 기여 종목(`top_contributors_*`) 및 Top 3 부진 종목(`top_detractors_*`) 도출
   - 내 포지션 실제 수익률(`capital_returns`, `returns`)과 단순 시장 주가 등락률(`price_returns`)을 대조해 매매 타이밍·물타기/불타기 효과 확인 (자본/배당 분리, USD/KRW 병기, `CLOSED` 종목 포함 원칙은 하단 출력 템플릿 준수)
   - 전체 대상 종목과 `theses/` 가설 등록 여부를 대조하여 **'가설 미등록 종목'** 식별 플래그 설정
5. **자산 배분 비중, 시장 지표 및 포트폴리오 리스크(변동성) 수집**:
   - `get_asset_ratios` 호출 ➔ 자산군별 배분 비중 파악
   - `get_market_history` 호출 ➔ S&P 500 고점 대비 MDD 및 최근 20거래일 VIX 지표 확인
   - `get_portfolio_volatility(period="1Y")` (**메인 — 국면별 목표 변동성 배수 판정용**) 및 `get_portfolio_volatility(period="1M")` (**보조 — 최근 단기 장세 완충력 참고용**) **2회 호출** ➔ `daily_volatility_krw`, `daily_volatility_pct`, `sp500_ratio`·`nasdaq_ratio`·`kospi_ratio`, `max_mdd`, `top_risk_contributors`(`weight`, `annualized_volatility`, `volatility_share`, `risk_weight_ratio`) 및 `assets` 중 `volatility_share < 0` 방어 완충 자산 수집
6. **AI 성과 및 리스크 원인 분석 5대 레이어 (Attribution & Risk Analysis)**:
   - **Cash Drag 효과**: 현금/달러 비중에 따른 시장 대비 성과 영향
   - **보유 종목 기여도**: Top/Bottom 기여 종목의 포트폴리오 영향 (자본 손익 vs 배당 손익 구분)
   - **시장/국가 노출도**: 한국(KOSPI) vs 미국(S&P 500) 비중에 따른 지수 영향
   - **포트폴리오 리스크 및 목표 변동성 배수 점검**: 현재 활성 국면과 `investment-principles` 문서의 `1Y 목표 변동성 배수` 밴드 및 하단 신호등 기준을 바탕으로 1Y 메인 변동성 배수·Max MDD, 1M 단기 완충력, Top Risk 참고 원인 및 방어 완충 자산 역할을 정성적으로 분석
   - **원칙 준수 및 매매 행태**: 미복기 거래 내역(`get_transactions`) 대조
7. **예비 진단 브리핑 및 첫 번째 질의**:
   - 하단 출력 템플릿 규격에 맞춰 `[다기간 벤치마크 성과 비교]` 표, `[보유 종목 다기간 성과 및 기여도 요약]` 표, `[포트폴리오 변동성 및 리스크 요약]`(한눈에 보기 + 표 2종) 출력
   - 5대 레이어 원인 분석 브리핑 후, 2단계 진입을 위한 첫 번째 Grill-Me 질문 단 1건을 출력하고 사용자 답변 대기
- **완료 검증 조건 (Checkable Completion Criteria)**:
  - [ ] `audit_journal`, `theses/` 및 미참조 월간·시황·종목 주간 리포트를 로드하고 가설 미등록 종목 유무를 식별했는가?
  - [ ] `get_benchmark_attribution`, `get_asset_ratios`, `get_market_history`, `get_portfolio_volatility(period="1Y")`, `get_portfolio_volatility(period="1M")`를 정상 호출했는가?
  - [ ] 출력 템플릿 형식의 성과·종목·변동성 요약 표와 첫 번째 Grill-Me 질문 1건이 온전히 출력되어 입력을 대기 중인가?

---

### [2단계] 심리·장세 판단 및 자산 배분 인터뷰 (Grill-Me)
1. **사용자 답변 대조 및 피드백 (1질의 1답)**
2. **다기간 성과 및 알파(Alpha) 연계 질의**:
   - 🟢 `Alpha > 0` (시장 상회): 특정 급등주 쏠림 여부 점검 및 과열 국면 분산/현금 리밸런싱 계획 질의
   - 🔴 `Alpha < 0` (시장 하회): 부진 종목(Detractors) 쏠림, 코어 부족, 공포 투매 여부 질의
3. **부진 종목 모멘텀 및 가설 훼손 여부 질의**:
   - 최근 급락 종목의 `theses/{TICKER}_*` 가설 훼손 여부 및 비중 조절 계획 질의
4. **시장 센티먼트 및 동적 리밸런싱 준수 점검**:
   - MDD 및 VIX 수치를 `investment-principles` 문서의 동적 리밸런싱 기준과 대조하여 전략 질의
5. **목표 변동성 배수(`1Y`) 조건부 질의**:
   - `investment-principles` 문서의 현재 활성 국면별 `1Y 목표 변동성 배수` 밴드 및 하단 신호등 기준 **🔴 해당 시 필수 1질의 1답**, **🟡 해당 시 선택 1질의 1답**으로 밴드 이탈 원인(코어:알파 또는 코어 내 S&P 500:나스닥 비중) 및 조절 의향을 점검 (🟢 적정 시 생략 가능, 개별 종목 흔들림 기여도는 원인 파악 참고 지표로만 활용)
- **완료 검증 조건 (Checkable Completion Criteria)**:
  - [ ] Alpha 원인, 부진 종목 가설 훼손 여부, 시장 센티먼트에 대해 1질의 1답 인터뷰를 완결했는가?
  - [ ] `1Y` 목표 변동성 배수 점검 결과(🟢 적정 판단 또는 조건부 1질의 1답 수행)를 명시했는가?
  - [ ] 동적 리밸런싱 기준 부합 여부 및 차기 자산 배분 스탠스를 확정했는가?

---

### [3단계] 미복기 거래 복기 및 신규 가설 인터뷰 (Grill-Me)
1. `get_transactions`로 `LAST_AUDIT_DATE` 이후의 미복기 BUY/SELL 거래 필터링
2. 거래가 없는 경우: "미복기 거래 없음"을 확인하고 4단계로 즉시 이동
3. 거래가 있는 경우 시간순 1건씩 릴레이 인터뷰 수행:
   - **가설 및 센티먼트 검증**: 독립적 펀더멘털 가설, 당시 센티먼트, 목표 배분 부합 여부 질의
   - **소음 및 원칙 대조**: `investment-principles` 문서의 매매 간격(쿨링다운) 원칙 준수 여부 및 소음 추종 여부 검증
   - **거래 등급 부여**: 🟢 Good Trade / 🔴 Bad Trade / 🟡 Hold
4. **미등록 종목 가설 인터뷰**:
   - 최근 매수 종목 중 `theses/` 폴더에 문서가 없는 경우, **독립적 펀더멘털 가설(핵심 팩트/논리, 소음 구분, Exit 트리거)**을 즉석 인터뷰하여 신규 가설 내용을 확보
- **완료 검증 조건 (Checkable Completion Criteria)**:
  - [ ] 미복기 거래가 없음을 확인했거나, 존재하는 모든 미복기 거래에 대해 릴레이 인터뷰 및 등급(🟢/🔴/🟡) 부여를 완결했는가?
  - [ ] 신규 매수 종목이 존재하는 경우 독립적 가설(Core Thesis & Exit Trigger)을 빠짐없이 청취했는가?

---

### [4단계] AI 종합 진단 및 메타인지 피드백 브리핑
- **목적**: 복기 직후 실행 계획으로 넘어가기 전, 이번 점검 결과에 대한 AI의 종합적인 메타인지 진단 총평을 제시하여 객관적 자기인식을 확립한다.
- **진행 규칙**: 본 단계에서는 사용자에게 질문을 던지지 않고 순수 단독 브리핑으로 완결하며, 브리핑 말미에 5단계 진입 안내 문구만 출력한 뒤 사용자 확인 입력을 대기한다.
- **브리핑 구성**:
  1. **다기간 성과 및 Alpha 총평**: 포트폴리오가 시장을 상회/하회한 핵심 구조적 원인
  2. **자산 배분 정합성 진단**: `investment-principles` 문서의 목표 자산 배분 준수율과 왜곡 상태 진단
  3. **포트폴리오 리스크(변동성) 진단**: Alpha 대비 `1Y` 내재 변동성 배수(현재 활성 국면 목표 밴드 부합 여부), Max MDD 방어력, `1M` 단기 완충력, Top Risk 참고 원인 및 방어 완충 자산 역할에 대한 메타인지 피드백
  4. **매매 복기 종합 평가**: 복기된 거래들의 원칙 준수율(Good Trade vs Bad Trade 비율) 및 심리적 약점 비판적 지적
  5. **원칙 개선 핵심 제언**: 차기 운용에서 반드시 시정해야 할 핵심 원칙 권고
- **완료 검증 조건 (Checkable Completion Criteria)**:
  - [ ] 사용자 질의 없이 5개 브리핑 항목을 모두 포함한 AI 단독 브리핑이 완결되었는가?
  - [ ] 브리핑 하단에 "이 진단을 바탕으로 미래 투자 방향성과 실행 계획(Action Plan)을 논의하겠습니다" 안내가 포함되었는가?

---

### [5단계] 미래 투자 방향성 및 차기 대응 전략 협의 (Forward-Looking Grill-Me)
- **목적**: 4단계 AI 진단 피드백을 기반으로, 다음 점검까지의 구체적이고 실행 가능한 투자 계획을 1:1 인터뷰로 확정한다.
- **핵심 협의 항목**:
  1. **자산 배분 및 변동성 조정 계획 (Target Allocation & Volatility)**:
     - 왜곡된 비중을 정상화하기 위한 구체적 목표 비율 및 조정 시기
     - `1Y` 변동성 배수가 `investment-principles` 문서의 활성 국면 목표 밴드를 벗어난 경우, 해당 문서에 정의된 변동성 조절 수단과 실행 우선순위를 적용해 실행 계획을 합의
  2. **종목별 대응 및 매매 트리거 조건 (Stock-Specific Triggers)**:
     - 보유 종목별 향후 스탠스 및 구체적 트리거 조건 확정
  3. **차기 점검까지의 행동 수칙 (Do's & Don'ts)**:
     - `investment-principles` 문서의 쿨링다운 원칙 준수, 금기 매매, 대기 조건 명시
- **완료 검증 조건 (Checkable Completion Criteria)**:
  - [ ] 목표 자산 배분, `1Y` 목표 변동성 배수 밴드 이탈 시 조정 계획(적정 시 생략), 종목별 트리거 조건, 차기 점검까지의 행동 수칙이 구체적 수치로 합의되었는가?

---

### [6단계] 통합 보고서, 저널, 종목별 가설(Thesis) Google Docs 갱신 및 생성
1. **회차별 상세 보고서 생성 (`audits/reports` 폴더 `1FLsfuoJQP2BfHFZHCD7utgCdfjw3Dmdp`)**:
   - 임시 마크다운 작성 후 `gdocs mutate import-md <파일> --folder 1FLsfuoJQP2BfHFZHCD7utgCdfjw3Dmdp --title "YYYYMMDD_HHMMSS" --render-math=false`로 Google Docs 생성 (생성 후 임시 파일 삭제)
   - 포함 내용: 현재 활성 전략, 하단 출력 템플릿 규격 표 3종(벤치마크 성과, 보유 종목 성과·기여도, `[포트폴리오 변동성 및 리스크 요약]`), 종목 가설 상태, 복기 거래 내역 및 등급, **미래 투자 방향성 및 실행 계획(Action Plan)**
2. **마스터 저널 갱신 (`audit_journal` `1F9T67a7iHq-BIaMcHnAy3LAHYG1aNumGE3F3SLRwBUI`)**:
   - `gdocs mutate` (`sed`/`batch`/`import-md --update`)로 업데이트:
   - 최상단 `# 현재 활성 전략 및 향후 대응 계획 (Active Strategy & Action Plan)` 섹션 최신화
   - `### [다기간 벤치마크 성과 비교]`, `### [보유 종목 다기간 성과 및 기여도 요약]`, `### [포트폴리오 변동성 및 리스크 요약]` 최신 데이터로 교체
   - `# 회차별 감사 및 복기 이력 (Audit History)` 최상단에 이번 회차 요약 블록 누적 삽입 (하단 3장 1줄 리스크 요약 포함)
3. **종목별 가설 문서 갱신 및 신규 생성 (`theses` 폴더 `1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy`)**:
   - 5단계에서 합의된 포지션 관리/트리거 내용을 해당 `{TICKER}_{종목영문명}` Google Doc의 `## 3. 포지션 관리 및 미래 실행 계획` 및 `## 5. 회차별 가설 갱신 및 복기 이력`에 반영
   - 신규 종목의 경우 `theses_index` 템플릿에 맞추어 `{TICKER}_{종목영문명}` Google Doc을 `theses/` 폴더(`1YuS13GpCVeFExHvqczwSfgNnFV-5RWTy`)에 신규 생성하고 `theses_index` 목록에 링크 추가
- **완료 검증 조건 (Checkable Completion Criteria)**:
  - [ ] `audits/reports` 폴더에 회차별 상세 Google Doc이 정상 생성되었는가?
  - [ ] `audit_journal` 상단 전략·표 3종 및 하단 이력이 온전히 갱신되었는가?
  - [ ] 관련된 `theses/` 가설 Google Docs의 액션플랜 및 이력이 정확히 업데이트되었는가?

---

### [7단계] 최종 브리핑 및 워크플로우 종료
- 이번 감사 결과 확정된 핵심 Action Plan(자산배분 목표, 종목별 트리거, 다음 매매 가능일)과 생성·갱신된 Google Docs 링크를 요약 안내하고 워크플로우를 종료한다.
- **완료 검증 조건 (Checkable Completion Criteria)**:
  - [ ] 확정된 Action Plan 핵심 3대 수칙이 사용자에게 명확히 전달되었는가?
  - [ ] 생성된 보고서 및 갱신된 저널/가설 문서의 Google Docs 링크가 제공되었는가?

---

## 출력 표 템플릿 및 판정 기준

1단계 예비 진단 브리핑 및 6단계 상세 보고서·마스터 저널(`audit_journal`) 기록 시 아래 규격을 따른다.

### 1. `[보유 종목 다기간 성과 및 기여도 요약]`

#### 작성 3대 원칙 (기본 `1M · YTD` 병기)
1. **자본 수익과 배당/세금 수익 분리**: 순수 주가 변동에 따른 자본 손익/수익률(`capital_pnl`, `capital_return`)과 세후 배당/이자 손익(`dividend_pnl`)을 구분 표기한다.
2. **미국 종목(USD) 기본 통화 및 KRW 환산 보조 병기**: 미국 주식은 순수 USD 손익을 기본 표기하고 원화 환산액(`*_krw`)을 병기한다 (예: `+$150 (₩202,500) / +3.10%`).
3. **전량 매도(`CLOSED`) 종목 누락 방지**: 분석 기간 중 전량 매도되어 기준일 현재 보유 수량이 0주인 종목도 `CLOSED (0.0%)`로 상태를 명시하고 표에 포함한다.

#### 출력 예시
```markdown
| 구분 | 종목명 (티커) | 상태 (비중) | 1M 자본손익 (수익률) | 1M 배당손익 | 1M 총기여도 | YTD 자본손익 (수익률) | YTD 배당손익 | YTD 총기여도 | 가설 문서 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Top 기여 (1M)** | TLT (미국장기채) | HOLDING (6.72%) | +$150 (₩202,500) / +3.10% | +$50 (₩67,500) | **+0.28%p** | -$200 (₩270,000) / -4.20% | +$120 (₩162,000) | -0.15%p | 안전자산 |
| **Top 기여 (1M)** | PFE (화이자) | HOLDING (3.74%) | +$180 (₩243,000) / +6.20% | +$25 (₩33,750) | **+0.26%p** | +$600 (₩810,000) / +20.50% | +$110 (₩148,500) | +0.91%p | 배당/가치 |
| **Top 부진 (1M)** | SK하이닉스 (`000660`) | HOLDING (7.73%) | -150만 / -22.28% | +5만 | **-1.86%p** | +890만 / +115.49% | +15만 | +8.93%p | `000660_SK_Hynix` |
| **Top 부진 (YTD)** | KODEX 200 (`069500`) | **CLOSED (0.0%)** | 0원 / 0.0% | 0원 | 0.0%p | -50만 / -10.00% | 0원 | **-0.69%p** | 가설 미등록 (손절 청산) |
```

### 2. `[포트폴리오 변동성 및 리스크 요약]`

#### MCP 반환 필드 매핑
- **일 ±금액 / 비율**: `portfolio.daily_volatility_krw`, `portfolio.daily_volatility_pct`
- **벤치마크 대비 배수**: `portfolio.sp500_ratio`, `portfolio.nasdaq_ratio`, `portfolio.kospi_ratio`
- **종목별 쏠림 / 기여도**: `top_risk_contributors`의 `weight`, `annualized_volatility`, `volatility_share`, `risk_weight_ratio`
- **방어 완충 자산**: `assets` 중 `volatility_share < 0`인 종목 (해당 종목이 존재할 때만 `🛡️ 방어 완충` 줄을 표시)

#### 출력 템플릿
```markdown
> **한눈에 보기**: 평소 1년(1Y) 기준 하루 평균 **±371만 원(±0.89%)** 출렁이며, **S&P 500 대비 0.99배**입니다. (최근 1M 단기 기준 1.12배 · ±420만 원)
> - **국면 목표 밴드 대비**: 🟢 **평시 목표 밴드 내 적정** (`investment-principles` 활성 국면 기준)
> - **주요 흔들림 원인 (1Y 참고)**: **SK하이닉스·삼성전자 2종목(자산 비중 12.7%)**이 계좌 전체 흔들림의 **64.5%**를 차지 중
> - **방어 완충**: 🛡️ **Coca-Cola(`KO`)**가 변동성을 **-1.0%** 낮춰주는 완충 역할 수행

#### 1) 시장 대비 흔들림 비교 (1Y 메인 · 1M 단기 참고)

| 구분 | 평소 1년 (1Y · 메인) | 최근 1년 최대 낙폭 | 최근 1개월 (1M · 참고) | 최근 1개월 최대 낙폭 | 상태 (1Y 기준) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **내 포트폴리오** | **14.19%** *(일 ±0.89%)* | **-16.22%** | **16.05%** *(일 ±1.01%)* | **-7.40%** | 🟢 S&P 500 대비 0.99배 |
| S&P 500 | 14.28% | -11.68% | 14.30% | -6.73% | 내 계좌가 **0.99배** 출렁임 |
| NASDAQ | 20.27% | -18.26% | 19.80% | -9.20% | 내 계좌가 **0.70배** 출렁임 |
| KOSPI | 57.59% | -48.46% | 42.10% | -16.50% | 내 계좌가 **0.25배** 출렁임 |

#### 2) 내 계좌를 가장 크게 흔드는 종목 (Top 5 · 1Y 참고)

| 순위 | 종목명 (티커) | 자산 비중 | 개별 변동성 (1Y) | 계좌 흔들림 차지 비중 | 비중 대비 쏠림 |
| :---: | :--- | :---: | :---: | :---: | :---: |
| 1 | SK하이닉스 (`000660`) | 6.42% | 92.99% | **35.65%** | 5.55배 |
| 2 | 삼성전자 (`005930`) | 6.26% | 78.49% | **28.80%** | 4.60배 |
| 3 | Alphabet (`GOOGL`) | 10.04% | 33.92% | **11.73%** | 1.17배 |
| 4 | KODEX 미국S&P500 (`379800`) | 9.42% | 14.05% | 5.49% | 0.58배 |
| 5 | Vanguard S&P 500 (`VOO`) | 9.27% | 14.38% | 5.04% | 0.54배 |

※ **계좌 흔들림 차지 비중**: 내 계좌 전체 변동성을 100%로 볼 때 해당 종목이 차지하는 몫 / **비중 대비 쏠림**: 흔들림 비중 ÷ 자산 비중
```

#### 신호등(🔴/🟡/🟢) 판정 기준 (SSOT: `investment-principles` `1N40Fhd0S0r2z0dDknzzf1lv1w_gwO49b_pZy9IO_sY4`)
- 세부 국면별 목표 변동성 배수 수치는 `investment-principles` 문서에 단일 정의하며, 본 템플릿은 현재 활성 국면의 **`1Y 목표 변동성 배수` 밴드(`[하한, 상한]`)**를 참조해 `portfolio.sp500_ratio`(**1Y 기준**)를 판정한다:
  - 🟢 `밴드 내 (하한 이상 ~ 상한 이하)`: 현재 국면 적정 체급
  - 🟡 `하한 미달` (과도한 보수·베타 부족) 또는 `상한 초과 ~ 상한 + 0.10배 이하` (소폭 확대 관찰)
  - 🔴 `상한 + 0.10배 초과`: 국면 허용치 이탈 고변동성 경계 (조정 검토 필수)
- **표 2(개별 종목 흔들림 비중)**는 원인 파악용 참고 지표로만 활용한다.

### 3. `audit_journal` 감사 이력 1줄 리스크 요약 형식
- `1Y 연율화 변동성(일 ±금액, S&P 500 대비 배수) / Max MDD · 1M 단기 배수 참고 · Top Risk 참고`
- 예시: `1Y 14.19% (일 ±371만 원, S&P 500 대비 0.99배) / Max MDD -16.22% · 1M 1.12배 · Top Risk 참고 SK하이닉스(35.65%)+삼성전자(28.80%)=64.45%`
