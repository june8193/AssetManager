# 02 — 종목 실적·재무 조회 MCP 도구 구현

**Spec:** [spec.md](../spec.md)

**What to build:** 한·미 개별 주식의 차기 실적발표 예정일과 최근 분기 4대 핵심 재무 지표 및 ETF 메타 정보를 구조화해 조회하는 공용 서비스를 구축하고, 원격 MCP 서버에 읽기 전용 도구 `get_stock_fundamentals`를 등록하여 단위 검증까지 완료한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 국내 6자리 종목코드 입력 시 `.KS` 우선 조회 후 `.KQ` 자동 폴백을 포함한 한·미 티커 해석 로직을 공용 서비스로 구현한다.
- [ ] 일반 주식(`quote_type != "ETF"`)에 대해 차기 실적발표일, 최근 분기 매출·영업이익·순이익·FCF(미제공 시 `OCF - |CapEx|` 산출), YoY/QoQ 증감률, 통화별 포맷 문자열(`formatted`)과 원시 수치(`value`)를 스펙 스키마대로 반환한다.
- [ ] ETF(`quote_type == "ETF"`) 입력 시 재무제표 조회 없이 카테고리·운용보수(%)·순자산(AUM)·배당수익률(%) 메타 정보를 반환하며, 결측(NaN)·누락 필드 발생 시 크래시 없이 안전하게 기본 안내값을 반환한다.
- [ ] 동기 `yfinance` 호출을 워커 스레드(`asyncio.to_thread`)로 격리하고, `get_stock_fundamentals`를 MCP 읽기 전용 도구(`readOnlyHint=True`, `viewer` 허용, 예외 시 `{"error": "..."}` 반환)로 등록한다.
- [ ] 서비스 공개 함수 심 및 MCP 도구 호출 심 단위 테스트가 모두 통과한다.
