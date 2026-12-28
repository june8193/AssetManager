# 03 — 동적 뷰포트(dvh), 금융 숫자 inputMode 및 위저드 진행바 시맨틱 보강

**Spec:** [spec.md](../spec.md)

**What to build:** 모바일·데스크톱 앱 쉘 및 로그인·에러 화면을 동적 뷰포트 단위(`h-dvh`/`min-h-dvh`)로 전환하고, 거래·스냅샷 숫자 입력에 `inputMode`·`enterKeyHint`를 추가하며, 스냅샷 위저드 진행바를 `<nav><ol aria-current="step">` 구조와 단계 전환 포커스 이동으로 보강한다.

**Blocked by:** `02-korean-lang-landmarks-and-sidebar-aria`

**Status:** ready-for-agent

- [ ] 앱 쉘·모바일 레이아웃·로그인·에러 화면이 정적 `h-screen`/`min-h-screen` 대신 동적 뷰포트 단위(`h-dvh`/`min-h-dvh`)를 사용한다.
- [ ] 거래내역 및 증권 스냅샷 숫자 입력 필드(`type="text"`)에 적절한 `inputMode`(`decimal`/`numeric`)와 `enterKeyHint`가 설정된다.
- [ ] 스냅샷 위저드 진행바가 `<nav aria-label="스냅샷 생성 단계"><ol>` 구조와 활성 단계 `aria-current="step"`을 제공하고, 단계 전환 시 포커스가 새 단계 제목(`tabindex="-1"`)으로 이동한다.
- [ ] 프론트엔드 테스트(`pnpm test`) 및 Playwright E2E 검증이 통과한다.
