# 01 — 백엔드 읽기·시스템 조회 도메인 모듈 추출

**Spec:** [spec.md](../spec.md)

**What to build:** 시스템·시장·관심종목·대시보드 라우터에 혼재된 DB 탐색·Read-Only SQL 검증·로그 조회·시장 시계열 병합·휴장일 판정·관심종목 시세·시세 갱신 쿨다운 로직을 깊은 백엔드 도메인 모듈로 추출하고 라우터를 얇은 HTTP 어댑터로 전환한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] DB 테이블·스키마·Read-Only SQL 검증·시스템 로그 조회와 시장 시계열+당일 실시간가 병합·국가별 타임존 휴장일·관심종목 시세·시세 갱신 쿨다운이 FastAPI `HTTPException`에 의존하지 않는 백엔드 도메인 모듈로 분리된다.
- [ ] 기존 웹 라우터의 응답 스키마와 HTTP 오류 코드 계약이 그대로 유지된다.
- [ ] 도메인 모듈 공개 인터페이스 단위·통합 테스트와 전체 백엔드 순차 테스트(`uv run pytest`)가 통과한다.
