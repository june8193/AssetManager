# 07 — PC 웹 전체 E2E 검증, 시각 정합성 점검 및 잔여 레거시 정리

**Spec:** [spec.md](../spec.md)

**What to build:** 격리 테스트 DB와 가짜 시세 어댑터 기반 실제 브라우저(Playwright) 데스크톱 E2E 테스트로 새 슬림 사이드바 스크롤 0 실측, 상단 Sub-Nav 탭·새로고침 동기화, 클린 라이트 대시보드, Confirm 모달/Toast 동작, Viewer 권한 숨김을 검증하고, 미사용 레거시 컴포넌트 및 스타일 잔재를 정리한 뒤 프론트엔드 전체 검증(린트·단위 테스트·빌드·E2E)을 통과시킨다.

**Blocked by:** 05-unify-analysis-and-simulation-pages, 06-unify-expenses-and-admin-pages

**Status:** ready-for-agent

- [ ] 데스크톱 뷰포트(1280×800 및 1440×900)에서 Admin 계정 사이드바의 세로 스크롤이 발생하지 않음(`scrollHeight <= clientHeight`)을 Playwright E2E로 실측 검증한다.
- [ ] 사이드바→상단 Sub-Nav 탭 전환, URL 직접 진입·새로고침 시 활성 상태 유지, 버전 배지→업데이트 내역 진입, 프로필 팝오버 및 `localStorage` 접힘 상태 영속화를 E2E로 검증한다.
- [ ] 대시보드 4열 KPI·단일 `<h1>`·계좌 펼침 배지 대비·`TaskAlertBanner` 미노출, 배당 분석 모자이크 연동, 지출 원장 Confirm 모달/Toast 및 Sticky 헤더 동작을 E2E로 검증하고 주요 화면 스크린샷을 남겨 시각 회귀가 없음을 확인한다.
- [ ] 더 이상 참조되지 않는 레거시 `TaskAlertBanner` 및 관련 미사용 테스트·CSS를 정리하고, 프론트엔드 `alert`/`confirm` 잔존 0건과 모바일 E2E 무회귀를 확인한다.
- [ ] 프론트엔드 린트, 전체 단위/통합 테스트, 프로덕션 빌드, 데스크톱 및 스모크 Playwright E2E 테스트가 모두 통과한다.
