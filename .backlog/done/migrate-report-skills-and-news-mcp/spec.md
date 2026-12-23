# Spec: 정기 리포트 스킬 6종 글로벌 플러그인 이관 및 뉴스·펀더멘털 MCP 도구화

## Problem Statement (문제 정의)

정기 리포트 작성 스킬 6종(`asset-monthly-report`, `korea-daily-index-report`, `korea-weekly-index-report`, `stock-weekly-report`, `us-daily-index-report`, `us-weekly-index-report`)이 AssetManager 로컬 리포지토리에 묶여 있으며, 그중 3종은 로컬 파이썬 CLI 스크립트(네이버 뉴스 검색, Yahoo Finance 미국 뉴스 검색, 한·미 종목 실적·재무 조회)와 로컬 설정에 강하게 결합되어 있다. 이로 인해 AssetManager 워크스페이스 외부나 macOS/Windows 간 범용 실행이 불가능하고, 이미 글로벌 플러그인(`jun-agy-plugins`)으로 이관된 인터랙티브 스킬들과 관리 위치가 이원화되어 있다.

## Solution (해결 방안)

1. 로컬 파이썬 CLI 스크립트에 흩어져 있던 기사 원문 추출, 국내·미국 뉴스 검색, 종목 실적·재무 조회 로직을 AssetManager 백엔드 공용 서비스로 승격하고, 원격 Streamable HTTP MCP 서버에 읽기 전용 도구 3종(`search_kr_news`, `search_us_news`, `get_stock_fundamentals`)을 추가한 뒤 기존 로컬 CLI 스크립트 4종을 완전 제거한다.
2. 정기 리포트 스킬 6종을 `jun-agy-plugins`(`asset-manager` 플러그인)로 완전 이관하고, 로컬 스크립트 호출을 신규 원격 MCP 도구 호출로 전환하며, AssetManager 리포지토리 내 중복 스킬을 삭제(`release-assetmanager`만 유지)해 단일 진실 공급원(SSOT)을 확립한다.

## User Stories (사용자 스토리)

1. As an 에이전트 사용자, I want 정기 리포트 스킬 6종을 어떤 워크스페이스나 OS(Windows/macOS)에서든 글로벌 플러그인으로 호출할 수 있기를 원한다, so that AssetManager 개발 리포지토리를 열지 않고도 일간·주간·월간 리포트를 생성할 수 있다.
2. As an 에이전트 사용자, I want 국내·미국 시황 및 종목 뉴스(원문 본문 포함)를 로컬 CLI 실행이나 로컬 네이버 API 키 설정 없이 원격 AssetManager MCP 도구로 조회할 수 있기를 원한다, so that 클라이언트 환경에 구애받지 않고 동일한 뉴스 품질로 보고서를 작성할 수 있다.
3. As an 에이전트 사용자, I want 한·미 개별 주식(차기 실적발표일, 최근 분기 매출·영업이익·순이익·FCF 및 YoY/QoQ)과 ETF 메타 정보를 원격 AssetManager MCP 도구로 조회할 수 있기를 원한다, so that 종목 주간 리포트가 일관되고 구조화된 펀더멘털 데이터를 기반으로 작성된다.
4. As an 에이전트 사용자, I want `assetmanager` MCP가 미연결이거나 도구 호출에 실패했을 때 임의 웹검색 폴백이나 수치 추정 없이 즉시 오류를 알리고 중단하기를 원한다, so that 부정확한 시황·재무 수치가 Google Docs 보고서에 혼입되는 사고를 방지할 수 있다.
5. As an 에이전트 사용자, I want 보고서 초안 작성 및 과거 `.md` 아카이브 조회 시 대상 워크스페이스의 워킹 트리를 오염시키지 않기를 원한다, so that 다른 프로젝트 작업 중에도 안전하게 리포트를 생성할 수 있다.
6. As a 저장소 관리자, I want 이관된 리포트 스킬 6종이 AssetManager 로컬 리포지토리에서 제거되고 아키텍처 결정(ADR)과 인덱스 문서가 최신 상태로 갱신되기를 원한다, so that 스킬 중복 로딩과 단일 진실 공급원(SSOT) 분열을 방지할 수 있다.

