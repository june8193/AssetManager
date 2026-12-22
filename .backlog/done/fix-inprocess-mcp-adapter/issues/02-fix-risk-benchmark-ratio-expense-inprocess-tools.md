# 02 — 인프로세스 리스크·벤치마크·비중·지출 도구 수정

**Spec:** [spec.md](../spec.md)

**What to build:** `InProcessAssetQueryAdapter`의 `get_portfolio_volatility`, `get_benchmark_attribution`, `get_asset_ratios`, `get_expenses`를 실제 도메인 서비스 계약 및 HTTP 어댑터 직렬화 계약에 맞게 수정하고, `get_asset_ratios`·`get_portfolio_status`의 연쇄 변동성 요약 지표 병합까지 정상 동작하도록 구현합니다.

**Blocked by:** None — can start immediately

**Status:** resolved

- [ ] `get_portfolio_volatility`: `RiskService(db=db, provider=provider).get_volatility_diagnosis(period=period)`를 호출하고 정규화된 변동성 진단 응답을 반환합니다.
- [ ] `get_benchmark_attribution`: `BenchmarkService(db, provider=provider).get_attribution_summary(as_of_date=...)`를 호출하여 기준일 전달 포함 정상 동작을 보장합니다.
- [ ] `get_asset_ratios`: `RatioService(db, provider=provider)` 생성 시 세션 스코프 `provider`를 주입하여 `provider_factory` 오버라이드가 일관되게 적용되도록 수정합니다.
- [ ] `get_asset_ratios` 및 `get_portfolio_status` MCP 도구 호출 시 `_append_volatility_metrics`를 통해 `portfolio_volatility`, `daily_volatility_pct`, `sp500_volatility_ratio` 지표가 누락 없이 병합됨을 통합 테스트로 검증합니다.
- [ ] `get_expenses`: `expense_service.list_expenses` 결과를 `model_dump(mode="json")`으로 직렬화하여 `transaction_date`, `created_at` 등이 `HttpAssetQueryAdapter`와 동일하게 ISO 문자열로 반환됨을 검증합니다.
- [ ] `uv run pytest` 관련 테스트가 통과합니다.
