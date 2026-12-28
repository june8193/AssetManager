# 03 — 미사용 AssetQuery 통과 계층 제거 및 문서 현행화

**Spec:** [spec.md](../spec.md)

**What to build:** *(안 A 확정)* 프로덕션 호출자가 0건이 된 원격 HTTP 조회 어댑터, 조회 포트, 정규화 계층 등 얕은 통과 계층과 구 어댑터 대조 전용 테스트를 제거하고 관련 설정 가이드를 현행화한다.

**Blocked by:** `02-unify-mcp-and-telegram-onto-read-modules`

**Status:** ready-for-agent

- [ ] 미사용 원격 HTTP 조회 어댑터·조회 포트·정규화 계층과 구 어댑터 대조 전용 보일러플레이트 테스트가 제거되고 레포 내 죽은 임포트가 0건이다.
- [ ] `/mcp` 전체 25개 도구, 웹 라우터, 텔레그램 통합 테스트 및 `uv run pytest` 순차 전체가 통과한다.
- [ ] MCP 설정 가이드 문서의 지원 도구 수(25종)와 내장 Streamable HTTP 단일 구조 안내가 현행 코드와 일치한다.
