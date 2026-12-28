# 02 — 한국어 문서 언어 선언, 데스크톱 랜드마크 및 사이드바 ARIA 보강

**Spec:** [spec.md](../spec.md)

**What to build:** 문서 언어를 `<html lang="ko">`로 교정하고, 데스크톱 레이아웃에 `<main>` 랜드마크와 본문 스킵 링크를 추가하며, 사이드바를 `<aside>`로 전환하고 `aria-expanded`·`aria-current="page"`·`aria-pressed` 상태를 노출한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] HTML 문서 루트가 `lang="ko"`로 선언된다.
- [ ] 데스크톱 레이아웃에 단일 `<main>` 랜드마크와 키보드 포커스 시 노출되는 본문 바로가기(스킵 링크)가 동작한다.
- [ ] 사이드바 외곽이 `<aside>`이며 하위 메뉴 토글(`aria-expanded`), 활성 메뉴 링크(`aria-current="page"`), 마스킹 버튼(`aria-pressed`)이 상태 변화에 맞춰 정확히 갱신된다.
- [ ] 프론트엔드 단위 테스트(`pnpm test`)가 통과한다.
