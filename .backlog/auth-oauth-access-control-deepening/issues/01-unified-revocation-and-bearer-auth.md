# 01 — 연쇄 자격 폐기, 통합 Bearer 인증 및 환경 판별 단일화

**Spec:** [spec.md](../spec.md)

**What to build:** 이메일 기준 연쇄 자격 폐기(세션+OAuth), 통합 Bearer 인증(정적 MCP API 키+OAuth 토큰), 단일 실행 환경 판별 및 시간·해시 유틸을 인증·접근 제어 모듈로 통합해 설정 모듈과 `/mcp` 엔드포인트의 누수를 제거한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 화이트리스트 이메일 제거 시 단일 인터페이스로 해당 이메일의 웹 세션과 OAuth 연결·토큰이 함께 원자적으로 폐기된다.
- [ ] `/mcp` Bearer 인증이 통합 인터페이스를 통해 정적 API 키와 OAuth 액세스 토큰을 판별하며 수동 인증 체이닝이 제거된다.
- [ ] 분산된 실행 환경 판별 및 UTC·토큰 해시 헬퍼 중복이 단일 진실 공급원으로 통일된다.
- [ ] 인증·OAuth·설정·`/mcp` 통합 테스트 및 전체 백엔드 순차 테스트(`uv run pytest`)가 통과한다.
