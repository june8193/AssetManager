# 01 — 리스크 도메인 설명 메타데이터 및 액셀·완충 전체 분류 로직 구축

**Spec:** [spec.md](../spec.md)

**What to build:** 리스크 메뉴 8개 지표의 개념·계산식 메타데이터 및 AI 질문용 복사 텍스트 생성 로직과, S&P 500 변동성 기준 상호 배타적 액셀/완충 자산 전체 분류 및 총 비중·총 기여도 합계 산출 로직을 단일 도메인 원천으로 구축합니다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

## Acceptance criteria

- [ ] 8개 핵심·보조 지표(`portfolio_vol`, `daily_vol`, `market_ratio`, `index_vol`, `asset_vol`, `vol_share`, `mdd_defense`, `accel_buffer`)의 `{ title, concept, formula }` 메타데이터가 정의되어 있다.
- [ ] 개인 수치 없이 `[항목명]\n개념: ...\n계산 방법: ...` 형태로 클립보드 복사 텍스트를 생성하는 순수 함수가 동작하며, 미정의 키 입력 시 안전하게 처리된다.
- [ ] 액셀 자산 분류 함수가 비현금·보유 비중 양수·연율화 변동성 >= S&P 500 변동성 조건으로 전체 종목을 필터링하고 기여도 내림차순으로 정렬한다(`Top 3` 제한 없음).
- [ ] 완충 자산 분류 함수가 현금 또는 보유 비중 양수·연율화 변동성 < S&P 500 변동성 조건으로 필터링하고 현금을 최상단에 고정한 뒤 비중 내림차순으로 정렬한다.
- [ ] 시뮬레이션 모드 옵션(`useSimulated`) 활성화 시 `sim_weight`와 `sim_volatility_share`를 기준으로 분류·정렬하며, 두 그룹 모두 `totalWeight`와 `totalShare` 합계를 정확히 반환한다.
- [ ] 리스크 도메인 단위 테스트가 위 경계값(변동성 == S&P 500, 비중 0, 현금 포함, 시뮬레이션 갱신)과 복사 포맷을 모두 검증하고 통과한다.
