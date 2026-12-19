# 01 — 빌드 버전 메타데이터 발행 및 서버 캐시 헤더 정책

**Spec:** [spec.md](../spec.md)

**What to build:** 프론트엔드 프로덕션 빌드 시 고유한 `buildId`가 포함된 정적 버전 메타데이터(`version.json`)를 생성하고 동일한 값을 클라이언트 번들에도 주입한다. 또한 단일 포트 서버가 진입점·PWA 제어 파일(`index.html`, `sw.js`, `registerSW.js`, `manifest.webmanifest`, `version.json`, SPA fallback)에는 비캐시 헤더를, 해시된 정적 번들 에셋(`/assets/*`)에는 장기 immutable 캐시 헤더를 적용해 브라우저와 모바일 PWA가 구버전 진입점을 캐시하지 않도록 보장한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 프론트엔드 프로덕션 빌드 완료 시 정적 루트 경로에 `version`, `buildId`, `builtAt` 필드를 포함한 `version.json` 파일이 자동 생성된다.
- [ ] 클라이언트 번들 내 빌드 타임 상수에 `version.json`과 동일한 `version` 및 `buildId`가 주입되며, 연속 빌드 시 매번 서로 다른 고유 `buildId`가 생성된다.
- [ ] 단일 포트 서버에서 `index.html`, `sw.js`, `registerSW.js`, `manifest.webmanifest`, `version.json` 및 SPA fallback HTML 응답에 `Cache-Control: no-cache, no-store, must-revalidate` 헤더가 포함된다.
- [ ] 단일 포트 서버에서 `/assets/*` 하위 해시 번들 정적 파일 응답에는 `Cache-Control: public, max-age=31536000, immutable` 헤더가 포함된다.
- [ ] 기존의 필수 보안 응답 헤더, `/api/*` 라우터 우선 매칭 및 미존재 `/api/*` 404 JSON 응답 계약에 회귀가 없다.
- [ ] 단일 포트 정적 서빙 HTTP 테스트 심(FastAPI `TestClient` + 임시 `dist` 디렉토리)으로 위 캐시 헤더 및 fallback 동작을 검증하고 통과한다.
