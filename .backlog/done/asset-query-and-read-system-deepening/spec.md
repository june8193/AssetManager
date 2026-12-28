# Spec: 백엔드 읽기·시스템 조회 도메인 모듈 심화 및 AssetQuery 통과 계층 제거

## Problem Statement (문제 정의)

운영 환경의 `/mcp`(Streamable HTTP)와 텔레그램 봇·장마감 스케줄러가 모두 FastAPI와 동일 프로세스에서 실행되어 원격 HTTP 조회 어댑터의 프로덕션 호출자가 0건임에도, 25개 메서드짜리 조회 포트와 정규화·HTTP 어댑터 계층(1,342라인)이 유지되고 있다. 반대로 정작 웹 라우터·MCP·텔레그램이 공유해야 할 읽기·시스템 도메인 모듈이 비어 있어 시장·관심종목·대시보드 로직이 라우터와 인프로세스 어댑터 사이에 중복 드리프트되고, 인프로세스 어댑터가 시스템 라우터를 역방향 임포트해 `HTTPException`을 가로채는 구조가 발생했다(신규 뉴스·펀더멘털 MCP 도구는 이미 포트를 우회해 이원화).

## Solution (해결 방안)

*(승인된 안 A 적용)* 라우터에 머물던 DB 탐색·Read-Only SQL 검증·로그 조회·시장 시계열 병합·휴장일 판정·관심종목 시세·시세 갱신 쿨다운 정책을 깊은 백엔드 도메인 모듈로 추출한다. 이어서 웹 라우터·전체 25개 MCP 도구·텔레그램이 모두 백엔드 도메인 모듈을 직접 호출하도록 일원화하고, 프로덕션 미사용 원격 HTTP 조회 어댑터·정규화 계층·얕은 조회 포트 통과 계층을 제거한다.

## User Stories (사용자 스토리)

1. As a 사용자(웹·MCP·텔레그램), I want 시장 시계열 병합, 휴장일 판정, 관심종목 시세, 시세 갱신 쿨다운, DB 탐색·로그 조회가 어느 채널에서 호출해도 100% 동일한 규칙과 스키마로 동작하기를, so that 채널 간 패리티 버그나 정책 우회가 발생하지 않는다.
2. As a 개발자, I want MCP 도구 25종 전체가 신규 뉴스·펀더멘털 도구와 동일하게 백엔드 도메인 모듈을 직접 호출하고 미사용 HTTP 어댑터 통과 계층이 사라지기를, so that 새 조회 기능을 추가할 때 여러 중간 어댑터 파일을 반복 수정하지 않아도 된다.

## Implementation Decisions (구현 결정사항)

- **백엔드 읽기·시스템 도메인 모듈 추출**: Read-Only SQL 검증·SQLite 테이블/스키마 조회·시스템 로그 조회(시스템 점검 모듈), 시장 지수 시계열+당일 실시간가 병합·국가별 타임존 휴장일 판정(시장 조회 모듈), 관심종목 시세 조회, 수동 시세 갱신 쿨다운 정책을 HTTP 라우터에서 분리해 `HTTPException`에 의존하지 않는 깊은 도메인 모듈로 내린다.
- **단일 진입 구조(안 A 확정)**: FastAPI 라우터, 내장 Streamable HTTP `/mcp` 도구 25종 전체, 텔레그램 봇·스케줄러가 모두 동일한 백엔드 도메인 모듈(DB 세션·프로바이더 주입 기반)을 직접 호출하도록 통일한다.
- **역방향 의존 제거**: 어댑터가 시스템 라우터를 임포트하고 `HTTPException`을 잡아 재변환하던 구조를 완전히 제거한다.
- **얕은 통과 계층 축소(삭제 테스트 적용)**: 프로덕션 호출자 0건인 원격 HTTP 조회 어댑터, 정규화 계층, 얕은 조회 포트 래퍼 및 양대 어댑터 대조 전용 보일러플레이트를 제거하고, MCP 설정 가이드 문서의 도구 수(25종)와 구동·아키텍처 설명을 현행화한다.
- **ADR 정합성**: ADR-0005(원격 Streamable HTTP `/mcp` + 백엔드 공용 모듈)와 완전 정합하며, 별도 로컬 stdio → HTTP MCP 모드를 영구 폐기하는 결정은 필요 시 짧은 후속 ADR로 기록할 수 있다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 중간 통과 어댑터가 아니라, 백엔드 도메인 모듈 공개 인터페이스와 FastAPI/내장 `/mcp` 통합 엔드포인트의 외부 관찰 결과를 검증한다.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  - **백엔드 읽기·시스템 도메인 모듈 공개 인터페이스 + `FakeMarketAdapter` + 인메모리 SQLite**: Catches Read-Only SQL 인젝션/비SELECT 차단, 시계열+당일 실시간가 병합, 국가별 타임존 휴장일 판정, 시세 갱신 쿨다운 정책 회귀 / Misses FastAPI HTTP 라우팅 및 MCP JSON-RPC 래핑 오류
  - **FastAPI + 내장 Streamable HTTP `/mcp` 통합 심 (`TestClient` + `FakeMarketAdapter` + 인메모리 SQLite)**: Catches 전체 25개 MCP 도구 등록·인자 전달·JSON 직렬화(`datetime` ISO 문자열 등)·RBAC·웹 라우터 ↔ MCP 응답 정합성 회귀 / Misses 외부 시세·뉴스 API 실제 네트워크 응답 변화
- **참고할 기존 테스트 패턴(Prior art)**: `FakeMarketAdapter`와 인메모리 SQLite를 FastAPI 의존성으로 주입해 `/mcp` 세션을 열고 도구를 호출하는 통합 테스트 및 텔레그램 핸들러 테스트.

## Out of Scope (범위 제외 사항)

- 기존 25개 MCP 도구 이름·파라미터·응답 스키마 변경.
- 외부 시세·뉴스 제공자 구현 변경.
- 인증·OAuth 미들웨어 리팩토링(별도 스펙 `auth-oauth-access-control-deepening`에서 다룸).

## Further Notes (기타 참고사항)

- `kiwoom-sync-gateway-deepening`과 `portfolio-valuation-fx-price-deepening` 완료 이후 진행하면 의존 변경 충돌을 피할 수 있다.
- 백엔드 검증은 순차 실행(`uv run pytest`)을 사용한다.
