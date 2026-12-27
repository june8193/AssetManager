# 01 — 키움 종합거래내역(kt00015) 연속조회 페이지네이션 지원

**Spec:** [spec.md](../spec.md)

**What to build:** 비동기 키움 클라이언트(`AsyncKiwoomClient`)가 응답 본문과 정규화된 응답 헤더를 함께 반환하는 계약을 제공하고, `KiwoomTransactionService`의 종합거래내역(`kt00015`) 조회가 `cont-yn`/`next-key` 연속조회 루프를 통해 20건 초과 다중 페이지 거래내역을 누락 없이 수집하도록 구현한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] `AsyncKiwoomClient`에 응답 JSON과 소문자 키 기준 응답 헤더 딕셔너리를 함께 반환하는 `post_with_headers` 메서드를 추가하고, 기존 `post` 메서드의 시그니처·반환값·429/5xx 지수 백오프 재시도 동작을 그대로 유지한다.
- [ ] 응답 객체의 `headers`가 실제 매핑이 아니거나 문자열이 아닌 테스트 목(Mock) 환경에서도 예외 없이 안전하게 빈 헤더로 처리되어 기존 단위 테스트가 깨지지 않는다.
- [ ] 종합거래내역(`kt00015`) 조회가 초기 요청에 `cont-yn: "N"`, `next-key: ""`를 전송하고, 응답 헤더의 `cont-yn == "Y"` 및 비어 있지 않은 문자열 `next-key`가 있는 동안 다음 페이지를 이어서 요청해 모든 `trst_ovrl_trde_prps_array` 항목을 순서대로 병합한다.
- [ ] 연속조회 페이지 전환 시 요청 간 스로틀링(`_throttle`)을 적용하고, `return_code` 실패 시 즉시 중단하며 최대 페이지 상한(`max_pages = 20`)으로 무한루프를 방지한다.
- [ ] `AsyncKiwoomClient.post_with_headers` 심 및 `KiwoomTransactionService.sync_transactions` 심에서 2~3페이지 연속조회 병합, `cont-yn: N` 정상 종료, `max_pages` 상한, 페이지 간 스로틀링을 검증하는 테스트가 통과한다.
