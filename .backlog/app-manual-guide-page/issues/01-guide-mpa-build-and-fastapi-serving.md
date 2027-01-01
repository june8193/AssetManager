# 01 — `/guide` MPA 분리 빌드·PWA 예외 처리 및 FastAPI 비인증 서빙 기반 구축

**Spec:** [spec.md](../spec.md)

**What to build:** Vite 멀티 엔트리 빌드로 메인 SPA와 분리된 `/guide` 정적 HTML 엔트리를 생성하고, PWA 서비스 워커 `navigateFallbackDenylist`에 `/guide`를 추가한다. 또한 클린 라이트 톤의 `1200×630` 실제 PNG OG 이미지(`/og-guide.png`, 실명·실제 자산 금액 배제)와 `/robots.txt`(`Disallow: /`)를 제공하며, FastAPI가 인증 없이 `/guide` 및 `/guide/` 요청에 `Cache-Control: no-cache`와 `X-Robots-Tag: noindex, nofollow` 헤더를 부착해 전용 HTML을 반환하도록 구성한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] Vite 프로덕션 빌드가 메인 SPA 엔트리와 `/guide` 전용 HTML 엔트리를 모두 생성한다.
- [ ] PWA `navigateFallbackDenylist`에 `/guide`가 포함되어 설치된 PWA·캐시 환경에서 `/guide` 요청이 메인 SPA로 가로채이지 않으며, 기존 백엔드 제외 경로 검증이 그대로 통과한다.
- [ ] 비인증 상태에서 `/guide` 및 `/guide/` 요청이 HTTP 200으로 전용 HTML을 반환하며, `X-Robots-Tag: noindex, nofollow`와 `Cache-Control: no-cache` 헤더를 포함한다.
- [ ] `/guide` 정적 HTML `<head>`에 `og:title`, `og:description`, `og:image`, `twitter:card`, `meta[name="robots"][content="noindex, nofollow"]`가 정적으로 포함된다.
- [ ] `/og-guide.png`는 유효한 `1200×630` PNG 이미지(가족 실명·실제 금액 배제)이며 `/robots.txt`가 `Disallow: /`를 반환한다.
- [ ] 기존 `/api/*`, `/mcp*`, `/oauth*`, `/.well-known*` 404 JSON 및 SPA 폴백 서빙 동작이 회귀 없이 유지되며, 사전 합의된 백엔드 테스트 심(`Backend Public Guide Serving Seam`)이 통과한다.
