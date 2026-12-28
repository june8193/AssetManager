# 06 — 지출 관리·데이터 관리·시스템·업데이트 내역 페이지 통일 및 Sticky 테이블 적용

**Spec:** [spec.md](../spec.md)

**What to build:** `지출 관리`, `데이터 관리`(마스터 관리·스냅샷 생성·관심종목·섹터), `시스템`(환경 설정·API 연결·DB 탐색기·시스템 로그), `업데이트 내역` 총 9개 화면을 공통 `PageShell` · `PageHeader` · 클린 라이트 토큰으로 통일하고, 지출 원장 및 DB 관리/탐색기 테이블에 Sticky 헤더와 균형 잡힌 단일 밀도, `tabular-nums`를 적용한다.

**Blocked by:** 02-slim-sidebar-and-subnav-ia, 04-migrate-native-alerts-to-toast-and-confirm

**Status:** ready-for-agent

- [ ] 9개 페이지가 모두 `PageShell`과 통일된 `PageHeader`(단일 `<h1>`, 통일 타이틀/설명/액션 슬롯)를 사용하며, 상단 `SubNavTabs`와 이중 보더·불필요한 여백 없이 정돈된다.
- [ ] API 연결 관리 페이지의 과장된 그라데이션 대형 배너와 과도한 `rounded-3xl`/`text-4xl` 스타일이 클린 라이트 업무용 스타일로 통일된다.
- [ ] 지출 원장, DB 관리 하위 탭 테이블, DB 탐색기 결과 테이블에 Sticky 헤더(`sticky top-0`)가 적용되고 밀도 전환 토글 없이 균형 잡힌 단일 행 밀도를 유지한다.
- [ ] 금액·수량·환율·건수 등 수치 열에 `tabular-nums`가 적용되고 `마스터 관리` 등 메뉴명·페이지 제목이 새 IA 용어와 일치한다.
- [ ] 영향받는 모든 페이지 단위 테스트가 통과한다.
