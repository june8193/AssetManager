# 02 — 대시보드·스냅샷·리스크 모듈의 심화된 평가 코어 전환

**Spec:** [spec.md](../spec.md)

**What to build:** 대시보드·스냅샷·리스크 모듈이 중복 환율·시세 해석과 교차 모듈 결합을 버리고 심화된 `PortfolioValuation` 단일 인터페이스를 소비하도록 전환한다.

**Blocked by:** `01-valuation-core-fx-and-price-resolution`

**Status:** ready-for-agent

- [ ] 대시보드 요약 실행 시 원장 리플레이가 1회만 수행되며 요약 지표·계좌·티커 결과가 기존과 동일하다.
- [ ] 스냅샷 엔진이 대시보드 모듈을 인스턴스화하지 않고 심화된 `PortfolioValuation`과 주입된 `MarketDataProvider`만 사용한다.
- [ ] 리스크 모듈의 `price_map={}` 우회 및 비현금 종목 개별 현재가 폴백 루프가 제거되고 일괄 평가 결과를 소비한다.
- [ ] 대시보드·스냅샷·리스크 핵심 지표 정합성 테스트 및 `uv run pytest` 전체가 통과한다.
