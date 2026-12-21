# AssetManager Tailscale Funnel (:443) 안전 전환 및 롤백 가이드

이 문서는 AssetManager를 단일 포트(`8000`) 운영 모드로 전환하고, 동일 호스트에서 운영 중인 `family-time`과 충돌 없이 **Tailscale Funnel `:443`** 퍼블릭 엔드포인트로 안전하게 전환 및 롤백하는 운영 절차를 정의합니다.

---

## 1. `family-time` 공존 매트릭스 (격리 불변식)

동일 호스트(`seongeuns-macbook-air.tail9df66b.ts.net`)에서 두 서비스가 충돌 없이 동시 운영되도록 아래 4개 축을 완전히 분리합니다.

| 격리 항목 | AssetManager | family-time (기존 운영) |
| :--- | :--- | :--- |
| **로컬 백엔드 포트** | `8000` (단일 포트 FastAPI + 정적 `dist` 서빙) | `8100` |
| **Tailscale Funnel 포트** | `:443` (`https://<host>.ts.net`) | `:8443` (`https://<host>.ts.net:8443`) |
| **세션 쿠키 이름** | `assetmanager_session` | `familytime_session` |
| **Google OAuth & State Secret** | AssetManager 전용 OAuth Client / 전용 `oauth_state_secret` | family-time 전용 OAuth Client / 별도 Secret |

> [!IMPORTANT]
> Tailscale Funnel 전환 시 `:8443`에 바인딩된 `family-time` 설정은 절대 수정하거나 초기화(`tailscale serve reset`)하지 마세요. 반드시 `:443` 포트 대상 명령만 사용합니다.

---

## 2. 전환 전 사전 준비 체크리스트

퍼블릭 노출 전 아래 항목을 모두 완료하고 로컬/Tailnet 환경에서 먼저 검증하세요.

- [ ] **Google Cloud Console OAuth 클라이언트 준비**
  - `family-time`과 별도의 OAuth 2.0 웹 애플리케이션 클라이언트 생성
  - 승인된 리디렉션 URI에 `https://<host>.ts.net/api/auth/google/callback` 등록
- [ ] **`settings.toml` `[auth]` 설정 완료** (`settings.toml.example` 참고)
  - `google_client_id`, `google_client_secret`, `google_redirect_uri` 입력
  - `oauth_state_secret`에 32바이트 이상 무작위 hex 시크릿 설정 (`openssl rand -hex 32`)
  - `session_cookie_name = "assetmanager_session"`, `session_cookie_secure = true`, `dev_auth_bypass = false` 확인
  - `admin_emails` 및 `viewer_emails` 화이트리스트 등록
- [ ] **단일 포트 운영 서버 기동 및 로컬 검증**
  - `uv run scripts/run_prod.py` 실행 (프론트엔드 빌드 후 FastAPI `8000` 단일 포트 기동)
  - `http://localhost:8000` 접속 시 로그인 게이트 화면 표시 및 `GET /api/auth/me`의 `200` (`authenticated: false`) 응답 확인
  - `GET /api/dashboard/summary` 등 보호 API가 미인증 시 `401` 반환 확인
  - 응답 헤더에 `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` 포함 확인
- [ ] **MCP Bearer Key 발급 및 클라이언트 연동 확인**
  - 데스크탑 시스템 설정 UI(또는 `settings.toml`)에서 `mcp_api_key` 발급
  - 안티그래비티 `mcp_config.json`의 `/mcp` `Authorization: Bearer <mcp_api_key>` 반영 후 MCP 조회/시세 갱신 도구 정상 동작 확인
- [ ] **현재 Tailscale Serve/Funnel 상태 백업 확인**
  ```bash
  tailscale serve status
  ```
  - 출력 결과에서 `family-time`의 `:8443 -> http://127.0.0.1:8100` 매핑이 살아있는지 확인합니다.

---

## 3. Tailscale Funnel `:443` 안전 전환 절차

1. **기존 `:443` Serve 규칙이 있다면 확인 후 `:443` Funnel로 전환**:
   ```bash
   tailscale funnel --bg --https=443 8000
   ```
   *(동일 의미의 기본 포트 명령: `tailscale funnel --bg 8000`)*

2. **매핑 상태 검증**:
   ```bash
   tailscale serve status
   ```
   - `https://<host>.ts.net` (`:443`, Funnel on) → `http://127.0.0.1:8000` 확인
   - `https://<host>.ts.net:8443` (`:8443`, Funnel on) → `http://127.0.0.1:8100` (`family-time`)가 그대로 유지되는지 확인

---

## 4. 전환 후 사후 검증 체크리스트

- [ ] **외부 네트워크(Tailscale VPN 꺼진 모바일 LTE/5G 등) 접속 확인**
  - `https://<host>.ts.net` 접속 시 로그인 게이트 화면 렌더링
  - Google 로그인(Admin 계정) 후 대시보드 정상 진입 및 쿠키 `assetmanager_session` (`HttpOnly`, `Secure`, `SameSite=Lax`) 발급 확인
- [ ] **Viewer 계정 및 비인가 계정 검증**
  - Viewer 화이트리스트 계정 로그인 시 조회 전용 UI 렌더링 및 편집/시스템 메뉴 숨김 확인
  - 화이트리스트 외 Google 계정 로그인 시 `403` 차단 확인
- [ ] **로그아웃 및 PWA 캐시 격리 확인**
  - 로그아웃 후 보호 API(`GET /api/dashboard/summary`)가 `401` 반환 및 로그인 화면 복귀 확인
  - 브라우저 DevTools Application → Cache Storage에 `/api/` 자산 응답이 캐시되지 않았는지 확인
- [ ] **`family-time` 공존 정상 동작 확인**
  - `https://<host>.ts.net:8443` 접속 및 `familytime_session` 쿠키가 AssetManager 로그인/로그아웃에 영향받지 않는지 확인
- [ ] **MCP 원격/OAuth 호출 검증**
  - `/mcp` 엔드포인트에서 OAuth 2.1 Bearer 토큰 및 `mcp_api_key` Bearer 인증으로 도구 정상 동작 확인 (`viewer`는 시스템 4종 차단), REST `/api/*`에서 Bearer/`X-API-Key` 차단(`401`) 확인

---

## 5. 장애 시 즉시 롤백 절차

문제 발생 시 아래 명령으로 **AssetManager(`:443`)의 퍼블릭 Funnel만 즉시 차단**합니다. (`family-time`의 `:8443`은 영향받지 않습니다.)

1. **퍼블릭 Funnel `:443` 즉시 비활성화**:
   ```bash
   tailscale funnel --https=443 off
   ```

2. **(선택) Tailnet 내부망 전용 Serve로 복귀**:
   ```bash
   tailscale serve --bg --https=443 8000
   ```

3. **롤백 상태 확인**:
   ```bash
   tailscale serve status
   ```
   - `:443`에서 `(Funnel on)`이 제거되었는지 확인
   - `:8443`의 `family-time` Funnel이 여전히 정상 동작 중인지 확인
