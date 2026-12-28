# 02 — 라우트 코드 스플리팅 및 벤더 청킹으로 초기 번들 분할

**Spec:** [spec.md](../spec.md)

**What to build:** 데스크톱·모바일 25개 이상 라우트를 `React.lazy`+`<Suspense>`로 동적 분할하고 Vite 벤더 `manualChunks`를 구성해 1.5 MB 단일 진입 JS 번들을 분리한다.

**Blocked by:** `01-font-cleanup-sri-and-workbox-cache`

**Status:** ready-for-agent

- [ ] 프로덕션 빌드(`pnpm build`) 결과 초기 진입 JS 청크가 벤더(React·Recharts·Framer Motion) 및 라우트별 청크로 분할되어 1.5 MB 단일 엔트리가 해소된다.
- [ ] 데스크톱·모바일 핵심 라우트 전환과 viewer 권한 리다이렉트, `<Suspense>` 로딩 폴백이 Vitest 및 Playwright E2E에서 정상 동작한다.
- [ ] PWA 빌드 및 프리캐시 설정 테스트 회귀가 없다.
