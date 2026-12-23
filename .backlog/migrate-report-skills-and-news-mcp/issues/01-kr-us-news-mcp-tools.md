# 01 — 국내·미국 뉴스 검색 MCP 도구 2종 구현

**Spec:** [spec.md](../spec.md)

**What to build:** 기사 HTML 원문 추출과 국내(네이버 Open API)·미국(Yahoo Finance) 시장 및 종목 뉴스 검색 공용 서비스를 구축하고, 원격 MCP 서버에 읽기 전용 도구 `search_kr_news` 및 `search_us_news`를 등록하여 비동기 호출과 단위 검증까지 완료한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] HTML 본문 셀렉터, `<p>` 문단 폴백, 메타 디스크립션 폴백 및 병렬 비동기 추출(`fetch_articles_bodies`)을 지원하는 공용 원문 추출 서비스를 구현한다.
- [ ] 국내 뉴스 검색 서비스(`search_kr_news`)가 네이버 API 429 백오프 재시도, `date`/`days` 날짜 필터 및 조기 종료, 파라미터 검증·클램핑(`display` 1~50, `max_chars` 상한), 스펙에 정의된 JSON 응답 형식을 준수하도록 구현한다.
- [ ] 미국 뉴스 검색 서비스(`search_us_news`)가 `yfinance` 동기 호출을 워커 스레드(`asyncio.to_thread`)로 격리하고, `Ticker.news`→`Search` 폴백, 중복 제거·최신순 정렬, `days` 필터, 비동기 원문 추출 직접 `await` 호출, 스펙에 정의된 JSON 응답 형식을 준수하도록 구현한다.
- [ ] `search_kr_news` 및 `search_us_news`를 MCP 읽기 전용 도구(`readOnlyHint=True`, `viewer` 허용, 예외 시 `{"error": "..."}` 반환)로 등록한다.
- [ ] 서비스 공개 함수 심 및 MCP 도구 호출 심 단위 테스트가 모두 통과한다.
