# Spec: 인프로세스 MCP 어댑터 오류 수정 및 전체 22개 도구 회귀 테스트

## Problem Statement (문제 정의)

원격 Streamable HTTP `/mcp` 엔드포인트는 루프백 HTTP 요청 없이 백엔드 도메인 서비스를 직접 호출하기 위해 `InProcessAssetQueryAdapter`를 사용합니다. 그러나 현재 `InProcessAssetQueryAdapter`가 실제 백엔드 서비스·캘린더·프로바이더의 계약과 어긋나 다음과 같은 문제가 발생하고 있습니다.

1. **존재하지 않는 메서드 호출로 인한 `AttributeError` 5건**
   - `check_market_holiday`: 존재하지 않는 `MarketCalendar.is_holiday`를 호출하고, `date` 생략 시 국가별 타임존이 아닌 서버 기본 `datetime.date.today()`를 사용합니다.
   - `get_market_history`: 존재하지 않는 `provider.get_market_history_bulk`를 호출합니다.
   - `get_stock_prices` (`get_stock_history` MCP 도구): 존재하지 않는 `provider.get_stock_prices`를 호출합니다.
   - `get_portfolio_volatility`: 존재하지 않는 `RiskService.get_portfolio_volatility`를 호출합니다.
   - `get_benchmark_attribution`: 존재하지 않는 `BenchmarkService.get_benchmark_attribution`을 호출합니다.
2. **연쇄 지표 누락**
   - `get_asset_ratios` 및 `get_portfolio_status` MCP 도구는 내부에서 `_append_volatility_metrics`를 통해 `get_portfolio_volatility`를 호출하고 예외를 무시합니다. 이로 인해 인프로세스 MCP 경로에서는 두 도구의 응답에서도 변동성 요약 지표(`portfolio_volatility`, `daily_volatility_pct`, `sp500_volatility_ratio`)가 조용히 누락됩니다.
3. **HTTP 라우터 대비 동작 및 직렬화 타입 불일치 3건**
   - `refresh_market_prices`: 라우터는 `provider.refresh_all_market_prices(is_manual=True)`로 시장 지수·보유 자산·관심 종목 전체를 갱신하지만, 인프로세스 어댑터는 대시보드 요약만 갱신해 관심 종목과 시장 지수가 갱신되지 않습니다.
   - `get_asset_ratios`: `RatioService` 생성 시 세션 스코프 `provider`를 전달하지 않아 `provider_factory` 오버라이드가 무시됩니다.
   - `get_expenses`: `model_dump()`가 `transaction_date`, `created_at` 등을 Python `datetime` 객체 그대로 반환하여, ISO 문자열을 반환하는 `HttpAssetQueryAdapter`와 응답 타입 계약이 다릅니다.
4. **테스트 사각지대**
   - 기존 `AssetQueryPort` 계약 테스트에서 `InProcessAssetQueryAdapter`는 일부 메서드만 검증하고 있어 위 `AttributeError`와 불일치가 사전에 차단되지 못했습니다.

## Solution (해결 방안)

- `InProcessAssetQueryAdapter`의 모든 결함 메서드를 FastAPI 라우터 및 도메인 서비스의 실제 계약과 완전히 일치시켜, 원격 Streamable HTTP `/mcp` 경로와 원격 HTTP 어댑터(`HttpAssetQueryAdapter`)가 동일한 동작·검증·응답 스키마를 보장하도록 수정합니다.
- 라우터와 인프로세스 어댑터가 공유할 수 있는 순수 도메인 규칙은 중복을 최소화해 정합성을 유지합니다.
- 등록된 전체 22개 MCP 도구 및 `AssetQueryPort` 양대 어댑터 간 계약 동등성을 검증하는 회귀 테스트 스위트를 구축합니다.

## User Stories (사용자 스토리)

