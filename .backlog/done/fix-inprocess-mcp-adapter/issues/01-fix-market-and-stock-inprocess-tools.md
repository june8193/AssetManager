# 01 — 인프로세스 시장·종목·시세 최신화 도구 수정

**Spec:** [spec.md](../spec.md)

**What to build:** `InProcessAssetQueryAdapter`의 `check_market_holiday`, `get_market_history`, `get_stock_prices`, `refresh_market_prices`를 FastAPI 라우터 및 도메인 서비스의 실제 계약과 일치시켜, 원격 Streamable HTTP `/mcp` 경로에서 해당 도구들이 `AttributeError`나 누락 없이 정상 동작하도록 구현합니다.

**Blocked by:** None — can start immediately

**Status:** resolved

- [ ] `check_market_holiday`: 국가 코드(`KR`/`US`)를 검증하고, `date` 생략 시 `MarketCalendar.COUNTRY_TIMEZONES` 기준 현지 날짜를 산출한 뒤 `MarketCalendar.get_market_holiday_info`를 호출해 휴장 여부와 사유(`영업일` 포함)를 반환합니다.
- [ ] `get_market_history`: `BenchmarkService.get_historical_prices`로 유효 종가(`> 0.0`)를 조회하고, 조회 기간에 오늘이 포함되며 당일 종가가 없는 경우 `provider.get_current_price(ticker, force_update=True)`로 당일 시세를 병합합니다.
- [ ] `get_stock_prices` (`get_stock_history` MCP 도구): `start_date > end_date` 경계값을 검증하고, `Stock` 마스터 및 `provider.resolve_country`로 국가·종목명·시장을 판별한 뒤 `provider.get_historical_prices(..., fill_missing=False)`를 조회해 `StockPricesResponse`를 반환합니다.
- [ ] `refresh_market_prices`: `provider.refresh_all_market_prices(is_manual=True)`를 호출하여 시장 지수·보유 자산·관심 종목 시세 전체가 갱신되도록 수정합니다.
- [ ] 사전 합의된 테스트 심(`FakeMarketAdapter` + 인메모리 SQLite)을 통해 위 4개 경로의 정상 응답 및 주요 경계값(US 타임존 기본 날짜, 당일 시세 병합, 미지원 국가·역전된 기간 입력)을 검증하고 `uv run pytest` 관련 테스트가 통과합니다.
