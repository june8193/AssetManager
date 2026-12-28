# 04 — PC 웹 전역 브라우저 alert·confirm 호출을 Toast 및 Confirm 모달로 교체

**Spec:** [spec.md](../spec.md)

**What to build:** PC 웹 페이지 및 모달·탭 컴포넌트 전반에 남아 있는 브라우저 기본 `window.alert` / `window.confirm` 호출(47곳)을 01번 티켓에서 구축한 전역 Toast 알림과 공통 Confirm 모달로 전면 교체하여, 브라우저 네이티브 팝업 없는 일관된 상용 피드백 UX를 완성한다.

**Blocked by:** 01-design-foundation-and-feedback-system

**Status:** ready-for-agent

- [ ] 지출 관리 페이지 및 관련 모달(카테고리·결제수단·규칙)의 `alert`/`confirm` 호출이 전역 Toast 및 공통 Confirm 모달로 교체된다.
- [ ] 스냅샷 위저드, DB 관리 하위 탭(계좌·자산·거래·스냅샷·재계산 모달·환율 폼), 관심종목/섹터 관리의 `alert`/`confirm` 호출이 전역 Toast 및 공통 Confirm 모달로 교체된다.
- [ ] 자산배분 시뮬레이션, 비중 점검, 시스템 설정 및 인증/OAuth 관리 섹션의 `alert`/`confirm` 호출이 전역 Toast 및 공통 Confirm 모달로 교체된다.
- [ ] 삭제·취소 등 위험 동작은 Confirm 모달 승인 시에만 실행되고, 취소·`Esc` 시 부수효과 없이 중단된다.
- [ ] PC 웹 전용 소스 코드 전체에서 `window.alert` / `window.confirm` / `alert(` / `confirm(` 호출이 0건임을 정적 검색으로 확인하고, 영향받는 컴포넌트·페이지 테스트가 모두 통과한다.
