# 03 — 전역 에러·API 실패·PWA 진단 훅 연결 및 E2E 검증

**Spec:** [spec.md](../spec.md)

**What to build:** 앱 진입점, API 클라이언트, React 루트 트리에 클라이언트 로거를 연결하여 런타임 예외·미처리 Promise·React 크래시·API 실패·PWA/Service Worker/네트워크 전환 이벤트를 자동 수집하고, 실제 개발 서버 E2E에서 클라이언트 오류가 시스템 로그 뷰어에 표시됨을 검증한다.

**Blocked by:** 02-client-logger-transport-and-offline-queue

**Status:** ready-for-agent

- [ ] 전역 `window.onerror` 및 `unhandledrejection` 리스너를 등록해 예기치 않은 JS 런타임 오류와 미처리 Promise 거부 예외를 스택 정보와 함께 자동 수집한다.
- [ ] 앱 최상위에 React `ErrorBoundary`를 적용해 렌더링 크래시 발생 시 오류를 서버 로거로 즉시 전송하고 사용자에게 새로고침/복구 안내 폴백 UI를 제공한다.
- [ ] 통합 API 클라이언트의 요청 실패(5xx, 네트워크/타임아웃 오류, 예외 4xx)를 자동 로깅하되, `/api/client-logs` 엔드포인트 자체 요청과 `401 Unauthorized` 응답은 제외한다.
- [ ] 앱 기동 시 PWA 실행 모드(`pwa`/`browser`), Service Worker 등록·업데이트·오류 이벤트, `online`/`offline` 네트워크 전환 진단 로그를 기록한다.
- [ ] 프론트엔드 단위/통합 테스트로 전역 에러·ErrorBoundary 폴백 UI·API 실패 필터링·PWA 진단 이벤트가 로거로 정확히 전달됨을 검증한다.
- [ ] 격리된 개발 서버(`scripts/dev.py`)와 브라우저 E2E 검증으로 로그인 후 의도적 클라이언트 오류 또는 PWA 진단 이벤트를 발생시켰을 때 시스템 로그 뷰어(`client-pwa.log`)에서 해당 로그가 조회·필터링됨을 확인하고 스크린샷으로 검증한다.
