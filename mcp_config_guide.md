# 안티그래비티 및 원격 MCP 서버 설정 가이드 (AssetManager)

이 문서는 Gemini 앱, Antigravity 등 MCP 클라이언트가 AssetManager의 원격 **Streamable HTTP (`/mcp`)** 엔드포인트에 연결해 자산 현황, 시세, 뉴스·종목 실적, 지출, 리스크 및 서버 DB/로그 조회 도구를 사용할 수 있도록 설정하는 가이드입니다.

---

## 1. 연결 방식 개요

AssetManager는 단일 포트 FastAPI 백엔드 내부에 **`/mcp` (Streamable HTTP)** 엔드포인트와 **OAuth 2.1 인증 서버**를 내장하고 있으며, 두 가지 인증 방식을 병행 지원합니다.

| 연결 방식 | 대상 클라이언트 | 인증 수단 | 권한 범위 |
| :--- | :--- | :--- | :--- |
| **방법 A: OAuth 2.1 (PKCE + DCR / 사전 등록)** | Gemini 앱, Claude 등 URL 기반 원격 MCP 클라이언트 | Google 로그인 + 권한 동의 화면 (1시간 Access Token / 180일 슬라이딩 Refresh Token) | 화이트리스트 역할(`admin` / `viewer`) 실시간 상속 |
| **방법 B: 정적 `mcp_api_key` (Bearer 헤더)** | Antigravity, CLI 등 정적 헤더 지원 클라이언트 | `Authorization: Bearer <mcp_api_key>` | 전체 25개 도구 허용 (`admin` 수준) |

> **보안 격리 참고**:
> - OAuth Access Token과 `mcp_api_key`는 `/mcp` 엔드포인트에서만 유효하며, REST `/api/*` 엔드포인트는 세션 쿠키 전용으로 유지됩니다.
> - `viewer` 역할의 OAuth 연결은 `refresh_market_prices`를 포함한 21개 도구를 사용할 수 있으나, 시스템 DB·로그 4개 도구(`get_db_tables`, `get_db_schema`, `execute_db_query`, `get_system_logs`) 호출은 차단됩니다.

---

## 2. 방법 A: OAuth 2.1 원격 URL 연결 (Gemini 앱 등)

1. 서버가 퍼블릭 URL(예: `https://<your-tailscale-host>/mcp`)로 노출되어 있고 `[auth]` Google OAuth 및 화이트리스트(`admin_emails` / `viewer_emails`)가 설정되어 있어야 합니다.
2. 원격 MCP 클라이언트에 서버 URL(`https://<your-tailscale-host>/mcp`)을 등록합니다.
3. 클라이언트가 `/mcp`의 `401 WWW-Authenticate` 챌린지 및 `/.well-known/oauth-protected-resource` 메타데이터를 통해 동적 클라이언트 등록(`POST /oauth/register`)과 Google 로그인·권한 동의를 자동으로 진행합니다.
   - 수동 Client ID / Client Secret 입력이 필요한 클라이언트는 **데스크탑 시스템 설정 → 접근 권한 및 인증 관리 → 사전 등록 OAuth 클라이언트**에서 발급한 값을 사용하세요.
4. 연결 해제 및 관리는 모바일 설정(`/m/settings`) 또는 데스크탑 시스템 설정에서 즉시 수행할 수 있습니다.

---

## 3. 방법 B: Antigravity `mcp_config.json` 원격 HTTP 연결

안티그래비티(Antigravity)는 전역 또는 프로젝트별 `mcp_config.json`에서 원격 HTTP URL(`serverUrl`)과 `Authorization: Bearer` 헤더를 직접 지정해 연결합니다.

- **프로젝트별 로컬 설정**: `[프로젝트 루트]\.agents\mcp_config.json`
- **전역 설정**: `C:\Users\<사용자명>\.gemini\config\mcp_config.json`

### 1) 로컬 개발 서버 연결 (`http://localhost:8000/mcp`)

```json
{
  "mcpServers": {
    "assetmanager": {
      "serverUrl": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <발급받은_MCP_API_KEY>"
      }
    }
  }
}
```

### 2) 퍼블릭 Tailscale Funnel 원격 연결 (`https://.../mcp`)

**데스크탑 시스템 설정 → 접근 권한 및 인증 관리**에서 발급한 `mcp_api_key`를 `Authorization: Bearer` 헤더에 입력합니다.

```json
{
  "mcpServers": {
    "assetmanager": {
      "serverUrl": "https://seongeuns-macbook-air.tail9df66b.ts.net/mcp",
      "headers": {
        "Authorization": "Bearer <발급받은_MCP_API_KEY>"
      }
    }
  }
}
```

---

## 4. 백엔드 서버 기동 및 단일 아키텍처

AssetManager는 FastAPI 웹 라우터, 내장 Streamable HTTP `/mcp` 엔드포인트(25종 도구), 텔레그램 봇·스케줄러를 **단일 프로세스**에서 실행하며, 세 채널 모두 동일한 백엔드 도메인 모듈을 직접 호출합니다. 별도의 로컬 stdio MCP 프로세스나 HTTP 루프백·중간 조회 어댑터 계층은 사용하지 않습니다.

* 개발/테스트용 실행:
  ```powershell
  uv run scripts/dev.py
  ```
* 운영 서버 실행:
  ```powershell
  uv run scripts/run_prod.py
  ```

---

## 5. 지원하는 MCP 도구 목록 (총 25종)

* **자산 및 성과 분석 (8종)**: `get_asset_summary`, `get_asset_ratios`, `get_portfolio_status`, `get_yearly_stats`, `get_monthly_stats`, `get_daily_stats`, `get_snapshots`, `get_transactions`
* **시장 및 종목 정보 (5종)**: `get_watchlist_prices`, `get_market_history`, `get_stock_history`, `refresh_market_prices`, `check_market_holiday`
* **지출 관리 (3종)**: `get_expense_categories`, `get_expense_summary`, `get_expenses`
* **벤치마크 및 리스크 분석 (2종)**: `get_benchmark_attribution`, `get_portfolio_volatility`
* **국내·미국 뉴스 검색 (2종)**: `search_kr_news`, `search_us_news`
* **종목 실적·재무·ETF 메타 조회 (1종)**: `get_stock_fundamentals`
* **원격 서버 DB 및 시스템 로그 점검 (4종, `admin` / `mcp_api_key` 전용)**:
  * `get_db_tables`: 서버 DB 테이블 목록 및 레코드 수 조회
  * `get_db_schema`: 특정 테이블의 컬럼, 데이터 타입 및 제약 조건 조회
  * `execute_db_query`: Read-Only SELECT SQL 실행 (최대 500행 제한)
  * `get_system_logs`: 서버 PC 백엔드 최신 시스템/에러 로그 조회