## Implementation Decisions (구현 결정사항)

### 1. 경량 아키텍처 및 비동기 안전성
- 신규 MCP 도구 3종(`search_kr_news`, `search_us_news`, `get_stock_fundamentals`)은 DB가 아닌 외부 API(네이버 Open API, Yahoo Finance)를 조회하므로 FastAPI REST API 엔드포인트나 `AssetQueryPort` 어댑터를 추가하지 않고, 백엔드 공용 서비스 모듈을 MCP 도구 레이어에서 직접 호출하는 경량 구조로 구현한다.
- 동기 `yfinance` 라이브러리 호출(`Ticker.news`, `Search`, `calendar`, 재무제표 조회)은 FastMCP/FastAPI 비동기 이벤트 루프 블로킹을 방지하기 위해 반드시 워커 스레드(`asyncio.to_thread`)로 격리한다.
- 기사 원문 본문 병렬 추출(`fetch_articles_bodies`)은 이미 비동기 컨텍스트에서 실행되므로 `asyncio.run`을 사용하지 않고 직접 `await`로 호출한다.

### 2. 권한, 어노테이션 및 오류 처리 정책
- 신규 MCP 도구 3종은 모두 공개 시장·재무 정보를 조회하는 읽기 전용 도구이므로 `readOnlyHint=True` 어노테이션을 적용하고, 관리자 전용 도구 제한 목록에는 포함하지 않아 `viewer` 역할에서도 호출을 허용한다.
- MCP 서버 안내 지침(`MCP_SERVER_INSTRUCTIONS`)에 뉴스(`search_kr_news`, `search_us_news`) 및 종목 펀더멘털(`get_stock_fundamentals`) 도구 안내를 추가한다.
- 모든 MCP 도구 함수는 입력 검증 실패, 설정 누락, 외부 API/네트워크 오류 발생 시 예외를 전파하지 않고 기존 도구와 동일하게 `{"error": "..."}` 형식의 딕셔너리를 반환한다.

### 3. 확정된 MCP 도구 3종 입출력 계약 (설계 인터뷰 합의 출처)

- **`search_kr_news`** (네이버 뉴스 검색 + 원문 추출)
  - 입력: `query: str` (필수, 공백 불가), `display: int = 10` (1~50 클램핑), `sort: Literal["date", "sim"] = "date"`, `date: Optional[str] = None` (`YYYY-MM-DD`), `days: Optional[int] = None` (1 이상), `fetch_body: bool = True`, `max_chars: int = 1500` (0 이하 무제한, 양수 시 최대 5000 클램핑)
  - 출력:
```json
{
  "query": "코스피 마감",
  "date_range": { "start_date": "2026-12-23", "end_date": "2026-12-23" },
  "count": 1,
  "items": [
    {
      "title": "코스피, 외국인 매수세에 상승 마감",
      "link": "https://n.news.naver.com/...",
      "originallink": "https://...",
      "pub_date": "2026-12-23",
      "description": "네이버 API 요약 스니펫...",
      "body": "추출된 기사 원문 본문 (실패 시 빈 문자열)"
    }
  ]
}
```
  - 동작 규칙: 네이버 API 429 응답 시 지수 백오프 재시도, 날짜 필터 지정 시 페이지네이션 수행 및 `sort="date"` 기준 범위 이전 날짜 도달 시 조기 종료.

- **`search_us_news`** (Yahoo Finance 미국 시장/종목 뉴스 + 원문 추출)
  - 입력: `ticker: str = "^GSPC"`, `limit: int = 5` (1~30 클램핑), `days: Optional[int] = None`, `fetch_body: bool = True`, `max_chars: int = 1500` (0 이하 무제한, 양수 시 최대 5000 클램핑)
  - 출력:
