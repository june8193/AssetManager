# 01 — 디자인 기반 토큰 및 전역 Toast·Confirm 피드백 시스템 구축

**Spec:** [spec.md](../spec.md)

**What to build:** PC 웹 전체가 공유할 클린 라이트 디자인 기반(한글 제목 `Pretendard` 정상화, `tabular-nums` 기본 유틸리티, 공통 `PageShell` · `PageHeader` · `SubNavTabs` 프리미티브)과 앱 루트 전역 Toast 알림 및 네이티브 `<dialog>` 기반 공통 Confirm 모달 시스템을 구축하여, 이후 모든 화면 리디자인과 `alert`/`confirm` 교체가 즉시 올라탈 수 있는 토대를 완성한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 제목(`h1`~`h3`, 헤드라인 클래스) 폰트 스택이 `Pretendard`를 한글 fallback으로 포함하여 본문과 동일한 한글 폰트로 렌더링된다.
- [ ] 공통 레이아웃 프리미티브 `PageShell`(기본 `max-w-7xl`, 중앙 정렬, 통일 패딩), `PageHeader`(단일 `<h1>`, 보조 설명, 우측 액션 슬롯, 하단 `1px` 보더), `SubNavTabs`(밑줄 탭, 가로 스크롤 대응, `aria-current="page"`)가 구현되고 렌더링·접근성 테스트를 통과한다.
- [ ] 전역 Toast 프로바이더/훅이 성공·정보·경고·오류 타입의 메시지를 우측 하단에 표시하고, 수동 닫기 및 자동 닫힘을 지원한다.
- [ ] 기존 네이티브 `<dialog>` 래퍼 기반의 공통 Confirm 모달 프로바이더/훅이 Promise(`true`/`false`)를 반환하고, `취소`·`Esc`·배경 클릭 시 `false`, `확인` 클릭 시 `true`를 반환하며 파괴적 스타일 옵션을 지원한다.
- [ ] 앱 루트와 공통 테스트 프로바이더 헬퍼에 Toast/Confirm 프로바이더가 연결되어 기존 프론트엔드 테스트가 깨지지 않고 통과한다.
- [ ] 미사용 초기 Vite 보일러플레이트 CSS를 정리하고, 프론트엔드 빌드와 관련 단위 테스트가 통과한다.
