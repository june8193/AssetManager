# Spec: AssetManager 공식 사용 매뉴얼 및 계산 방식 안내 페이지 (`/guide`) 구축 (`app-manual-guide-page`)

## Problem Statement (문제 정의)

가족 구성원(`Viewer`)이 처음 AssetManager 링크를 전달받았을 때 로그인 화면만 보고는 어떤 서비스인지, 홈 화면에 앱(PWA)처럼 어떻게 설치하는지, 모바일·PC에서 자산·지출·시황을 어떻게 조회하는지 바로 이해하기 어렵습니다. 또한 관리자(`Admin`) 역시 시간이 지나면 포트폴리오 내재 변동성, 자산배분 백테스트, 동적 리밸런싱 공포 단계 판정, 복리 시뮬레이션 추정, 기간 수익률 계산 방식과 월말 스냅샷·가계부 업로드·DB 관리 절차가 헷갈리기 쉽습니다. 현재 메신저 공유 시 전용 OG 미리보기 카드와 검색엔진 노출 차단(`noindex`/`robots.txt`) 기반도 마련되어 있지 않습니다.

## Solution (해결 방안)

자체 도메인의 비인증 정적/MPA 페이지(`/guide`)를 구축해 **AssetManager 전체 공식 사용 매뉴얼 & 계산 방식 레퍼런스**를 제공합니다.

- **상단(누구나 쉽게 보는 안내)**: 서비스 개요, 1분 시작하기, OS별 PWA 설치 가이드(iPhone Safari / Android Chrome), 6개 핵심 기능 쇼케이스(격리된 샘플 데이터로 캡처한 실제 앱 모바일·PC WebP 스크린샷)를 클린 라이트 톤과 친절한 설명체(`해요체`)로 제공합니다.
- **하단(헷갈릴 때 바로 찾아보는 레퍼런스)**: 실제 코드 구현 기준 `계산 방식 & 지표 사전`(카테고리 필터·키워드 검색·아코디언)과 `관리자(Admin) 운영 가이드`(접이식 체크리스트), 소소한 편의 기능, FAQ를 계층 분리해 배치합니다.
- **접근성 및 보안**: 로그인 없이 `/guide` 및 `/guide/`에 접속할 수 있고, 정적 OG/Twitter 메타태그·`1200×630` PNG OG 이미지·`X-Robots-Tag: noindex, nofollow`·`/robots.txt`(`Disallow: /`)로 메신저 미리보기 품질과 프라이버시를 동시에 확보합니다. 로그인 화면, 데스크톱 사이드바, 모바일 설정에서 언제든 재방문할 수 있도록 진입점을 연결합니다.

## User Stories (사용자 스토리)

1. As an unauthenticated family member (`Viewer`) receiving a shared link, I want a clean OG preview card and a public `/guide` manual page that opens without logging in, so that I immediately understand AssetManager's purpose and features.
2. As a mobile user (`Viewer` or `Admin`), I want clear instructions for escaping KakaoTalk's in-app browser and adding AssetManager to my iPhone (Safari) or Android (Chrome) home screen as a PWA, so that I can launch it like a native app.
3. As a user exploring the app, I want 6 interactive feature showcase tabs displaying crisp WebP screenshots captured from the real UI (mobile and PC views using isolated dummy data), so that I learn how each feature works without exposing real family financial data.
4. As an `Admin` (or curious `Viewer`), I want a searchable, filterable `계산 방식 & 지표 사전` documenting code-accurate formulas, parameters, and caveats for volatility/risk, simulations, dynamic rebalancing, and period returns, so that I can quickly recall exact calculations months later.
5. As an `Admin`, I want collapsible operational checklists for the monthly snapshot wizard, expense file upload & auto-classification rules, Kiwoom/market price sync & watchlist management, and DB backup / SQL explorer / system settings, so that I can run recurring maintenance accurately without forgetting steps.
6. As a logged-in or logged-out user on web or mobile, I want a `사용법 안내` entry point on the login screen, desktop sidebar, and mobile settings screen, so that I can revisit `/guide` anytime regardless of role (`Admin`/`Viewer`).

## Implementation Decisions (구현 결정사항)

