# Spec: 웹앱 및 모바일 PWA 자동 업데이트

## Problem Statement (문제 정의)

사용자가 데스크톱 웹 브라우저나 모바일 홈 화면에 설치된 PWA(Standalone 모드)를 열어둔 상태에서 서버에 새 버전이 배포되면, 이미 로드된 클라이언트 앱이 자동으로 최신 버전으로 전환되지 않고 구버전 번들로 계속 동작하는 문제가 발생한다.

이는 SPA(Single Page Application) 특성상 페이지 전체 새로고침 없이는 HTML 진입점이 재요청되지 않고, 현재 구성에 Service Worker 업데이트 감지·리로드 훅, 진입점 정적 파일의 비캐시(no-cache) 응답 헤더 정책, 그리고 클라이언트가 서버의 최신 빌드와 현재 실행 중인 빌드를 비교할 수 있는 런타임 메타데이터가 부재하기 때문에 발생한다.

## Solution (해결 방안)

프로덕션 빌드 시 고유한 빌드 식별자(`buildId`)가 포함된 정적 버전 메타데이터(`version.json`)를 생성해 클라이언트 번들에도 동일한 값을 주입하고, 단일 포트 서버가 진입점 정적 파일에 비캐시 헤더를 강제한다. 클라이언트는 앱 포그라운드 복귀·온라인 복구·라우트 이동 등 이벤트 발생 시 쓰로틀을 거쳐 Service Worker 업데이트와 `version.json` 비교를 병행한다.

새 버전이 감지되면 사용자의 현재 작업 상태에 따라 **하이브리드 방식**으로 동작한다. 유휴·안전 상태에서는 새 Service Worker를 활성화한 뒤 자동으로 페이지를 새로고침하고, 입력 포커스·모달 열림·핵심 편집 경로 체류 등 작업 중 상태에서는 자동 리로드를 보류한 채 비침해 업데이트 알림 배너를 표시해 사용자가 원하는 시점에 적용할 수 있게 한다. 또한 모바일 설정 화면의 앱 정보 영역에 수동 `업데이트 확인` 및 강제 갱신 UI를 제공한다.

## User Stories (사용자 스토리)

1. As a 모바일 PWA 사용자, I want 백그라운드에 있던 앱을 다시 열 때(포그라운드 복귀) 서버에 새 배포가 있으면 자동으로 최신 버전이 반영되기를, so that 수동으로 앱을 재설치하거나 캐시를 지우지 않아도 항상 최신 기능과 버그 수정을 이용할 수 있다.
2. As a 데스크톱 웹앱 사용자, I want 앱을 켜둔 상태에서 화면(라우트)을 이동하거나 창에 다시 포커스할 때 새 배포가 감지되면 자동으로 최신 버전으로 갱신되기를, so that 오래 열어둔 브라우저 탭에서도 구버전 API 불일치나 UI 오류를 겪지 않는다.
3. As a 시스템 운영자, I want 시맨틱 버전 번호가 동일하더라도 핫픽스 재배포가 발생하면 클라이언트가 이를 새 빌드로 인식하기를, so that 긴급 수정 사항이 모든 활성 클라이언트에 누락 없이 전파된다.
4. As a 데이터 입력/편집 중인 사용자, I want 입력 필드에 포커스가 있거나 모달이 열려 있거나 스냅샷 마법사 등 핵심 편집 경로에 있을 때는 자동 새로고침이 보류되고 알림 배너가 표시되기를, so that 작성 중인 입력 내용이 예기치 않게 유실되지 않고 편한 시점에 `[업데이트]` 버튼을 눌러 반영할 수 있다.
5. As a 모바일 PWA 사용자, I want 설정 화면의 앱 정보 영역에서 `업데이트 확인` 버튼을 눌러 즉시 최신 버전 여부를 확인하고 필요 시 강제 갱신할 수 있기를, so that 배포 직후 즉시 새 버전을 적용하거나 현재 최신 상태인지 스스로 확인할 수 있다.
6. As a 시스템 운영자/개발자, I want 업데이트 실패나 네트워크 오류로 인해 앱이 무한 새로고침 루프에 빠지지 않고, 감지·자동 리로드·보류·수동 적용·가드 차단 이벤트가 클라이언트 진단 로그에 남기를, so that 배포 환경에서 발생하는 PWA 업데이트 이상 징후를 안전하게 방어하고 추적할 수 있다.

## Implementation Decisions (구현 결정사항)

