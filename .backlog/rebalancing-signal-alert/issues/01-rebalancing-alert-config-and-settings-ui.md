# 01 — 동적 리밸런싱 알림 설정 스키마 및 시스템 설정 UI

**Spec:** [spec.md](../spec.md)

**What to build:** `settings.toml`의 `[rebalancing_alert]` 설정 섹션(알림 ON/OFF, 검사 시각, 공포 1~3단계 MDD/VIX/목표비중, VIX 룩백 일수, 확정 거래일수, 미확정 쿨다운, 환원 기준)을 설정 로더, 시스템 설정 조회/수정/복원 API, 그리고 웹 시스템 설정 페이지의 폼/Raw 편집 UI까지 수직 관통으로 완성합니다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] `settings.toml`에 `[rebalancing_alert]` 섹션이 없어도 투자 원칙 정본 기본값(알림 활성, 검사 시각 `07:30`, VIX 룩백 20거래일, 확정 3거래일, 미확정 쿨다운 5거래일, 환원 `MDD > -2.0%`·`VIX < 20.0`·20거래일, 1~3단계 `-9.5%/20/80%`·`-19.0%/30/90%`·`-29.0%/40/95%`)으로 안전하게 로드되며 기존 설정 파일과 100% 하위 호환된다.
- [ ] `settings.toml.example`에 `[rebalancing_alert]` 기본 예시와 한국어 주석이 문서화된다.
- [ ] 시스템 설정 조회/수정 API(`GET /api/system/settings`, `PUT /api/system/settings`)가 `rebalancing_alert` 섹션을 반환·검증·저장(TOML 주석 보존)하고 백업 복원까지 정상 동작한다.
- [ ] 잘못된 검사 시각 형식(`HH:MM` 범위 이탈), 1 미만 일수 필드, 비단조 단계 임계값(단계 번호·MDD 내림차순·VIX 오름차순·목표 비중 오름차순 0~100 위반)에 대해 422 검증 오류를 반환한다.
- [ ] 웹 시스템 설정 페이지 폼 모드에서 알림 ON/OFF, 검사 시각, 공포 1~3단계 기준표(MDD/VIX/목표비중), VIX 룩백·확정·쿨다운 일수, 환원 기준을 확인·수정·저장할 수 있고 Raw TOML 탭과도 일관되게 동작한다.
- [ ] 시스템 설정 API 심 및 시스템 설정 페이지 컴포넌트 심 테스트가 모두 통과한다.
