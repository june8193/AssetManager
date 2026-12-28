# 02 — OAuth 클라이언트 수명주기 캡슐화 및 관리자 라우터 ORM 누수 제거

**Spec:** [spec.md](../spec.md)

**What to build:** OAuth 클라이언트의 생성·조회·삭제 수명주기를 OAuth 도메인 모듈로 완전히 캡슐화해 관리자 OAuth 라우터의 직접 ORM 쿼리 및 커밋을 제거한다.

**Blocked by:** `01-unified-revocation-and-bearer-auth`

**Status:** ready-for-agent

- [ ] 관리자 OAuth 라우터에 `OAuthClient` 직접 ORM 쿼리·삭제·커밋이 남아 있지 않고 모두 OAuth 도메인 모듈 인터페이스를 호출한다.
- [ ] 클라이언트 목록 조회·등록·삭제 및 삭제 시 연관 토큰 무효화 계약이 기존과 동일하게 동작한다.
- [ ] 관리자 OAuth 통합 테스트 및 전체 백엔드 순차 테스트(`uv run pytest`)가 통과한다.