- **호스팅·MPA 빌드·PWA·보안 계약**:
  - Vite 멀티 엔트리 빌드로 메인 SPA와 분리된 `/guide` 전용 정적 HTML 엔트리를 생성합니다.
  - PWA 서비스 워커의 `navigateFallbackDenylist`에 `/guide` 경로를 추가하여, 설치된 PWA 환경이나 브라우저 캐시 상태에서 `/guide` 요청이 메인 SPA 폴백으로 가로채이지 않도록 보장합니다.
  - FastAPI 정적 서빙은 인증 없이 `/guide` 및 `/guide/` 요청에 해당 전용 HTML을 HTTP 200으로 직접 반환하며, `Cache-Control: no-cache`와 `X-Robots-Tag: noindex, nofollow` 응답 헤더를 부착합니다.
  - `/guide` 정적 HTML `<head>`에는 `og:title`, `og:description`, `og:image`, `twitter:card`, `meta[name="robots"][content="noindex, nofollow"]`를 정적으로 포함합니다.
  - 실제 유효한 `1200×630` PNG OG 이미지(`/og-guide.png`, 클린 라이트 톤·실명/실제 금액 배제)와 `/robots.txt`(`Disallow: /`)를 제공합니다.
- **프라이버시 원칙**:
  - 공개 `/guide` 페이지, OG 이미지, 기능 쇼케이스 스크린샷 어디에도 실제 가족 이름, 이메일, 계좌번호, 운영 DB 자산 금액을 포함하지 않고 격리된 가상 샘플(더미) 데이터만 사용합니다.
