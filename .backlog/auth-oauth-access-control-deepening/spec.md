# Spec: 인증·OAuth 2.1·접근 제어 모듈 심화 및 연쇄 폐기·ORM 누수 제거

## Problem Statement (문제 정의)

사용자 자격 폐기, 요청 인증(세션·정적 MCP API 키·OAuth Bearer), OAuth 클라이언트 관리, 실행 환경 판별 책임이 여러 모듈에 분산되어 있다. 화이트리스트 제거 시 설정 모듈이 세션 폐기와 OAuth 폐기를 매번 수동 2회 호출해야 하고, `/mcp` 엔드포인트가 API 키·OAuth 검증과 DB 세션을 수동 조립하며, 관리자 OAuth 라우터가 도메인 모듈을 거치지 않고 OAuth 클라이언트 ORM을 직접 쿼리·삭제하고 있다.

## Solution (해결 방안)

이메일 기준 연쇄 자격 폐기(세션+OAuth), 통합 Bearer 인증(정적 키+OAuth 토큰), OAuth 클라이언트 수명주기(생성·조회·삭제), 단일 실행 환경 판별을 응집된 인증·접근 제어 모듈 뒤로 캡슐화한다.

## User Stories (사용자 스토리)

1. As a 관리자, I want 화이트리스트에서 사용자를 제거할 때 단일 호출로 해당 이메일의 웹 세션과 OAuth 연결·토큰이 원자적으로 모두 폐기되기를, so that 폐기 누락으로 인한 권한 잔존 보안 사고를 원천 차단할 수 있다.
2. As a 개발자, I want `/mcp` Bearer 인증과 관리자 OAuth 클라이언트 관리가 내부 ORM 구조나 인증 수단 조합을 몰라도 단일 도메인 인터페이스로 동작하기를, so that 인증 수단이나 역할 정책이 바뀔 때 수정 지점이 한 곳으로 수렴한다.

## Implementation Decisions (구현 결정사항)

- **연쇄 자격 폐기 단일화**: 이메일 목록을 받아 웹 세션과 OAuth 연결·토큰을 한 트랜잭션 안에서 모두 폐기하는 단일 인터페이스를 제공하고, 설정 모듈의 이중 수동 호출을 교체한다.
- **통합 Bearer 인증 및 환경 판별 단일화**: 정적 MCP API 키와 OAuth 2.1 액세스 토큰 검증을 단일 인증 인터페이스로 통합하고, `/mcp` 계층의 수동 DB 세션 개폐와 수동 인증 체이닝을 제거한다. 분산된 실행 환경 판별(`testing`/`dev`/`prod`)과 UTC·토큰 해시 헬퍼 중복을 단일 진실 공급원으로 통일한다.
- **OAuth 클라이언트 수명주기 캡슐화**: 생성·목록 조회·삭제(연관 토큰 정리 포함)를 OAuth 도메인 모듈 인터페이스로 일원화하고 관리자 라우터의 직접 ORM 쿼리·삭제·커밋을 제거한다.
- **기존 계약 보존**: 기존 Google OAuth 외부 어댑터(`mock` 심)와 RBAC(viewer 읽기 전용 및 admin 전용 제한) 동작 계약은 그대로 유지한다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 내부 세션/ORM 쿼리 구현이 아니라, 인증·OAuth 도메인 모듈과 FastAPI/`/mcp` 엔드포인트의 폐기·인증·인가 관찰 결과를 검증한다.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  - **인증·OAuth 도메인 모듈 + FastAPI/`/mcp` 인증 통합 심 (`TestClient` + 인메모리 SQLite)**: Catches 화이트리스트 변경 시 세션+OAuth 연쇄 폐기 누락, 정적 키/OAuth Bearer 판별 오류, viewer RBAC 우회, OAuth 클라이언트 생성·조회·삭제 정합성 회귀 / Misses 실제 Google OAuth IdP 원격 응답 변경 및 브라우저 쿠키 전송 정책 차이
- **참고할 기존 테스트 패턴(Prior art)**: Google OAuth, OAuth 2.1 DCR/PKCE/Refresh Rotation, MCP Bearer 인증 및 관리자 OAuth API 테스트.

## Out of Scope (범위 제외 사항)

- OAuth 2.1 프로토콜 스펙 변경.
- 신규 IdP 추가.
- 인증 DB 테이블 스키마 변경 및 프론트엔드 로그인 UI 변경.

## Further Notes (기타 참고사항)

- `asset-query-and-read-system-deepening` 완료 후 진행하면 `/mcp` 진입점 수정 충돌을 방지할 수 있다.
- 백엔드 검증은 순차 실행(`uv run pytest`)을 사용한다.
