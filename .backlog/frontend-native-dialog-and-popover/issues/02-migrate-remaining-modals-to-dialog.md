# 02 — 잔여 모달 10곳 네이티브 `<dialog>` 전환 및 수동 오버레이 제거

**Spec:** [spec.md](../spec.md)

**What to build:** 지출 관리 모달 4종(업로드·규칙·카테고리·결제수단), 동적 리밸런싱 프리셋 모달 3종, 관심종목·시스템 설정 모달 등 잔여 10곳을 공용 네이티브 `<dialog>` 래퍼로 일괄 전환하고 수동 `fixed inset-0` 모달 오버레이 패턴을 제거한다.

**Blocked by:** `01-native-dialog-primitive-and-core-modals`

**Status:** ready-for-agent

- [ ] 잔여 10곳 모달이 모두 공용 네이티브 `<dialog>` 래퍼를 사용하며 프로덕션 소스에서 수동 `fixed inset-0` 모달 오버레이가 완전히 제거된다.
- [ ] 모든 전환 모달의 열기·닫기·제출·취소·`Esc` 동작이 Vitest 및 Playwright E2E에서 통과한다.
