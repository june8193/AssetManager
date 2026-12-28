# 01 — 공용 네이티브 `<dialog>` 래퍼 신설 및 핵심 모달 4종 전환

**Spec:** [spec.md](../spec.md)

**What to build:** `showModal()`, `::backdrop`, `overscroll-behavior: contain`, `closedby="any"` + Safari `pointerdown`/`pointerup` 좌표 폴백을 갖춘 공용 네이티브 `<dialog>` 래퍼를 구축하고, 핵심·핫스팟 모달 4종(과거 거래 경고, 스냅샷 재계산, 모바일 리스크 바텀시트, 리스크 티커 추가)을 전환한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 공용 네이티브 `<dialog>` 래퍼가 `showModal()`/`close()` 생명주기, `aria-labelledby`/`aria-label`(중복 `role="dialog"`·`aria-modal` 미부여), `overscroll-behavior: contain`, `closedby="any"` 및 Safari 좌표 판정 폴백(`pointerdown`+`pointerup`)을 제공한다.
- [ ] 과거 거래 경고(안전 버튼 `취소` `autofocus`), 스냅샷 재계산, 모바일 리스크 바텀시트, 리스크 티커 추가 모달 4종이 공용 `<dialog>` 래퍼로 전환되고 `Esc`/닫기/확인 동작이 기존과 동일하게 동작한다.
- [ ] `closedby` 미지원 환경 분기의 `pointerdown`/`pointerup` 폴백(드래그 오닫힘 방지 포함) 단위 테스트 및 `pnpm test` 전체가 통과한다.
