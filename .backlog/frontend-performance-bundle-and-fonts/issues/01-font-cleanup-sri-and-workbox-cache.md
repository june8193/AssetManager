# 01 — 미사용 폰트 제거, Pretendard SRI 적용 및 Workbox 캐시 개선

**Spec:** [spec.md](../spec.md)

**What to build:** 미사용 `Material Symbols` 스타일시트를 제거하고, Google Fonts `preconnect`, Pretendard v1.3.9 CDN SRI(`integrity`/`crossorigin`/`referrerpolicy`) + 문서 기본 `Referrer-Policy`, 안전한 Workbox 폰트 캐싱 전략을 적용한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] HTML 엔트리에서 미사용 `Material+Symbols+Outlined` 링크가 제거되고, `fonts.googleapis.com` 및 `fonts.gstatic.com`(`crossorigin`) `preconnect`가 추가된다.
- [ ] Pretendard v1.3.9 CDN 링크에 검증된 `sha384-` `integrity`, `crossorigin="anonymous"`, `referrerpolicy="no-referrer"`와 문서 기본 `<meta name="referrer" content="strict-origin-when-cross-origin">`가 적용되어 `legacy-scan`의 `secure-external-subresources` 이슈가 0건이 된다.
- [ ] Workbox 폰트 런타임 캐싱에서 opaque 응답(`status: 0`)의 `CacheFirst` 저장이 제거된다.
- [ ] 프론트엔드 단위 테스트(`pnpm test`) 및 프로덕션 빌드(`pnpm build`)가 통과한다.
