# 02 — 이벤트 기반 이중 업데이트 감지 및 하이브리드 자동 리로드

**Spec:** [spec.md](../spec.md)

**What to build:** 앱 포그라운드 복귀(`visibilitychange`, `window.focus`), 네트워크 복구(`online`), 라우트 이동 이벤트 발생 시 쓰로틀을 거쳐 Service Worker 업데이트(`registerSW`)와 정적 `version.json`의 `buildId` 비교를 병행하는 업데이트 컨트롤러를 구축한다. 새 버전이 감지되면 작업 중 조건(입력 요소 포커스, 모달 열림, 핵심 편집 경로)을 판별해 안전 상태에서는 무한 리로드 방지 가드를 거쳐 자동 새로고침하고, 작업 중 상태에서는 자동 리로드를 보류해 업데이트 대기 상태를 노출한다.

**Blocked by:** 01-build-version-metadata-and-cache-headers

**Status:** ready-for-agent

- [ ] 주기적 타이머 폴링 없이 `visibilitychange`(visible), `window.focus`, `online`, 라우트 이동 이벤트에서만 업데이트를 확인하며, 연속 호출은 최소 30~60초 쓰로틀로 제한된다.
- [ ] Service Worker 업데이트(`onNeedRefresh` / `controllerchange`) 또는 `version.json`의 `buildId` 불일치 중 하나라도 감지되면 업데이트 상태를 `update-available`로 전이한다(동일 버전 번호 내 `buildId` 변경 포함).
- [ ] 작업 중 조건(입력 요소 포커스, 모달 열림, 스냅샷 마법사 등 핵심 편집 경로 체류)이 모두 거짓인 안전 상태에서는 새 Service Worker 활성화(또는 캐시 정리) 후 자동으로 페이지를 새로고침한다.
- [ ] 작업 중 조건 중 하나라도 참이면 자동 리로드를 보류하고 UI에서 소비할 수 있는 업데이트 대기 상태(`update-available` / 보류 플래그)를 유지한다.
- [ ] `sessionStorage`에 마지막 자동 리로드 시도 `buildId`와 타임스탬프를 기록해, 동일 `buildId` 재시도 또는 짧은 임계 시간 내 연속 리로드를 차단하고 배너 안내로 폴백한다.
- [ ] 개발 서버(HMR) 환경에서는 Service Worker 및 자동 리로드가 동작하지 않으며, 오프라인·네트워크 오류 시 자동 확인 흐름은 조용히 실패 처리된다.
- [ ] 업데이트 감지, 자동 리로드 실행, 작업 중 보류, 가드 차단 이벤트가 기존 클라이언트 진단 로거에 기록된다.
- [ ] 프론트엔드 업데이트 컨트롤러 통합 테스트 심(Vitest + 주입 가능한 SW/Window/Storage 어댑터 + HTTP 모킹)으로 위 모든 상태 전이와 가드를 검증하고 통과한다.