```json
{
  "ticker": "^GSPC",
  "count": 1,
  "items": [
    {
      "title": "S&P 500 closes higher on tech rally",
      "link": "https://finance.yahoo.com/...",
      "publisher": "Reuters",
      "pub_date": "2026-12-22",
      "summary": "Yahoo Finance 요약 스니펫...",
      "body": "추출된 영문 기사 원문 본문 (실패 시 빈 문자열)"
    }
  ]
}
```
  - 동작 규칙: `Ticker.news` 우선 조회 후 실패/빈 결과 시 `Search` 폴백, URL/제목 기준 중복 제거 및 최신순 정렬.

- **`get_stock_fundamentals`** (한·미 종목 실적발표일 + 분기 재무 / ETF 메타)
  - 입력: `ticker: str` (필수 — 미국 티커 또는 국내 6자리 종목코드; 국내 6자리는 `.KS` 우선 조회 후 `.KQ` 자동 폴백)
  - 출력 (일반 주식, `quote_type != "ETF"`):
```json
{
  "symbol": "GOOGL",
  "name": "Alphabet Inc.",
  "quote_type": "EQUITY",
  "currency": "USD",
  "next_earnings_date": "2027-01-28",
  "latest_quarter": "2026-09-30",
  "metrics": {
    "revenue": { "value": 88268000000, "formatted": "88.27B USD", "growth": "YoY +15.1%" },
    "operating_income": { "value": 28521000000, "formatted": "28.52B USD", "growth": "YoY +33.6%" },
    "net_income": { "value": 26301000000, "formatted": "26.30B USD", "growth": "YoY +33.6%" },
    "fcf": { "value": 17637000000, "formatted": "17.64B USD", "growth": "YoY -22.0%" }
  }
}
```
  - 출력 (ETF, `quote_type == "ETF"`):
```json
{
  "symbol": "SOXQ",
  "name": "Invesco PHLX Semiconductor ETF",
  "quote_type": "ETF",
  "currency": "USD",
  "category": "Technology",
  "expense_ratio_pct": 0.19,
  "total_assets": 512000000,
  "total_assets_formatted": "512.00M USD",
  "dividend_yield_pct": 0.65
}
```
  - 동작 규칙: FCF 미제공 시 `영업현금흐름 - |CapEx|`로 산출, 5분기 이상이면 YoY·부족하면 QoQ 증감률 산출(없으면 `""`), 결측(NaN)·누락 시 크래시 없이 `value: null`, `formatted: "정보 없음"`, `next_earnings_date: "미정 (차기 실적발표 예정일 정보 없음)"` 반환.

### 4. 레거시 CLI 제거 및 글로벌 플러그인 이관 정책
- 공용 서비스 및 MCP 도구 이전 완료 후, 기존 로컬 뉴스·펀더멘털·원문 추출 CLI 스크립트 4종과 해당 스크립트 전용 레거시 테스트는 래퍼를 남기지 않고 완전 삭제한다.
- 이관 대상 리포트 스킬 6종은 글로벌 `asset-manager` 플러그인으로 이동하고, 플러그인 버전을 `0.2.0`에서 `0.3.0`으로 상향하며 플러그인 안내 문서를 갱신한다.
- 이관된 6종 스킬은 공통으로 다음 규칙을 포함한다:
  - 원격 MCP 식별자 `assetmanager` (`asset-manager_assetmanager`) 명시.
  - **엄격 모드 가드레일**: `assetmanager` MCP 미연결 또는 도구 호출 실패(`error` 반환 포함) 시 웹검색 등 임의 폴백이나 수치 추정을 수행하지 않고 즉시 사용자에게 오류 상태를 알린 뒤 중단한다.
  - 임시 마크다운 생성 및 과거 `.md` 파일 다운로드 경로를 현재 워크스페이스 `scratch/` 대신 OS 임시 디렉토리 또는 아티팩트 `scratch/` 경로로 지정한다.