- **페이지 계층 구조 및 인터랙션** *(승인된 인터랙티브 프로토타입 기준 확정 계약)*:
  - 비주얼 톤: AssetManager 클린 라이트 톤(`#F2F4F6` 배경, `#FFFFFF` 카드, `#E5E8EB` 보더, `#191F28` 주 텍스트, `#4E5968` 보조 텍스트, `#3182F6` 블루 포인트, 라이트 모드 단일).
  - 상단 고정 네비게이션: 브랜드(`AssetManager · 공식 매뉴얼`), 섹션 바로가기(`시작하기`, `기능 사용법`, `계산 방식`, `관리자 가이드`, `FAQ`), `앱 열기`(`/`) 버튼, 모바일 가로 스크롤 서브내비게이션, 스크롤 시 노출되는 플로팅 `TOP` 버튼 및 토스트 알림 영역.
  - 히어로: 공식 매뉴얼 타이틀 및 요약, 신뢰/핵심 칩 4종(가족 전용 화이트리스트, 금액 마스킹 지원, 모바일 읽기 전용 보호, 코드 기준 수식 문서화), CTA(`AssetManager 열기`, `1분 시작하기`, `계산 방식 바로가기`), 가상 샘플 데이터 요약 카드 및 실시간 동작하는 `모자이크 OFF/ON` 마스킹 체험 토글.
  - 시작하기: 3단계 온보딩 카드(Google 로그인 → 홈 화면 추가 → 권한별 둘러보기) + `iPhone(Safari)` / `Android(Chrome)` 탭 전환 PWA 설치 안내 + 카카오톡 인앱 브라우저 탈출 주의 문구.
  - 핵심 기능 쇼케이스 6개 인터랙티브 탭(격리된 샘플 데이터 기반 실제 앱 모바일/PC 최적 화면 WebP 스크린샷 배치):
    1. `대시보드·자산` (모바일 최적 화면)
    2. `가계부·지출` (모바일/PC 최적 화면)
    3. `포트폴리오·리밸런싱·시뮬레이션` (PC 최적 화면)
    4. `시장·환율·종목 분석` (모바일/PC 최적 화면)
    5. `스냅샷·자산 기록 관리` (PC 전용 관리 화면)
    6. `AI 비서 연동 (MCP)` (OAuth 연결 안내 및 예시 질문 클립보드 복사 버튼 + 토스트 피드백)
  - **`계산 방식 & 지표 사전`** (카테고리 필터 `전체` / `변동성·리스크` / `시뮬레이션` / `동적 리밸런싱` / `수익률·벤치마크` + 실시간 키워드 검색 + 접이식 아코디언, 각 항목은 **한 줄 요약 → 코드 구현 기준 수식·파라미터 → 해석·주의점** 구조):
    - *변동성·리스크*:
      - 포트폴리오 내재 변동성: `σₚ = √(wᵀ · Σ · w)` (일별 수익률 연율화 공분산 행렬, `252`거래일 기준, 기간 옵션 `1M`/`3M`/`1Y`)
      - 평소 하루 평균 출렁임(일간 변동성): `연율화 포트폴리오 변동성(%) ÷ √252` (`예상 일간 변동 금액 = 총 평가액 × 일간 변동성%`)
      - 시장 대비 변동성 배수: `포트폴리오 연율화 변동성 ÷ S&P 500 연율화 변동성` (`< 0.85` 안정적, `0.85~1.15` 시장 유사, `> 1.15` 공격적)
      - 흔들림 기여도(위험 기여 점유율): `(wᵢ · (Σw)ᵢ ÷ σₚ) ÷ σₚ × 100(%)`
      - 액셀·완충 자산 분류: 액셀(`비현금 AND 비중 > 0 AND 자체 변동성 ≥ S&P 500 변동성`) / 완충(`현금 OR (비중 > 0 AND 자체 변동성 < S&P 500 변동성)`)
      - MDD(최대 낙폭) & 방어력: `DD(t) = ((V(t) - Peak(t)) ÷ Peak(t)) × 100(%)` (수익률 시계열 입력 시 초기 지수 `100.0` 누적 전개)
    - *시뮬레이션*:
      - 거치식·적립식 자산배분 백테스트: `^GSPC` 일봉 종가 + 현금(연이율) 기반 단일 백테스트 코어 공유, 지정 리밸런싱 주기마다 목표 비중 복원
      - 복리 시뮬레이션 기본 파라미터 추정: 과거 스냅샷 기록 기반 연평균 수익률(기하평균), 연평균 추가 납입금, 최신 스냅샷 총 자산 합계 자동 제안
    - *동적 리밸런싱*:
      - 공포 단계 및 알림 상태 머신: `^GSPC` 누적 최고가(ATH) 대비 낙폭(`mdd_pct`)과 VIX(당일 또는 직전 `N`거래일 최고 VIX) **AND 결합** 3단계(상위 `3 → 2 → 1` 우선 판정), 기본 주식 비중 상수 `BASE_STOCK_RATIO = 70.0%`, 연속 확정 일수(`consecutive_days`) 충족 시 확정, 국면 전이(`NORMAL → FEAR_WATCH → FEAR_CONFIRMED → FEAR_HOLD → RECOVERY_WATCH → RECOVERY_READY`), 알림 이벤트(`FEAR_INITIAL`, `FEAR_CONFIRMED`, `RECOVERY_TRIGGERED`)
    - *수익률·벤치마크*:
      - 기간 수익률(직전 기말 종가 기준): 조회 구간 첫 거래일 직전(`date < first_date`) 마지막 유효 종가를 기준가로 `((end_price - base_price) ÷ base_price) × 100(%)` 계산(직전 종가 부재 시 구간 첫 거래일 종가 폴백; `1W=7`, `1M=30`, `3M=90`, `6M=180`, `1Y=365`, `YTD=당해 1월 1일~기준일`)
  - **`관리자(Admin) 운영 가이드`**: 4개 접이식 체크리스트(① 월말 스냅샷 마법사 & 정합성 체크 ② 가계부 파일 업로드 & 자동 분류 규칙 ③ 키움증권 연동·시세 갱신·관심종목 ④ DB 백업·SQL 탐색기·시스템 설정).
  - **소소한 편의 기능 4종**(금액 마스킹/모자이크, 모바일 읽기 전용 보호, 역할별 권한 분리, PWA 업데이트 안내) + **FAQ 아코디언 5개 이상**(비인증 보안·검색 차단, `Viewer`/`Admin` 권한 차이, 카카오톡 인앱 브라우저 로그인 오류, 모바일 읽기 전용 이유, AI 연동 OAuth 연결 해제).
