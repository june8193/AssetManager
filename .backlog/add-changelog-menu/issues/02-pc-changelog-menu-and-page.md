# 02 — 공통 Changelog 리스트 UI 및 PC 메뉴·페이지 구현

**Spec:** [spec.md](../spec.md)

**What to build:** `GET /api/changelog`를 호출하는 프론트엔드 조회 서비스와 PC·모바일 공용 버전 카드 리스트 컴포넌트(최신 배지, 상위 3개 기본 펼침 및 이전 버전 접기/펼치기, 섹션 컬러 배지, `dangerouslySetInnerHTML` 없는 안전한 인라인 볼드/코드 렌더링, 로딩·오류 재시도·빈 상태)를 구현하고, PC 좌측 사이드바 최하단에 `admin`·`viewer` 모두에게 노출되는 독립 메뉴 `업데이트 내역`(`/changelog`) 및 브라우저 탭 타이틀 매핑을 추가한 뒤 단위 테스트로 검증한다.

**Blocked by:** 01-changelog-api-and-parser

**Status:** ready-for-agent

- [ ] PC 사이드바 메인 메뉴 최하단에 `업데이트 내역` 독립 메뉴가 추가되어 `admin` 및 `viewer` 계정 모두에서 노출되고 클릭 시 `/changelog`로 이동한다.
- [ ] `/changelog` 진입 시 브라우저 탭 타이틀이 `AssetManager - 업데이트 내역`으로 갱신되고, 공통 버전 카드 리스트가 렌더링된다.
- [ ] 최신 릴리즈에 `최신` 배지가 표시되며 상위 3개 버전은 기본 펼침, 4번째 이후 이전 버전은 기본 접힘 상태로 시작해 헤더 클릭 시 개별 토글된다.
- [ ] `Added`/`Changed`/`Fixed`/`Improved`/`Removed` 섹션 배지와 인라인 `**굵게**`·`` `코드` `` 서식이 XSS 위험 없이 안전하게 렌더링된다.
- [ ] 로딩 상태, API 오류 시 안내 및 재시도 버튼 동작, 빈 목록 안내 상태가 정상 동작하며, 기존 사이드바 메뉴 순서 테스트를 포함한 프론트엔드 단위 테스트가 모두 통과한다.