- 이관 완료 후 AssetManager 로컬 리포지토리에서 6개 리포트 스킬을 삭제(`release-assetmanager`만 유지)하고, 기존 `ADR-0004`·`ADR-0001`을 갱신하는 신규 `ADR-0005`를 작성하며, 리포트 인덱스 문서 및 스킬 계약 테스트를 갱신한다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 내부 구현 세부사항이 아닌 MCP 도구 공개 인터페이스, 서비스 함수의 외부 관찰 동작(입출력 스키마, 폴백, 에러 처리), 그리고 저장소/문서 계약 정합성을 검증한다.
- **핵심 모듈 및 사전 합의된 테스트 심 (Pre-agreed Seams)**:
  1. **Streamable HTTP `/mcp` 엔드포인트 심 (최상위 통합 심)**: Catches MCP 도구 등록 누락(25종 집합 일치), JSON-RPC 입출력 직렬화 오류, `readOnlyHint` 어노테이션 및 `instructions` 누락, 인프로세스 실행 시 이벤트 루프 블로킹·HTTP 루프백 발생 / Misses 실제 네이버 Open API·Yahoo Finance 라이브 응답 포맷 변경 및 운영 서버 네트워크 IP 차단 여부.
  2. **뉴스·펀더멘털 서비스 공개 함수 심 (단위·엣지 케이스 심)**: Catches 네이버 429 백오프 재시도, 날짜 필터(`date`/`days`)·조기 종료, 기사 HTML 원문 추출 및 폴백, 국내 6자리 종목코드 `.KS`/`.KQ` 자동 판별, ETF 분기, FCF 산출(`OCF - |CapEx|`), 결측(NaN)·파라미터 클램핑/검증 오류 / Misses MCP 프로토콜 래핑 및 인증 미들웨어 동작.
  3. **레포지토리·문서 계약 테스트 심 (정합성 심)**: Catches 이관 완료된 로컬 스킬 잔존(중복 로딩), 삭제된 레거시 CLI 스크립트 참조 잔존, ADR 상태 갱신 누락, 리포트 인덱스 문서 누락 / Misses 실제 LLM 런타임에서의 Google Docs 변환 렌더링 품질.
- **참고할 기존 테스트 패턴 (Prior art)**:
  - 기존 Streamable HTTP `/mcp` 22종 전체 도구 목록·인프로세스 호출·어노테이션·지침 통합 테스트.
  - 기존 네이버 뉴스, 미국 뉴스, 종목 펀더멘털, 기사 본문 추출 단위 테스트(HTTP 및 `yfinance` 목킹 패턴).
  - 기존 스킬·Google Drive 참조·ADR 상태 검증 계약 테스트.
- **테스트 실행 제약**: SQLite 인메모리 락 경합 방지를 위해 백엔드 전체 테스트는 반드시 병렬 옵션 없이 기본 순차 실행한다.

## Out of Scope (범위 제외 사항)

- 운영 서버(`jun-assetmanager.duckdns.org`) 실제 배포·재기동 및 운영 환경 네이버 API 키(`NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`) 등록.
- 프론트엔드 웹 UI용 뉴스·펀더멘털 FastAPI REST 엔드포인트 및 `AssetQueryPort` 메서드 추가.
- 리포지토리 개발·배포 전용 스킬인 `release-assetmanager` 이관.

## Further Notes (기타 참고사항)

- 운영 서버 배포 직후 운영 환경 설정에 네이버 API 키가 등록되어 있는지 확인하고, 원격 환경에서 네이버 기사 원문 크롤링 및 `yfinance` 호출이 IP 차단 없이 정상 동작하는지 1회 점검이 필요하다.
- 네이버 API 키와 Yahoo Finance 호출이 원격 서버로 일원화되므로, 클라이언트 워크스페이스나 로컬 머신에 별도 API 키를 배포할 필요가 없어진다.
