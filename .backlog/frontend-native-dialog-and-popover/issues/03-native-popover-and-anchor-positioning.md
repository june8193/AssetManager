# 03 — PC 리스크 지표 팝오버의 네이티브 Popover API 및 Anchor Positioning 전환

**Spec:** [spec.md](../spec.md)

**What to build:** PC 리스크 지표 설명 팝오버를 `useId()` + `popover="auto"` + `popovertarget` 네이티브 Popover API와 `@supports` 기반 CSS Anchor Positioning(`flip-block`, `flip-inline`)으로 전환하고 수동 `document` 이벤트 리스너를 제거한다.

**Blocked by:** `01-native-dialog-primitive-and-core-modals`

**Status:** ready-for-agent

- [ ] PC 리스크 지표 팝오버가 네이티브 `popover="auto"`와 `useId()` 기반 고유 ID 연결을 사용하며, 전역 `document` `keydown`/`mousedown` 수동 리스너가 제거된다.
- [ ] CSS `@supports (position-area: block-end)` 내부에 `inset: auto; margin: 0;`과 `position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;`이 격리되고 `@supports not` 안전 배치 폴백이 정의된다(외부 폴리필 패키지 미추가).
- [ ] Vitest 컴포넌트 테스트 및 Playwright E2E에서 팝오버 열기·복사·닫기 및 경계 표시가 통과한다.
