# 02 — 증권 스냅샷 백엔드 정산·저장 엔진의 전 거래 유형 지원 및 평가액 정합성 보완

**Spec:** [spec.md](../spec.md)

**What to build:** 증권 계좌 스냅샷 정산 계산(`calculate_brokerage`)과 통합 저장(`save_unified`, `save_brokerage`)이 신규 `BUY`, `SELL`, `INTEREST`(종목 배당 포함), `TAX`(종목 배당세 포함), `EXCHANGE`, `TRANSFER`, `DEPOSIT`, `WITHDRAW` 거래의 자산·수량·단가·환전 정보를 원장에 정확히 반영하고, 정산 시점 비현금 평가액과 기간수익이 최종 저장 결과와 일치하도록 구현한다.

**Blocked by:** `01-interest-domain-and-amount-only-transactions`

**Status:** ready-for-agent

- [ ] 증권 정산 계산 API가 자산 마스터 맵을 전달해 신규 거래를 원장 리플레이함으로써 `BUY`/`SELL` 현금 증감, `EXCHANGE` 출발·도착 통화 증감, `INTEREST`/`TAX`/`DEPOSIT`/`WITHDRAW`/`TRANSFER` 현금 증감을 정확히 `theoretical_krw`/`theoretical_usd`에 반영한다.
- [ ] 증권 정산 계산 API의 비현금 평가액 산출이 기존 DB 보유 포지션에 신규 `BUY`/`SELL` 수량 변동을 합산하고 신규 편입 종목의 현재가까지 반영하여, 정산 시점의 `total_valuation`과 `period_profit`이 최종 통합 저장 후 스냅샷 결과와 일치한다.
- [ ] 증권 스냅샷 저장 로직이 `asset_id > 0`인 신규 거래의 자산 식별자, `target_asset_id`, `quantity`, `price`, `exchange_rate`를 통화 기준 현금 자산으로 덮어쓰지 않고 거래 서비스 검증 규칙을 거쳐 원장에 저장한다(`asset_id == 0` 레거시 요청에 대해서만 `KRW`/`USD` 폴백 유지).
- [ ] 비현금 자산의 `INTEREST`/`TAX` 저장 시 `quantity == 0`이 `total_amount`로 덮어써지지 않고 `quantity=0` 그대로 저장되며, `TRANSFER`는 기존처럼 출발 `WITHDRAW` + 도착 `DEPOSIT` 원자적 쌍으로 생성된다.
- [ ] 정산·저장 요청에 현금 전용 유형 + 비현금 자산 또는 환전 도착 통화 누락 등 불변식 위반 거래가 포함되면 적절한 클라이언트 오류(`400`/`422`)로 거부된다.
- [ ] 사전 합의된 백엔드 증권 정산·통합 저장 API 및 엔진 심 테스트가 모두 통과한다.
