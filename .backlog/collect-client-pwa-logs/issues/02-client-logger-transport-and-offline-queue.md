# 02 — 클라이언트 로거 전송 엔진 및 오프라인 큐 구현

**Spec:** [spec.md](../spec.md)

**What to build:** PC 및 모바일 PWA 환경에서 경량·비블로킹으로 동작하는 클라이언트 로거 모듈을 구현하여, 기기/PWA 컨텍스트 자동 부착, 중복 억제, 배치 전송, 페이지 이탈 시 `keepalive` 플러시, 그리고 `localStorage` 오프라인 큐 재전송까지 HTTP 경계에서 검증 가능한 상태로 완성한다.

**Blocked by:** 01-client-log-ingestion-and-viewer

**Status:** ready-for-agent

- [ ] 로그 이벤트 기록 시 `device_type`(`pc`/`mobile`/`tablet`), `display_mode`(`pwa`/`browser`), OS/브라우저 요약, 앱 버전, 현재 URL 경로, 익명 기기 ID를 자동으로 부착하고 메시지와 상세/스택 문자열 길이를 안전 상한(메시지 500자, 상세 2,000자)으로 절단한다.
- [ ] 평상시에는 메모리 버퍼만 사용하고 버퍼에 로그가 적재된 경우에만 플러시 타이머를 가동하며(idle 상태 타이머 0개), 동일 시그니처(카테고리+메시지)의 에러는 10초 윈도우 내 중복 억제를 적용한다.
- [ ] `ERROR` 레벨 로그는 짧은 지연 후 빠르게 플러시하고, `visibilitychange(hidden)` 또는 `pagehide` 이벤트 발생 시 `keepalive: true` 옵션으로 잔여 버퍼를 즉시 전송한다.
- [ ] 오프라인 상태이거나 일시적 전송 실패(네트워크 오류, 5xx, 429) 발생 시 `localStorage` 오프라인 큐(최대 100건, 오래된 순 drop, 24시간 TTL)에 보관한 뒤 `online` 이벤트 또는 다음 정상 전송 시 자동 재전송한다.
- [ ] `401 Unauthorized` 응답 수신 시에는 오프라인 큐에 적재하지 않고 폐기하며, `/api/client-logs` 전송 자체의 실패는 절대 재로깅하지 않아 무한 루프를 원천 차단한다.
- [ ] `Vitest` + `installFakeFetch` 기반 HTTP 경계 테스트로 배치 플러시, 중복 억제, `keepalive` 이탈 전송, 오프라인 큐 상한/만료/온라인 재전송, `401` 및 자체 오류 무한 루프 차단을 모두 검증한다.
