# 04 — 모바일 설정 수동 업데이트 확인 및 강제 갱신 UI

**Spec:** [spec.md](../spec.md)

**What to build:** 모바일 설정 페이지의 앱 정보 영역에 `업데이트 확인` 버튼을 추가하여 사용자가 언제든 쓰로틀 없이 서버의 최신 빌드 여부를 즉시 확인하고, 현재 최신 버전인지 또는 새 버전이 있는지 명확한 상태 피드백을 받으며, 필요 시 Service Worker·캐시를 강제 갱신하고 리로드할 수 있도록 한다.

**Blocked by:** 02-hybrid-update-detection-and-auto-reload

**Status:** ready-for-agent

- [ ] 모바일 설정 페이지의 앱 정보 섹션에 현재 앱 버전과 함께 `업데이트 확인` 버튼이 제공된다.
- [ ] `업데이트 확인` 클릭 시 자동 트리거 쓰로틀을 우회하여 즉시 최신 `version.json` 및 Service Worker 업데이트를 확인한다.
- [ ] 확인 결과에 따라 `확인 중`, `최신 버전입니다`, `새 버전이 있습니다 (지금 업데이트)`, `업데이트 확인 실패` 등 명확한 상태 피드백을 표시한다.
- [ ] `지금 업데이트` 실행 시 대기 중인 Service Worker 활성화 및 Cache Storage 정리를 수행한 뒤 페이지를 강제 새로고침하며, 실행 이벤트가 클라이언트 진단 로거에 기록된다.
- [ ] 모바일 설정 통합 테스트 심(Vitest + React Testing Library + HTTP 모킹)과 단일 포트 프로덕션 빌드 E2E 심(Playwright single-port)으로 빌드 메타데이터 응답 및 수동 업데이트 확인 UI 동작을 검증하고 통과한다.
