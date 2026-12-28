# 01 — 거래내역 탭 IME 안전 Enter 가드 및 ES2023 비변이 배열 정리

**Spec:** [spec.md](../spec.md)

**What to build:** 거래내역 탭의 인라인 수정·신규 메모 입력 `Enter` 키다운 핸들러에 한국어 IME 안전 가드(`isComposing || keyCode === 229`)를 추가하고, 검증된 8곳의 배열 복사 정렬·역순 패턴을 `.toSorted()`/`.toReversed()`로 치환한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] `isComposing: true` 또는 `keyCode: 229` 상태에서 `Enter` 입력 시 인라인 저장·행 추가가 실행되지 않으며, 조합 완료 후 일반 `Enter`는 기존과 동일하게 동작한다.
- [ ] 검증된 8곳의 배열 정렬·역순이 원본 배열 불변성과 기존 정렬 결과를 유지하면서 `.toSorted()`/`.toReversed()`로 치환된다.
- [ ] `legacy-scan` 실행 시 `ime-safe-enter-submit` 및 `js/copying-array-methods` 유효 이슈가 0건이고, 프론트엔드 전체 테스트(`pnpm test`)가 통과한다.