1. As a 원격 MCP 클라이언트 사용자, I want `check_market_holiday`를 날짜 없이 또는 특정 날짜와 함께 호출했을 때 국가(`KR`/`US`)별 현지 시간대 기준 휴장 여부와 사유를 정상적으로 조회하기를, so that 시장 개장 여부에 따른 리포트 및 판단을 오류 없이 수행할 수 있습니다.
2. As a 원격 MCP 클라이언트 사용자, I want `get_market_history`와 `get_stock_history`를 호출했을 때 지정 기간의 종가 이력과(지수 조회 시 필요하면 당일 실시간 시세까지) 종목 메타데이터를 정상적으로 조회하기를, so that 시장 지수와 개별 종목 분석을 인프로세스 MCP 경로에서도 안정적으로 수행할 수 있습니다.
3. As a 원격 MCP 클라이언트 사용자, I want `refresh_market_prices`를 호출했을 때 보유 자산뿐만 아니라 시장 지수와 관심 종목 시세까지 모두 최신화되기를, so that 수동 갱신 직후 모든 시세 조회 도구가 일관된 최신 가격을 반환합니다.
4. As a 원격 MCP 클라이언트 사용자, I want `get_portfolio_volatility`, `get_benchmark_attribution`, `get_asset_ratios`, `get_portfolio_status`를 호출했을 때 오류나 변동성 요약 지표 누락 없이 완전한 리스크·성과·비중 정보를 받기를, so that 포트폴리오 감사 및 리밸런싱 상담을 정확하게 수행할 수 있습니다.
5. As a 원격 MCP 클라이언트 사용자, I want `get_expenses`를 호출했을 때 날짜·시각 필드가 원격 HTTP 경로와 동일한 ISO 문자열 형식으로 직렬화되기를, so that MCP 클라이언트가 호출 경로와 무관하게 동일한 스키마로 소비할 수 있습니다.
6. As a 개발자, I want Streamable HTTP `/mcp`로 등록된 전체 22개 MCP 도구와 양대 어댑터의 계약 동등성이 자동 테스트로 검증되기를, so that 향후 서비스 시그니처 변경 시 인프로세스 어댑터의 회귀를 즉시 발견할 수 있습니다.

## Implementation Decisions (구현 결정사항)

- **`check_market_holiday` 계약 정렬**:
  - 국가 코드(`KR` 또는 `US`)를 대문자로 정규화·검증하고, 미지원 국가 코드는 `AssetQueryError`로 처리합니다.
  - `date_str`이 비어 있는 경우 `MarketCalendar.COUNTRY_TIMEZONES`를 이용해 해당 국가의 현지 시간대(`Asia/Seoul` 또는 `America/New_York`) 기준 오늘 날짜를 계산합니다.
  - `MarketCalendar.get_market_holiday_info(target_date, country=upper_country)`를 호출하여 `is_holiday` 및 `description`(영업일인 경우 `"영업일"`)을 `MarketHolidayResponse`로 반환합니다.
- **`get_market_history` 계약 정렬**:
  - `BenchmarkService(db, provider=provider).get_historical_prices(ticker, start_dt, end_dt)`로 티커별 과거 종가를 조회하고, 유효 종가(`close_price > 0.0`)만 필터링합니다.
  - 조회 기간에 오늘이 포함되고 오늘 날짜의 유효 종가가 없으면 `provider.get_current_price(ticker, force_update=True)`로 실시간 시세를 조회해 `last_price > 0.0`인 경우 당일 항목으로 병합합니다(실시간 조회 실패 시 경고만 남기고 기존 이력은 유지).
- **`get_stock_prices` (`get_stock_history` MCP 도구) 계약 정렬**:
  - `start_date` 및 선택적 `end_date`를 파싱하고, `start_date > end_date`인 경우 `AssetQueryError`를 발생시킵니다.
  - `Stock` 마스터 테이블 및 `provider.resolve_country`를 통해 국가(`KR`/`US`), 종목명, 시장(`KOSPI`/`US` 등)을 판별하고, 필요 시 `provider.get_stock_name`으로 조회한 국내 종목명을 반영합니다.
  - `provider.get_historical_prices(ticker=ticker, start_date=start_dt, end_date=end_dt, country=country, fill_missing=False)` 결과를 `StockPricesResponse`로 반환합니다.
- **`refresh_market_prices` 계약 정렬**:
  - `provider.refresh_all_market_prices(is_manual=True)`를 호출하여 시장 지수, 보유 자산, 관심 종목 시세를 일괄 갱신하고 성공 응답을 반환합니다.