### 1. 빌드 메타데이터 계약 (`version.json` 및 번들 주입)
- 프론트엔드 프로덕션 빌드 시 정적 루트 경로에 버전 메타데이터 파일(`version.json`)을 생성한다.
- 메타데이터 스키마는 `version`(프로젝트 시맨틱 버전), `buildId`(빌드마다 고유하게 생성되는 식별자), `builtAt`(ISO 8601 빌드 시각) 필드로 구성한다.
- 동일한 `version`과 `buildId` 값을 빌드 타임 상수로 클라이언트 번들에도 주입하여, 런타임에서 `현재 실행 중인 빌드(buildId)`와 `서버에 배포된 최신 빌드(version.json의 buildId)`를 1:1로 비교할 수 있게 한다.
- 시맨틱 버전 번호가 동일하더라도 `buildId`가 다르면 새 배포로 간주한다.

### 2. 단일 포트 서버 정적 자산 캐시 헤더 정책
- 단일 포트 서버의 정적 자산 및 SPA fallback 응답에서 진입점·메타데이터 파일과 해시된 정적 에셋의 캐시 정책을 명확히 분리한다.
- **진입점 및 PWA 제어 파일**(`index.html`, `sw.js`, `registerSW.js`, `manifest.webmanifest`, `version.json`, SPA fallback HTML 응답): `Cache-Control: no-cache, no-store, must-revalidate` (및 호환용 `Pragma: no-cache`) 헤더를 부여해 브라우저·모바일 WebView가 구버전 진입점이나 구버전 Service Worker 스크립트를 캐시하지 않도록 강제한다.
- **해시된 정적 번들 에셋**(`/assets/*` 하위 파일): 파일명에 콘텐츠 해시가 포함되므로 `Cache-Control: public, max-age=31536000, immutable` 정책을 적용해 불필요한 재다운로드를 방지한다.
- 기존의 보안 응답 헤더(X-Content-Type-Options, X-Frame-Options, Referrer-Policy)와 `/api/*` 라우터 우선 매칭 및 404 JSON 응답 계약은 그대로 유지한다.

### 3. 이벤트 기반 이중 업데이트 감지 정책
- **주기적 백그라운드 타이머 폴링은 사용하지 않는다.** 업데이트 확인은 다음 사용자·브라우저 이벤트 트리거에서만 수행한다.
  - 문서 가시성 복귀(`visibilitychange` → `visible`)
  - 브라우저 창 포커스(`window.focus`)
  - 네트워크 연결 복구(`online`)
  - 클라이언트 라우트 이동
- 과도한 네트워크·SW 체크를 방지하기 위해 자동 트리거 간 **최소 30~60초의 쓰로틀(throttle)**을 적용한다. (단, 사용자가 명시적으로 누르는 수동 `업데이트 확인`은 쓰로틀을 우회한다.)
- 개발 서버(HMR) 환경에서는 Service Worker 및 자동 리로드 로직이 개발 워크플로를 방해하지 않도록 비활성화(no-op)한다.
- **이중 감지 메커니즘**:
  1. `vite-plugin-pwa`의 `registerSW` 인터페이스를 통해 Service Worker 등록·갱신(`registration.update()`, `onNeedRefresh`, `controllerchange`)을 제어한다.
  2. 동시에 캐시 무력화 쿼리 또는 `cache: 'no-store'` 옵션으로 `version.json`을 조회해 서버의 `buildId`와 번들의 `buildId`를 비교한다.
  - 어느 한쪽이라도 새 버전을 감지하면 업데이트 상태 머신을 `update-available`로 전이시킨다.

### 4. 하이브리드 작업 중 판별 및 상태 전이 규칙
- 업데이트 컨트롤러의 상태는 `idle` → `checking` → (`up-to-date` | `update-available` | `error`) 및 `applying`으로 전이한다.
- 새 버전이 감지(`update-available`)되었을 때 다음 **작업 중(busy) 조건** 중 하나라도 참이면 자동 리로드를 보류하고 알림 배너를 노출한다:
  - 포커스된 요소가 입력 가능 요소(`input`, `textarea`, `select`, `contenteditable`)인 경우
  - 화면에 모달 대화상자(`role="dialog"` 또는 활성 모달 오버레이)가 열려 있는 경우
  - 사용자가 핵심 편집 경로(예: 스냅샷 마법사 등 데이터 생성·편집 전용 라우트)에 체류 중인 경우
- 작업 중 조건이 모두 거짓인 **안전 상태**에서는 무한 리로드 방지 가드를 통과한 경우 즉시 새 Service Worker 활성화(`updateServiceWorker(true)`) 또는 캐시 정리 후 페이지를 새로고침한다.
- 사용자가 알림 배너의 `[업데이트]` 또는 모바일 설정의 강제 적용을 실행하면, 대기 중인 Service Worker 활성화 및 필요한 Cache Storage 정리를 수행한 뒤 페이지를 새로고침한다.
- 사용자가 알림 배너의 `[나중에]`를 선택하면 현재 배너를 닫되, 이후 새로운 빌드(`buildId`)가 감지되거나 다음 명시적 확인 흐름에서 다시 안내할 수 있도록 상태를 관리한다.

