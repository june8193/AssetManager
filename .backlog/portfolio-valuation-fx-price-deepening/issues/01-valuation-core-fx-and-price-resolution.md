# 01 — PortfolioValuation 환율·일괄 시세 해석 내장

**Spec:** [spec.md](../spec.md)

**What to build:** `PortfolioValuation` 내부에 기준일 USD/KRW 환율 해석 정책(DB 우선·선택적 실시간 폴백·기본값)과 보유 종목 일괄 현재가·종가 폴백 해석을 내장해 단일 평가 모듈의 깊이를 높인다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 기준일 DB 환율 존재/부재, 실시간 프로바이더 폴백 허용/비허용, 기본값 폴백 케이스가 `PortfolioValuation` 공개 인터페이스에서 일관되게 동작한다.
- [ ] 비현금 보유 종목 일괄 시세 조회 및 현재가 실패 시 직전 유효 종가 폴백이 평가 코어 내부에서 처리된다.
- [ ] 기존 호출자 호환을 유지하면서 신규 계약 테스트와 전체 백엔드 순차 테스트(`uv run pytest`)가 통과한다.
