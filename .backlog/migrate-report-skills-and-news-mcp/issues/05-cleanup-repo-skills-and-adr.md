# 05 — AssetManager 로컬 스킬 제거, ADR-0005 작성 및 계약 검증

**Spec:** [spec.md](../spec.md)

**What to build:** AssetManager 로컬 리포지토리에서 이관 완료된 리포트 스킬 6종을 삭제해 중복 로딩을 방지하고(`release-assetmanager`만 유지), 아키텍처 결정 기록(`ADR-0005`) 및 리포트 인덱스·계약 테스트를 갱신한 뒤 전체 순차 테스트 통과를 검증한다.

**Blocked by:** 03-retire-legacy-query-scripts, 04-migrate-report-skills-to-plugin

**Status:** ready-for-agent

- [ ] AssetManager 로컬 스킬 디렉토리에서 이관 완료된 리포트 스킬 6종을 삭제하고 `release-assetmanager`만 유지한다.
- [ ] 정기 리포트 스킬 6종 이관 및 뉴스·펀더멘털 MCP 전환을 공식화하는 `ADR-0005`를 작성하고, 기존 `ADR-0004` 및 `ADR-0001`의 상태를 갱신한다.
- [ ] 리포트 및 투자 지식 저장소 인덱스 문서를 갱신하여 전체 자산·리포트 스킬(8종)이 글로벌 플러그인에서 관리됨을 명시한다.
- [ ] 레포지토리·문서 계약 테스트가 이관된 리포트 스킬 6종의 로컬 미존재, `ADR-0005` 존재, 리포트 인덱스 정합성을 검증하도록 갱신한다.
- [ ] AssetManager 전체 백엔드 테스트를 순차 실행(`uv run pytest`, `-n` 미사용)하여 모든 테스트가 실패 없이 통과함을 확인한다.