- **앱 내 진입점 계약**:
  - 비로그인: 로그인 화면 하단에 `사용법 안내`(`href="/guide"`) 링크 추가.
  - 로그인 후 데스크톱: 좌측 사이드바 하단의 `모자이크 모드` 버튼 바로 위에 `사용법 안내`(`href="/guide"`) 링크 추가(접힘/펼침 상태 모두 대응).
  - 로그인 후 모바일: 환경 설정 `앱 정보` 섹션의 `업데이트 내역` 바로 아래에 `사용법 안내`(`href="/guide"`) 링크 행 추가.
  - 모든 진입점은 `Admin`과 `Viewer` 양쪽 권한에서 동일하게 노출되며, 기존 SPA 라우트 전환이 아닌 정적 `/guide` 문서로 이동합니다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 구현 세부사항이 아니라 비인증 HTTP 응답·헤더·메타태그, 사용자 인터랙션, 실제 에셋 유효성, 프라이버시 금지어 부재, 앱 내 링크 노출 등 외부 관찰 동작을 검증합니다.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  - `Backend Public Guide Serving Seam (pytest + FastAPI TestClient)`: Catches 비인증 `/guide`·`/guide/` HTTP 200 응답, `X-Robots-Tag: noindex, nofollow` 및 `Cache-Control: no-cache` 헤더, 정적 `og:*`·`twitter:card`·`robots` 메타태그 존재, `/robots.txt`(`Disallow: /`) 응답, 유효한 `1200×630` PNG `/og-guide.png` 서빙, 기존 `/api/*`·`/mcp*`·SPA 폴백 무회귀 / Misses 외부 카카오톡·메신저 스크래퍼 캐시 TTL 및 실기기 렌더링.
  - `Frontend Guide Manual & Navigation Seam (Vitest + React Testing Library + Vite production build)`: Catches PWA `navigateFallbackDenylist`의 `/guide` 포함, 멀티 엔트리 프로덕션 빌드 산출물, 히어로 `모자이크` 토글, iOS/Android PWA 설치 탭 전환, 6개 기능 탭 전환 및 AI 질문 복사·토스트, 계산 방식 사전 카테고리 필터·키워드 검색·빈 결과·아코디언, 관리자 가이드·FAQ·`TOP` 버튼, 로그인·데스크톱 사이드바·모바일 설정 `/guide` 진입점(`Admin`/`Viewer`) / Misses 실기기 iOS Safari Standalone PWA 설치 화면 렌더링.
  - `Guide Screenshot Assets & Privacy Verification Seam (Vitest + pytest 에셋 검증 + Vite production build)`: Catches 5개 앱 화면(AI 연동 탭은 복사 카드 병행 또는 보조 캡처 포함) WebP 스크린샷 파일 존재·유효 포맷·빌드 번들 포함, `alt`·명시적 크기·지연 로딩 속성, 프라이버시 금지어(실명·실이메일 등) 0건, 기존 탭 인터랙션 무회귀 / Misses 이미지 크롭 미감 및 시각적 조화(최종 브라우저 육안 확인으로 보완).
- **참고할 기존 테스트 패턴 (Prior art)**: 기존 FastAPI 보안/인증·SPA 서빙 테스트 패턴, 프론트엔드 `pwaConfig`·`Sidebar`·`MobileSettingsPage`·`LoginPage` 테스트 패턴.

## Out of Scope (범위 제외 사항)

- 외부 도메인(GitHub Pages 등) 별도 호스팅 분리
- 다크 모드(`/guide` 및 본 앱) 테마 구현
- 실제 운영 DB 데이터나 가족 실사진 기반 스크린샷 캡처
- `/guide` 전용 백엔드 DB 테이블·API 엔드포인트 추가

## Further Notes (기타 참고사항)

- `GEMINI.md`의 TDD 절차(Red-Green-Refactor), `uv run pytest` 순차 실행 원칙, 격리된 개발 DB(`dev_assets.db`) 사용 원칙을 준수합니다.
- 모든 설명·주석·커밋 메시지는 한국어로 작성합니다.
- 승인된 프로토타입의 레이아웃·문구 톤·수식 항목을 프로덕션 `/guide` 구현의 단일 기준선으로 삼습니다.
