# 05 — 포트폴리오·시장·시뮬레이션 페이지 디자인 통일 및 버그 수정

**Spec:** [spec.md](../spec.md)

**What to build:** `포트폴리오 분석`(비중 점검·리스크 관리·배당 분석·벤치마크 비교), `시뮬레이션`(자산배분·복리 계산기), `시장 분석`(지수·환율·종목·섹터·수익률 비교) 총 10개 화면을 공통 `PageShell` · `PageHeader` · 클린 라이트 토큰으로 통일하고, 배당 분석 모자이크 누락, 리스크 관리 패딩 누락, 주요 수치 `tabular-nums`, 리스크 종목 테이블 Sticky 헤더를 일괄 반영한다.

**Blocked by:** 02-slim-sidebar-and-subnav-ia, 03-dashboard-clean-light-and-bugfixes

**Status:** ready-for-agent

- [ ] 10개 분석·시뮬레이션 페이지가 모두 `PageShell`과 통일된 `PageHeader`(단일 `<h1>`, 통일 타이틀/설명/액션 슬롯)를 사용하며 상단 `SubNavTabs`와 어색한 이중 헤더 없이 자연스럽게 연결된다.
- [ ] 구세대 `rounded-[2.5rem]` · `shadow-2xl` · 과장된 그라데이션 장식이 `rounded-xl`/`rounded-2xl` + `1px` 보더 + 절제된 `shadow-xs`/`shadow-sm` 토큰으로 통일된다.
- [ ] 배당 분석 페이지에 모자이크 모드가 연동되어 마스킹 활성 시 누적·올해·월평균 배당금과 종목별 배당 금액이 숨겨진다.
- [ ] 리스크 관리 페이지의 좌우·상단 패딩 및 최대 폭이 `PageShell`을 통해 정상 복구되고, 종목 테이블 헤더에 Sticky(`sticky top-0`)가 적용된다.
- [ ] 각 페이지의 핵심 수치·수익률·테이블 숫자 열에 `tabular-nums`가 일관 적용되고, 기존 메뉴명 불일치(`섹터 분석 대시보드` → 통일 명칭)가 정리된다.
- [ ] 영향받는 모든 페이지 단위 테스트가 통과한다.