- **`get_portfolio_volatility` 계약 정렬**:
  - `RiskService(db=db, provider=provider).get_volatility_diagnosis(period=period)`를 호출하고 `normalize_portfolio_volatility(..., period=period, top_n=top_n)`로 정규화하여 반환합니다.
- **`get_benchmark_attribution` 계약 정렬**:
  - `BenchmarkService(db, provider=provider).get_attribution_summary(as_of_date=...)`를 호출하여 반환합니다.
- **`get_asset_ratios` 계약 정렬**:
  - `RatioService(db, provider=provider)` 생성 시 세션 스코프 `provider`를 명시적으로 전달합니다.
- **`get_expenses` 직렬화 정렬**:
  - `expense_service.list_expenses(...)`의 Pydantic 응답을 `model_dump(mode="json")`으로 변환하여 날짜/시각 필드가 ISO 문자열로 직렬화되도록 보장합니다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 어댑터 내부 구현이나 프라이빗 헬퍼가 아니라, Streamable HTTP `/mcp` JSON-RPC 호출 및 `AssetQueryPort` 공개 메서드 호출의 외부 관찰 결과(응답 스키마, 필드 타입, 경계값 오류 처리, 변동성 지표 병합 여부)를 검증합니다.
- **사전 합의된 테스트 심 (Pre-agreed Testing Seams)**:
  - **Streamable HTTP `/mcp` JSON-RPC 통합 심** (`TestClient` + `FakeMarketAdapter` + 인메모리 SQLite):
    - Catches: MCP 도구 등록·인자 전달, `McpAsgiEndpoint`의 `InProcessAssetQueryAdapter` 바인딩, 서비스/프로바이더 메서드명 불일치(`AttributeError`), JSON 직렬화 오류, `get_asset_ratios`·`get_portfolio_status`의 변동성 지표 연쇄 병합 누락을 엔드투엔드로 잡아냄 / Misses: 실제 외부 API(키움 REST, Yahoo Finance) 네트워크 응답 변화 및 운영 DB 대용량 성능 이슈는 놓침.
  - **`AssetQueryPort` 양대 어댑터 계약 대조 심** (`InProcessAssetQueryAdapter` vs `HttpAssetQueryAdapter` over `httpx.ASGITransport`):
    - Catches: 인프로세스 어댑터와 HTTP 라우터 간의 반환 스키마·필드 타입(`datetime` vs ISO 문자열)·경계값 검증 차이 및 HTTP 루프백 발생 여부를 잡아냄 / Misses: MCP 프로토콜(`tools/call` 래핑) 및 인증·역할 제어·Rate Limit 미들웨어 계층의 오류는 놓침.
- **참고할 기존 테스트 패턴(Prior art)**:
  - `FakeMarketAdapter`와 인메모리 SQLite를 `FastAPI` 의존성 오버라이드로 주입해 `/mcp` 세션을 초기화하고 `tools/call`을 호출하는 패턴.
  - `httpx.AsyncClient`의 `get`/`post`를 몽키패치해 인프로세스 어댑터 실행 중 HTTP 루프백이 전혀 발생하지 않음을 단언하고, `httpx.ASGITransport` 기반 `HttpAssetQueryAdapter`와 결과를 대조하는 패턴.

## Out of Scope (범위 제외 사항)

- 새로운 MCP 도구의 추가 또는 기존 MCP 도구 이름·파라미터·응답 스키마의 하위 호환성을 깨는 변경.
- 외부 시세 어댑터(키움 REST API, Yahoo Finance) 자체의 통신 및 파싱 로직 변경.
- `get_system_logs`의 `client` 로그 타입 MCP 노출 여부 변경(기존 `error`/`output` 정책 유지).

## Further Notes (기타 참고사항)

- 백엔드 테스트는 SQLite 인메모리 락 경합을 방지하기 위해 반드시 순차 실행(`uv run pytest`)을 사용합니다.
- 모든 테스트는 격리된 인메모리/임시 환경에서 실행되며 운영 DB에 영향을 주지 않습니다.