### 5. 안정성(무한 리로드 방지) 및 관측성 불변식
- **무한 리로드 방지 가드**: `sessionStorage`에 마지막으로 자동 리로드를 시도한 대상 `buildId`와 타임스탬프를 기록한다.
  - 동일한 `buildId`에 대해 이미 자동 리로드를 1회 시도했거나, 직전 자동 리로드로부터 짧은 임계 시간(예: 30초) 이내라면 자동 리로드를 차단하고 배너 안내로 폴백한다.
  - 이를 통해 서버와 클라이언트의 `buildId` 불일치가 일시적으로 해소되지 않는 예외 상황에서도 무한 새로고침 루프를 원천 차단한다.
- **오프라인·네트워크 오류 처리**: 오프라인 상태이거나 `version.json` 조회·SW 갱신이 네트워크 오류로 실패한 경우 자동 흐름에서는 조용히 실패(`error` 로그만 기록)하고 앱 사용을 방해하지 않는다. 수동 확인 UI에서만 실패 피드백을 표시한다.
- **진단 로깅**: 기존 클라이언트 진단 로거를 통해 `update_detected`, `auto_reload_triggered`, `auto_reload_deferred`, `manual_update_applied`, `reload_guard_blocked` 등의 주요 전이 이벤트를 기록한다.

## Testing Decisions (테스트 결정사항)

- 검증 기준: 내부 구현 세부사항이나 타이머·모듈 내부 상태가 아닌, 사용자와 HTTP 클라이언트가 관찰하는 외부 동작(응답 헤더, 리로드 트리거/보류, 배너 노출 및 버튼 동작, 수동 확인 피드백)을 기준으로 검증한다.
- 사전 합의된 테스트 심(Pre-agreed Seams):
  1. **단일 포트 정적 서빙 HTTP 심** (FastAPI `TestClient` + 임시 `dist` 디렉토리):
     - Catches: 진입점 정적 파일 비캐시 헤더 누락, 해시된 에셋의 장기 immutable 캐시 정책 오류, 기존 SPA fallback·보안 헤더·`/api/*` 우선 매칭 회귀.
     - Misses: 실제 브라우저 및 모바일 WebView의 HTTP 캐시 저장소와 Service Worker 수명주기 동작.
  2. **프론트엔드 업데이트 컨트롤러·UI 통합 심** (Vitest + React Testing Library + HTTP 모킹 + 주입 가능한 SW/Window/Storage 어댑터):
     - Catches: 이벤트 트리거 쓰로틀, SW·`version.json` 이중 감지, 작업 중(포커스·모달·편집 경로) 리로드 보류 및 배너 노출, `sessionStorage` 무한 리로드 가드, 모바일 설정 수동 확인 UI 상태 전이.
     - Misses: 실제 프로덕션 빌드 시 Workbox가 생성하는 Service Worker 스크립트의 브라우저 내 실동작.
  3. **단일 포트 프로덕션 빌드 E2E 심** (Playwright single-port):
     - Catches: 빌드 시 `version.json` 생성·주입 누락, 실제 브라우저에서의 응답 헤더 및 앱 부팅·수동 업데이트 확인 UI의 종단 간 통합 오류.
     - Misses: iOS Safari Standalone PWA 고유의 OS 레벨 백그라운드 일시중지/복귀 동작.
- 참고할 기존 테스트 패턴(Prior art):
  - 백엔드 단일 포트 정적 서빙·보안 헤더 테스트 스위트
  - 프론트엔드 클라이언트 진단 리스너 단위/통합 테스트 및 모바일 설정 페이지 통합 테스트(HTTP 모킹 및 Provider 래퍼 활용)
  - Playwright 단일 포트 E2E 테스트 설정

## Out of Scope (범위 제외 사항)

- 주기적 백그라운드 타이머 폴링(예: 1분/5분마다 `setInterval` 호출)
- WebSocket 또는 SSE(Server-Sent Events)를 이용한 서버 푸시형 업데이트 알림
- 데스크톱 사이드바 하단 버전 영역의 수동 `업데이트 확인` 버튼 추가
- 이전 버전으로의 강제 다운그레이드(롤백) UI 제공

## Further Notes (기타 참고사항)

- iOS Safari Standalone PWA 환경에서는 앱이 백그라운드로 내려가면 JS 실행과 네트워크 요청이 즉시 동결되므로, 앱 복귀 시 `visibilitychange` 및 `focus` 이벤트가 유일하고 가장 신뢰할 수 있는 재진입 시점이다.
- `version.json` 응답 크기는 수백 바이트 이내의 정적 JSON으로 유지하여 이벤트 기반 확인 시 서버와 클라이언트 네트워크 부하를 최소화한다.
