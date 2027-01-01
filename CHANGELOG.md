# Changelog

모든 주요 변경사항은 이 파일에 기록됩니다.
이 프로젝트는 [Semantic Versioning](https://semver.org/lang/ko/) 및 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/) 표준을 준수합니다.

---

## [2.24.0] - 2027-01-01

### Added
- **공식 사용 매뉴얼 및 계산 방식·지표 사전(`/guide`) MPA 페이지 구축** ([상세 스펙](.backlog/done/app-manual-guide-page/spec.md))
  - Vite 멀티 엔트리 분리 빌드(`dist/guide/index.html`)와 PWA `navigateFallbackDenylist`·Workbox 프리캐시 제외(`/guide`, `og-guide.png`, `guide-shots/**`), FastAPI 비인증 `/guide`·`/guide/` HTTP 200 서빙(`Cache-Control: no-cache`, `X-Robots-Tag: noindex, nofollow`), 정적 OG/Twitter 메타태그·`1200×630` PNG `/og-guide.png`·`/robots.txt`(`Disallow: /`) 기반을 구축
  - 클린 라이트 톤 반응형 공식 매뉴얼 UI(상단 고정 네비게이션·모바일 서브내비·스크롤 스파이·플로팅 `TOP` 버튼·토스트, 히어로 `모자이크 OFF/ON` 체험 토글, iOS Safari/Android Chrome PWA 설치 탭 및 카카오톡 인앱 브라우저 탈출 안내, 6개 핵심 기능 쇼케이스 탭 및 AI 비서 MCP 질문 복사, 실제 백엔드 코드 기준 수식 10종 `계산 방식 & 지표 사전` 필터·검색·아코디언, 관리자 운영 체크리스트 4종, 편의 기능 4종, FAQ 6종)을 구현
  - 격리된 가상 샘플 데이터 환경에서 캡처·최적화한 실제 앱 모바일·PC WebP 스크린샷 5종(`guide-shots/*.webp`)을 쇼케이스에 적용하고, 에셋 유효성·빌드 포함·프라이버시 자동 검증을 추가
  - 로그인 화면 하단, 데스크톱 사이드바 하단(`모자이크 모드` 위, 펼침/접힘 대응), 모바일 설정 `앱 정보`(`업데이트 내역` 아래) 3곳에 `Admin`/`Viewer` 공통 정적 `사용법 안내`(`href="/guide"`) 진입점을 추가

### Fixed
- **연초(1월 1일) 날짜 경계 및 공휴일 백엔드 테스트 보정**
  - `tests/test_dividend_service.py`, `tests/test_mcp_benchmark.py`, `tests/test_risk_volatility.py`의 고정 연도·평일 기준 시드 데이터를 연초·공휴일에도 유효한 동적 날짜·거래일(`MarketCalendar`) 기준으로 보정

---

## [2.23.0] - 2026-12-29

### Added
- **동적 리밸런싱 신호 감시, 상태 머신 및 텔레그램 자동 알림·`/signal` 명령어 추가** ([상세 스펙](.backlog/done/rebalancing-signal-alert/spec.md))
  - `settings.toml`에 `[rebalancing_alert]` 설정 섹션(알림 ON/OFF, 검사 시각, VIX 룩백·확정·쿨다운·환원 기준, 공포 1~3단계 임계값 및 목표 비중, 미설정 시 정본 기본값 폴백)과 `GET`/`PUT /api/v1/system/settings` 422 검증·TOML 주석 보존 저장/복원, `settings.toml.example` 문서화, 웹 시스템 설정 페이지 편집 UI(`RebalancingAlertSettingsSection`)를 추가
  - `^GSPC` 누적 사상 최고가(ATH) 대비 일별 MDD 및 `^VIX` 최근 N거래일 최고가를 결정적으로 계산하는 신호 평가 엔진과 사이클 상태 영속화 테이블(`rebalancing_alert_states`, Alembic 마이그레이션)·상태 머신(공포 1~3단계 최초 도달 1회·연속 3거래일 확정 1회·상위 승격 재알림·미확정 1단계 쿨다운·7:3 환원 20거래일 안착 1회 및 리셋), 조회 API(`GET /api/market/rebalancing-signal`)를 구현
  - 미국장 마감 후 화~토 설정 시각(KST, 미국 휴장일 자동 스킵)에 `^GSPC`·`^VIX` 일봉을 원자적으로 동기화해 객관적 수치 전용 알림을 발송하는 텔레그램 일일 스케줄러(발송 실패 시 최대 3회 인메모리 재시도·lifespan 환경 격리 가드 포함)와 `/signal` 수동 조회 명령어(`/help` 및 공식 명령어 목록 등록)를 추가
  - 웹 시장 분석 페이지에 현재 판정 국면, 핵심 지표(S&P 500·ATH·MDD·VIX·연속 일수·참고 주식 비중) 및 1~3단계·환원 적용 기준표를 표시하는 `RebalancingSignalCard`를 추가
- **PC 웹 클린 라이트 디자인 기반 및 전역 Toast·Confirm 피드백 시스템 구축** ([상세 스펙](.backlog/done/pc-ui-redesign/spec.md))
  - 한글 제목 `Pretendard` 폰트 스택 정상화, `tabular-nums` 고정폭 숫자 유틸리티, 공통 레이아웃 프리미티브(`PageShell`, `PageHeader`, `SubNavTabs`)를 도입
  - 앱 루트에 전역 Toast 알림(`ToastProvider`/`useToast`)과 기존 네이티브 `<dialog>` 래퍼 기반 Promise Confirm 모달(`ConfirmProvider`/`useConfirm`, 파괴적 강조 및 `Esc`/취소 안전 중단)을 구축하고, 데스크톱 리디자인 종합 Playwright E2E(`pc-ui-redesign.spec.js`)를 추가

### Changed
- **PC 웹 슬림 사이드바(A안)·상단 Sub-Nav 탭 IA 전환 및 전 페이지 클린 라이트 디자인 통일** ([상세 스펙](.backlog/done/pc-ui-redesign/spec.md))
  - 좌측 사이드바를 아코디언 없는 4개 섹션·7개 메뉴(Viewer 5개 메뉴, 일반 노트북 뷰포트 세로 스크롤 0)로 압축하고, 로고 옆 버전 배지(`/changelog`), 하단 모자이크 1클릭 토글·1줄 프로필 팝오버, `localStorage` 접힘 상태 영속화, 연관 화면 상단 `SubNavTabs`(기존 URL 1:1 유지) 및 누락 10개 포함 전체 PC 라우트 `document.title` 동기화를 적용
  - 대시보드 최상단을 흰색 4열 컴팩트 KPI 스트립으로 개편하고, 포트폴리오·시뮬레이션·시장 10개 화면 및 지출·데이터 관리·시스템·업데이트 내역 9개 화면을 `PageShell`·`PageHeader`·절제된 클린 라이트 토큰으로 통일(메뉴명·페이지 제목 `섹터·수익률 비교`·`마스터 관리` 등 일원화, 지출 원장·리스크·DB 관리·DB 탐색기 Sticky 테이블 헤더 및 `tabular-nums` 적용)
  - PC 웹 전역의 브라우저 기본 `window.alert`/`window.confirm` 호출 49건을 전역 Toast 및 공통 Confirm 모달로 전면 교체

### Fixed
- **PC 웹 대시보드·배당 분석·리스크 관리 UI 결함 수정** ([상세 스펙](.backlog/done/pc-ui-redesign/spec.md))
  - 대시보드 중복 `<h1>`을 단일 `<h1>`으로 수정하고, 계좌 펼침 시 증권사 배지가 흰 배경 위 흰 글씨로 사라지던 대비 버그(WCAG 대비비 4.5 이상 확보) 및 모자이크 모드 수익 부호 노출을 수정하며 시세 새로고침 알림을 전역 Toast로 전환
  - 배당 분석 페이지에 모자이크 모드 마스킹을 연동하고, 리스크 관리 페이지의 누락된 좌우·상단 패딩 및 최대 폭을 `PageShell`로 복구

### Removed
- **중복 대시보드 태스크 알림 배너 및 미사용 보일러플레이트 CSS 제거** ([상세 스펙](.backlog/done/pc-ui-redesign/spec.md))
  - 텔레그램 장애 알림 스케줄러와 중복되던 대시보드 `TaskAlertBanner` 컴포넌트·30초 상태 폴링·관련 테스트 및 미사용 초기 Vite 템플릿 `src/frontend/src/App.css`를 삭제

---

## [2.22.0] - 2026-12-28

### Added
- **공용 네이티브 `<dialog>` 모달 전환 및 PC 리스크 팝오버 Popover API·Anchor Positioning 도입** ([상세 스펙](.backlog/done/frontend-native-dialog-and-popover/spec.md))
  - 공용 `NativeDialog` 래퍼(`showModal()`/`close()`, `overscroll-behavior: contain`, `closedby="any"` 및 미지원 환경 `pointerdown`/`pointerup` 좌표 폴백, `closedBy="none"` 닫힘 차단 옵션, 파괴적 삭제 모달 취소 버튼 `autofocus`)를 신설해 핵심 모달 4종(과거 거래 경고·스냅샷 재계산·모바일 리스크 바텀시트·리스크 티커 추가)과 잔여 모달 9곳(지출 4종·동적 리밸런싱 프리셋 3종·관심종목 섹터·서버 재기동) 전체를 전환하고 수동 `fixed inset-0` 오버레이를 제거
  - PC 리스크 지표 설명 팝오버(`RiskMetricPopoverTrigger`)를 `useId()` 기반 `popover="auto"`·`popovertarget` 및 `@supports (position-area: block-end)` CSS Anchor Positioning(`flip-block`/`flip-inline` 플립 및 `@supports not` 중앙 폴백)으로 전환하고 전역 `document` 이벤트 리스너를 제거

### Changed
- **프론트엔드 라우트 코드 스플리팅·벤더 청킹 및 폰트·Workbox 보안·로딩 최적화** ([상세 스펙](.backlog/done/frontend-performance-bundle-and-fonts/spec.md))
  - 데스크톱·모바일·관리자 페이지 라우트를 `React.lazy`+`<Suspense>` 지연 로딩으로 전환하고, Vite `manualChunks`(React·Recharts·Framer Motion 등)로 단일 초기 번들을 분할
  - 미사용 `Material+Symbols+Outlined` 스타일시트를 제거하고 Google Fonts `preconnect`, 버전 고정 Pretendard v1.3.9 CDN SRI(`integrity`/`crossorigin`/`referrerpolicy`)·`<meta name="referrer">` 선언, Workbox 서드파티 폰트 opaque 응답(`status: 0`) `CacheFirst` 차단을 적용
- **백엔드·프론트엔드 5대 핵심 도메인 아키텍처 심화 및 단일 진입점 일원화**
  - **키움 동기화 게이트웨이 심화** ([상세 스펙](.backlog/done/kiwoom-sync-gateway-deepening/spec.md)): 당일 체결(`ka10076`)·해외 체결(`ust21510`)·종합원장 연속조회(`kt00015`)와 인증 토큰 관리를 비동기 게이트웨이 어댑터로 캡슐화하고, 해외체결 파싱과 일반·환전 4단계 적재 파이프라인을 단일 내부 흐름으로 통합하며 테스트를 가짜 게이트웨이 주입 기반 행위 검증으로 교체
  - **포트폴리오 평가(`PortfolioValuation`) 환율·일괄 시세 해석 내장** ([상세 스펙](.backlog/done/portfolio-valuation-fx-price-deepening/spec.md)): 기준일 USD/KRW 환율 폴백과 보유 종목 일괄 현재가·직전 종가 폴백을 `PortfolioValuation` 내부로 흡수해 대시보드 이중 원장 리플레이, 스냅샷→대시보드 결합, 리스크 모듈 개별 현재가 우회 조회를 제거
  - **거래·스냅샷 정산 도메인 규칙 단일화 및 타입화 예외 계층 전환** ([상세 스펙](.backlog/done/transaction-and-snapshot-settlement-unification/spec.md)): 프론트엔드 거래 행 스키마·`USD→KRW` 환전 나눗셈·`TRANSFER` 원화 고정 규칙을 단일 거래 도메인 모듈로 수렴하고 유령 유형(`DIVIDEND`/`FEE`) 잔여 참조를 제거, 백엔드 은행·증권 스냅샷 검증·기간 필터·원자적 저장 파이프라인을 단일화하고 라우터 문자열 매칭을 타입화 도메인 예외(400/404/422)로 교체
  - **백엔드 읽기·시스템 조회 도메인 모듈 추출 및 채널 일원화** ([상세 스펙](.backlog/done/asset-query-and-read-system-deepening/spec.md)): Read-Only SQL 검증·DB 스키마/로그 조회, 시장 시계열 병합·국가별 휴장일 판정, 관심종목 시세·시세 갱신 쿨다운을 백엔드 도메인 모듈로 추출하고 FastAPI 라우터·MCP 25종·텔레그램이 동일 모듈을 직접 호출하도록 통일
  - **인증·OAuth 2.1·접근 제어 모듈 심화** ([상세 스펙](.backlog/done/auth-oauth-access-control-deepening/spec.md)): 화이트리스트 제거 시 웹 세션과 OAuth 연결·토큰을 한 트랜잭션으로 연쇄 폐기하고, 정적 MCP API 키·OAuth Bearer 통합 인증, OAuth 클라이언트 수명주기 캡슐화(관리자 라우터 직접 ORM 접근 제거), 실행 환경 판별 단일화를 적용
- **OAuth 동의 화면 안내 현행화 및 E2E·ESLint 환경 보강**
  - OAuth 2.1 동의 화면의 MCP 도구 수 안내를 최신 기준(전체 25종 / viewer 21종)으로 현행화하고 회귀 테스트를 추가
  - `playwright.config.js`에 `DEV_AUTH_BYPASS` 기본값을 설정하고 `eslint.config.js`에 설정·E2E·테스트 파일용 Node 전역 설정을 보강

### Fixed
- **한국어 IME 조합 안전 가드, 접근성 랜드마크·ARIA, 동적 뷰포트 및 폼·JS 위생 개선** ([상세 스펙](.backlog/done/frontend-a11y-ime-and-forms-hygiene/spec.md))
  - 거래내역 인라인 수정·신규 행 메모 `Enter` 핸들러에 `isComposing || keyCode === 229` 가드를 적용해 한글 조합 확정 시 조기 저장·행 추가 버그를 수정하고, 배열 복사 정렬·역순 코드를 ES2023 `.toSorted()`/`.toReversed()`로 전환
  - `<html lang="ko">` 선언, 데스크톱 `<main>` 랜드마크·스킵 링크, 사이드바 `<aside>` 및 `aria-expanded`·`aria-current="page"`·`aria-pressed` 속성을 보강
  - 앱 쉘의 정적 `h-screen`을 동적 뷰포트(`h-dvh`/`min-h-dvh`)로 전환하고, 금융 숫자 입력 `inputMode`/`enterKeyHint` 및 스냅샷 위저드 진행바 `<nav><ol>`·`aria-current="step"`·단계 제목 포커스 이동을 적용

### Removed
- **프로덕션 미사용 레거시 동기 키움 클라이언트 및 `AssetQuery` 통과 계층 제거** ([키움 스펙](.backlog/done/kiwoom-sync-gateway-deepening/spec.md), [읽기 시스템 스펙](.backlog/done/asset-query-and-read-system-deepening/spec.md))
  - 호출자가 0건이던 레거시 동기 키움 클라이언트(`src/kiwoom/api.py`)와 원격 HTTP `AssetQuery` 조회 포트·정규화 통과 계층을 삭제하고 관련 테스트 및 MCP 가이드를 현행화

---

## [2.21.1] - 2026-12-28

### Fixed
- **키움 국내 매매 당일 체결(`ka10076`)·소급 원장(`kt00015`) 간 교차 중복 적재 차단** ([상세 스펙](.backlog/done/kiwoom-sync-domestic-trade-dedup/spec.md))
  - 원장 식별자(`^\d{8}_`)와 비원장 체결 식별자(주문번호·레거시 `None`)를 구분하고, `kt00015` 소급 국내 주식 매매(`BUY`/`SELL`, `KRW`) 적재 전 배치·DB `external_id` 선필터링을 수행한 뒤 `(account_id, asset_id, transaction_date, type)` 단위 그룹 합계·1:1 소비 혼합 매칭 가드(`_find_cross_source_duplicate_indices`)를 적용
  - 동일 그룹의 기존 `AUTO_KIWOOM` 비원장 체결 수량이 미매칭 소급 수량 이상이면 단일 주문·복수 주문·호가별 분할 체결(평균단가 반올림 오차 포함)을 일괄 스킵하고 기존 체결 행의 `external_id`·`memo`를 보존하며, 부분 반영 시에는 `(quantity, total_amount)` 1:1 소비 매칭으로 미반영분만 신규 적재해 재동기화 멱등성을 보장
- **키움 소급 국내 주식 매매 `traded_at` 정산 배치 시각(`proc_tm`) 오표시 제거** ([상세 스펙](.backlog/done/kiwoom-sync-domestic-trade-dedup/spec.md))
  - `_select_ledger_time`에 `include_proc_tm` 옵션을 추가해 `kt00015` 소급 국내 주식 매매(`장내매수`/`장내매도`) 파싱에서는 T+2 야간 정산 배치 시각(`proc_tm`) 폴백을 제외하고 `trde_tm`·`cntr_tm`만 참조하도록 수정(유효 시각 부재 시 `"YYYY-MM-DD"` 포맷)
  - 배당·분배금(`INTEREST`), 배당세(`TAX`), 환전(`EXCHANGE`) 항목의 `proc_tm` 처리시각 반영은 기존대로 유지

---

## [2.21.0] - 2026-12-28

### Added
- **증권계좌 스냅샷 4단계 전 거래 유형 입력 및 백엔드 정산·저장 지원** ([상세 스펙](.backlog/done/brokerage-snapshot-full-transactions/spec.md))
  - 스냅샷 위저드 초기화 시 자산 마스터를 병렬 로드하고, 4단계(증권계좌 상세) 컨테이너 폭 확장(`max-w-6xl`)과 유형별 조건부 인라인 테이블(`BrokerageTransactionTable`)을 도입해 `BUY`·`SELL`·`INTEREST`·`TAX`·`DEPOSIT`·`WITHDRAW`·`TRANSFER`·`EXCHANGE` 8종 전체 거래 입력 및 환전 보조 줄·실시간 원화/달러 예상 예수금 대조를 지원
  - 백엔드 증권 정산(`SnapshotEngine.calculate_brokerage`) 및 저장(`_process_brokerage_accounts`) 로직이 신규 거래의 `asset_id`·`target_asset_id`·`quantity`·`price`·`exchange_rate`를 보존하고, 신규 매수·매도 수량 변동을 비현금 평가액과 기간수익에 반영하며, 비현금 `INTEREST`/`TAX`의 `quantity=0` 보존 및 정산 단계 `TRANSFER`·기간 필터·음수 자산 ID 검증을 보강
  - 거래내역 배당 단독 입력 및 증권 스냅샷 4단계 전 거래 흐름에 대한 Playwright E2E 테스트를 추가
- **키움 자동동기화 연속조회 페이지네이션, 국내 상장 ETF 분배금 파싱 및 국내 원천징수세 분리 기록 추가** ([상세 스펙](.backlog/done/kiwoom-sync-distribution-tax-pagination/spec.md))
  - `AsyncKiwoomClient.post_with_headers`를 추가하고 `kt00015` 종합거래내역 조회에 `cont-yn`/`next-key` 기반 연속조회 루프(스로틀링 및 최대 20페이지 상한)를 구현해 다일 소급 동기화 시 20건 초과 거래 누락을 방지
  - 종합거래내역 적요 파서에 `"분배금"`(환전·정산 제외)을 추가해 국내 상장 ETF 분배금을 `INTEREST`로 자동 동기화하고, 메모(`분배금`/`소급 분배금`) 구분 및 `proc_tm` 처리시각(`traded_at`)을 반영
  - 국내 원화 배당·분배금의 원천징수세(`incm_resi_tax > 0`)를 세전 `INTEREST`와 파생 `TAX`(`_TAX` 접미사 `external_id`) 2건으로 분리 기록하되, 기존 DB에 동일 부모 `INTEREST`가 이미 존재하는 과거 건은 파생 `TAX` 생성을 건너뛰는 소급 보호 가드를 적용

### Changed
- **배당/이자(`INTEREST`) 공용 계약 복원 및 금액 전용 거래 입력 UX 통일** ([상세 스펙](.backlog/done/brokerage-snapshot-full-transactions/spec.md))
  - `INTEREST`를 현금(이자)과 비현금(주식·채권 배당/분배금) 모두 허용하는 공용 거래 유형으로 복원하고, 백엔드 미지원 `DIVIDEND`·`FEE` 옵션을 프론트엔드 거래내역·스냅샷 위저드·모바일 목록에서 제거
  - 금액 전용 6종(`INTEREST`, `TAX`, `DEPOSIT`, `WITHDRAW`, `TRANSFER`, `CASH_ADJUSTMENT`) 입력 시 수량·단가를 비활성화(`-`)하고 총액 1칸만 입력하도록 통일하며, USD 매매 계산 소수점 2자리 반올림 및 USD→KRW 환전 나눗셈·`TRANSFER` KRW 고정 규칙을 정합화

### Fixed
- **프로덕션 배포 워크플로우 경로 수정**
  - `.github/workflows/deploy.yml`의 로컬 배포 디렉토리 경로를 `/Users/jun/Desktop/localrepo/AssetManager`로 수정

---

## [2.20.0] - 2026-12-23

### Added
- **원격 MCP 뉴스 검색 및 종목 실적·재무 조회 읽기 전용 도구 3종 추가** ([상세 스펙](.backlog/done/migrate-report-skills-and-news-mcp/spec.md))
  - 공용 기사 원문 추출 서비스(`src/backend/services/article_extractor_service.py`) 및 국내·미국 뉴스 검색 서비스(`src/backend/services/news_service.py`)를 구축하고, 네이버 API 429 백오프·날짜 필터와 `yfinance` 워커 스레드(`asyncio.to_thread`) 격리를 지원하는 읽기 전용 MCP 도구 `search_kr_news`, `search_us_news`를 등록
  - 한·미 개별 주식의 차기 실적발표 예정일·최근 분기 4대 핵심 재무 지표(매출·영업이익·순이익·FCF)·YoY/QoQ 증감률 및 ETF 메타 정보를 조회하는 서비스(`src/backend/services/fundamentals_service.py`)와 읽기 전용 MCP 도구 `get_stock_fundamentals`를 등록 (국내 6자리 코드 `.KS`→`.KQ` 자동 폴백 지원)
  - Streamable HTTP `/mcp` 서버에 `MCP_SERVER_INSTRUCTIONS` 안내 지침과 전체 25개 도구 `readOnlyHint` 어노테이션을 추가하고, 신규 3종을 포함한 25개 전체 도구 인프로세스 통합 테스트를 완성

### Changed
- **자산 상담·감사 및 정기 리포트 AI 스킬 8종 글로벌 플러그인(`jun-agy-plugins`) 이관 완료** ([ADR-0004](docs/adr/0004-migrate-interactive-skills-to-jun-agy-plugins.md), [ADR-0005](docs/adr/0005-migrate-report-skills-and-news-mcp.md))
  - `asset-advisor`·`asset-auditor` 및 정기 리포트 스킬 6종을 글로벌 `asset-manager` 플러그인 단일 SSOT로 이관하고, `AssetManager` 로컬 `.agents/skills/`에는 릴리즈 전용 `release-assetmanager`만 유지하도록 정리
  - `docs/reports/README.md`, `ADR-0001`·`ADR-0004` 상태 및 레포·스킬 계약 테스트를 최신 아키텍처에 맞게 갱신

### Removed
- **레거시 뉴스·펀더멘털·원문 추출 로컬 CLI 스크립트 4종 제거** ([상세 스펙](.backlog/done/migrate-report-skills-and-news-mcp/spec.md))
  - 원격 MCP 도구 3종으로 대체된 `scripts/article_extractor.py`, `scripts/query_news.py`, `scripts/query_us_news.py`, `scripts/query_stock_fundamentals.py` 및 구 CLI 전용 테스트를 삭제

---

## [2.19.2] - 2026-12-22

### Fixed
- **원격 Streamable HTTP `/mcp` 인프로세스 어댑터 계약 불일치 및 연쇄 지표 누락 수정** ([상세 스펙](.backlog/done/fix-inprocess-mcp-adapter/spec.md))
  - `InProcessAssetQueryAdapter`의 `check_market_holiday`·`get_market_history`·`get_stock_prices`(`get_stock_history`)·`get_portfolio_volatility`·`get_benchmark_attribution` 호출을 실제 백엔드 서비스·캘린더·프로바이더 계약과 일치시켜 5건의 `AttributeError`를 해소하고, 종목 과거 시세 조회 공통 로직(`src/backend/services/stock_price_service.py`)을 라우터와 공유하도록 정리
  - `get_asset_ratios`·`get_portfolio_status`에서 변동성 요약 지표(`portfolio_volatility`, `daily_volatility_pct`, `sp500_volatility_ratio`)가 조용히 누락되던 연쇄 오류를 수정하고, `RatioService`에 세션 스코프 `provider`를 명시적으로 전달하도록 보완
  - `refresh_market_prices`가 시장 지수·보유 자산·관심 종목 전체를 갱신(`refresh_all_market_prices(is_manual=True)`)하도록 일치시키고, `get_expenses` 응답을 `model_dump(mode="json")`으로 직렬화해 HTTP 경로와 ISO 문자열 타입 계약을 통일
  - Streamable HTTP `/mcp` 등록 22개 전체 도구 회귀 테스트 및 `InProcessAssetQueryAdapter`·`HttpAssetQueryAdapter` 양대 어댑터 계약 대조 테스트 스위트를 구축

### Changed
- **투자 지식 문서 및 리포트 산출물 Google Drive/Docs 이관 및 AI 스킬 8종 워크플로우 정리** ([ADR-0003](docs/adr/0003-migrate-investment-docs-and-skills-to-google-drive-docs.md))
  - 투자 원칙(`docs/references/`), 종목 가설(`docs/theses/`), 감사 저널·리포트(`docs/audits/`), 월간 리포트(`docs/reports/monthly/`)를 Google Drive(`AssetManager_storage/`) Google Docs로 이관하고 레포 내 중복 문서를 제거, `docs/reports/README.md`를 마스터 인덱스 안내서로 갱신
  - 8종 AI 스킬 지침(`.agents/skills/*/SKILL.md`)은 에이전트 툴 호출 안정성을 위해 출력 템플릿과 함께 레포 마크다운 본문에 직접 유지하되, 리포트 생성 경로를 `gdocs mutate import-md` 기반 Google Docs 직접 생성으로 전환하고 로컬 스토리지 쓰기·텔레그램 발송·월간 리포트 Git 자동 커밋 단계를 제거
  - 스킬 계약 테스트(`tests/test_monthly_auditor_advisor_integration.py`, `tests/test_stock_weekly_report_skill.py`)를 Google Drive/Docs 참조 및 ADR-0003 기준으로 갱신

---

## [2.19.1] - 2026-12-22

### Fixed
- **PWA 업데이트 완료 후 팝업 잔류 버그 수정 및 리로드 가드 차단 배너 UX 보강**
  - 시작 시 `sessionStorage` 리로드 가드와 `version.json` 비교를 정합화하고 TTL(`DEFAULT_RELOAD_GUARD_TTL_MS`)을 도입해 이미 최신 버전으로 갱신된 상태에서 업데이트 배너가 남는 현상을 해소
  - 대기 중인 Service Worker 활성화(`SKIP_WAITING` + `controllerchange` 대기 타임아웃) 및 무음 동기화 흐름을 보강해 구버전 SW 이벤트에 의한 오탐 알림을 방지
  - 리로드 가드 차단 상태(`reloadBlocked`)일 때 `PwaUpdateBanner`에 지연 안내 문구와 캐시 강제 정리(`forceClearCaches: true`) 기반 `다시 시도` 액션을 제공
- **서비스 워커 SPA 폴백 제외 경로에 OAuth·MCP·`.well-known` 추가**
  - Workbox `navigateFallbackDenylist`를 `/^\/(?:api|oauth|mcp|\.well-known)(?:\/|\?|$)/`로 확장해 백엔드 전용 경로가 PWA `index.html`로 가로채이지 않도록 수정

---

## [2.19.0] - 2026-12-21

### Added
- **원격 Streamable HTTP `/mcp` 엔드포인트 내장 및 인프로세스 22개 도구 연결** ([상세 스펙](.backlog/done/mcp-remote-oauth-2-1/spec.md))
  - 단일 포트 FastAPI 백엔드에 Streamable HTTP `/mcp` 엔드포인트를 내장하고 lifespan 세션 매니저와 연동, SPA fallback에서 `/mcp`·`/oauth`·`/.well-known` 경로 제외 및 IP 기반 rate-limit 적용
  - `InProcessAssetQueryAdapter` 및 `ContextVar` 주입을 통해 루프백 HTTP 없이 기존 22개 MCP 도구(자산·통계·시장·지출·성과·리스크 18종 + 시스템 DB·로그 4종)를 직접 호출하도록 연결
- **MCP 표준 OAuth 2.1 인증 서버 및 병행 인증·역할 상속 구현** ([상세 스펙](.backlog/done/mcp-remote-oauth-2-1/spec.md))
  - OAuth 클라이언트·인가 코드·연결·토큰 DB 모델 및 Alembic 마이그레이션 추가 (모든 시크릿/토큰은 SHA-256 해시로만 저장)
  - `PUBLIC_BASE_URL` 설정(미설정 시 `google_redirect_uri` origin 또는 프록시 헤더 fallback) 기반 `GET /.well-known/oauth-protected-resource` (RFC 9728) 및 `GET /.well-known/oauth-authorization-server` (RFC 8414) Discovery 제공
  - 동적 클라이언트 등록(`POST /oauth/register`, RFC 7591, 24시간 미사용 정리·rate-limit) 및 Admin 전용 사전 등록 클라이언트 관리 API(`/api/admin/oauth-clients`, 1회성 `client_secret` 발급) 구현
  - `GET/POST /oauth/authorize` PKCE(`S256`)·`redirect_uri`·`resource` 검증, Google OAuth 안전한 `next` 복귀(`DEV_AUTH_BYPASS` 호환), CSRF 검증 HTML 권한 동의 화면 및 5분 만료 1회용 코드 발급 구현
  - `POST /oauth/token`(1시간 Access Token, 180일 슬라이딩 Refresh Token Rotation 및 재사용 탐지 시 연결 전체 즉시 폐기) 및 `POST /oauth/revoke` (RFC 7009) 구현
  - `/mcp`에서 `auth.mcp_api_key`와 OAuth Access Token 병행 인증, 미인증·만료 시 `WWW-Authenticate: Bearer resource_metadata="..."` 401 챌린지, 매 요청 실시간 화이트리스트 역할 상속(`viewer`는 시스템 DB·로그 4종만 차단, `refresh_market_prices` 포함 나머지 18종 허용) 적용
- **OAuth 연결 관리 API, 화이트리스트 연쇄 폐기 및 데스크탑·모바일 설정 UI 추가** ([상세 스펙](.backlog/done/mcp-remote-oauth-2-1/spec.md))
  - 로그인 사용자 본인 연결 조회·해제 API(`/api/oauth/connections`) 및 Admin 전용 전체 사용자 연결 조회·강제 해제 API(`/api/admin/oauth-connections`) 구현
  - 화이트리스트(`admin_emails` / `viewer_emails`)에서 이메일 제거 시 웹 세션과 함께 활성 OAuth 연결도 연쇄 폐기하도록 연동
  - 데스크탑 시스템 설정(Admin 전용)에 사전 등록 OAuth 클라이언트 발급(1회성 시크릿 복사)·목록·삭제 및 전체 사용자 연결 관리 UI 추가, 모바일 설정(`/m/settings`)에 본인 OAuth 연결 목록(`last_used_at` 표시)·해제 UI 추가

### Changed
- **MCP 연동 및 운영 가이드 원격 `/mcp`·OAuth 2.1 기준 갱신**
  - `mcp_config_guide.md` 및 `docs/guides/tailscale-funnel-cutover-guide.md`를 원격 `/mcp` URL·OAuth 2.1·`Authorization: Bearer <mcp_api_key>` 방식으로 갱신

### Removed
- **레거시 로컬 stdio MCP 실행 경로 및 REST `/api/*` `X-API-Key` 인증 제거** ([상세 스펙](.backlog/done/mcp-remote-oauth-2-1/spec.md))
  - `src/mcp/main.py`의 로컬 stdio 진입점(`mcp.run()`) 및 `HttpAssetQueryAdapter`의 `X-API-Key` 헤더 전송 로직 제거
  - REST `/api/*`에서 OAuth Bearer 토큰 및 `X-API-Key` 인증 경로를 제거해 세션 쿠키 전용으로 격리

---

## [2.18.0] - 2026-12-19

### Added
- **웹앱 및 모바일 PWA 하이브리드 자동 업데이트·수동 확인 기능 추가** ([상세 스펙](.backlog/done/pwa-auto-update/spec.md))
  - 프로덕션 빌드 시 고유 `buildId`가 포함된 정적 메타데이터(`version.json`)를 생성해 번들에 주입하고, 단일 포트 서버가 진입점·PWA 제어 파일(`index.html`, `sw.js`, `registerSW.js`, `manifest.webmanifest`, `version.json`, SPA fallback)에는 `no-cache, no-store, must-revalidate` 헤더를, 해시된 `/assets/*` 번들에는 `immutable` 장기 캐시 헤더를 적용
  - `visibilitychange`, `window.focus`, `online`, 라우트 이동 이벤트 시 쓰로틀을 거쳐 Service Worker 갱신과 `version.json` 비교를 병행하는 업데이트 컨트롤러(`pwaUpdateController`) 및 `sessionStorage` 기반 무한 리로드 방지 가드 구현
  - 입력 포커스·모달 열림·핵심 편집 경로 체류 등 작업 중에는 자동 리로드를 보류하고 비침해 알림 배너(`PwaUpdateBanner`)를 노출하며, 모바일 설정 > 앱 정보 영역에 수동 `업데이트 확인` 및 강제 갱신 UI 추가
- **모바일·PC 액셀·완충 자산 공통 정렬 토글 추가** ([상세 스펙](.backlog/done/mobile-menu-and-risk-chart-labels/spec.md))
  - 모바일(`MobileRiskSection`)과 PC(`PerformanceAnalysisPage`)의 액셀·완충 자산 상단에 공통 정렬 토글(`기여도순` 기본 | `비중순`)을 추가하고, 선택 기준에 맞춰 칩 라벨 우선 순위를 전환

### Changed
- **모바일 5번째 탭 및 상단 헤더 명칭 개편** ([상세 스펙](.backlog/done/mobile-menu-and-risk-chart-labels/spec.md))
  - 모바일 하단 5번째 탭(`비중`)을 `관리`로, 해당 경로(`/m/ratios`) 상단 헤더 타이틀(`비중 점검`)을 `포트폴리오 관리`로 변경
- **모바일·PC 리스크 변동성 위치 스펙트럼 시각화 및 정렬 일관성 개선** ([상세 스펙](.backlog/done/mobile-menu-and-risk-chart-labels/spec.md))
  - 3대 시장 지수(`S&P 500`, `NASDAQ`, `KOSPI`) 점과 하단 3열 지수 카드의 색상을 1:1 매칭하고, 내 포트폴리오 핀(PC 시뮬레이션 `조정 후` 마커 포함)과 지수 카드에 연율화 변동성(`%`) 및 S&P 500 기준 변동성 배수(`X.XX배`)를 병기
  - 우측 상단 `0% ~ N%` 텍스트를 제거하고 스펙트럼 막대 양끝 하단 눈금(`0%` / `N%`)으로 이동했으며, `완충 자산` 분류(`classifyBufferAssets`)의 현금 최상단 고정 규칙을 제거해 순수 선택 기준 내림차순으로 통일

---

## [2.17.0] - 2026-12-19

### Added
- **PC·모바일 업데이트 내역(Changelog) 메뉴 및 조회 API 추가** ([상세 스펙](.backlog/done/add-changelog-menu/spec.md))
  - 루트 `CHANGELOG.md`를 Keep a Changelog 구조로 파싱해 제공하는 `GET /api/changelog` 엔드포인트 구현 (`admin`·`viewer` 인증 허용, `mtime` 기반 인메모리 캐싱, 내부 `.backlog/...` 상대 링크 정제 및 파일 누락 안전 폴백)
  - PC 좌측 사이드바 독립 메뉴(`/changelog`) 및 모바일 환경 설정 > 앱 정보 진입점(`/m/changelog`)과 공통 버전 카드 리스트 UI(`최신` 배지, 상위 3개 기본 펼침/토글, XSS 방지 인라인 서식 렌더링, 재시도 상태 처리) 구현
- **PC·모바일 리스크 지표 설명 UI 및 클립보드 복사 기능 추가** ([상세 스펙](.backlog/done/risk-menu-ui-improvements/spec.md))
  - 8개 리스크 지표 메타데이터(`title`, `concept`, `formula`) 단일 원천을 구축하고, PC `ⓘ` 호버/클릭 팝오버 및 모바일 하단 바텀시트 안내 UI 구현
  - 개인 자산 수치를 제외하고 개념과 계산 방법만 클립보드에 복사하는 `설명 복사` 버튼(폴백 복사 및 완료 피드백 포함) 추가

### Changed
- **액셀·완충 자산 카드 전체 표시 및 대칭 지표 통일** ([상세 스펙](.backlog/done/risk-menu-ui-improvements/spec.md))
  - 기존 `액셀 Top 3` 제한을 제거하고 S&P 500 변동성 기준으로 `액셀 자산`과 `완충 자산`을 상호 배타적으로 전체 표시하도록 개편(PC 매매 시뮬레이터 실시간 재분류 연동)
  - 두 카드 모두 헤더(`N개`, `총 비중 · 기여도`)와 종목 칩(`비중 · 기여도`) 라벨을 대칭 통일
- **모바일 리스크 차트 터치·가독성 UX 개선** ([상세 스펙](.backlog/done/risk-menu-ui-improvements/spec.md))
  - 모바일 `변동성 vs 기여도` 차트의 플로팅 툴팁을 제거하고 수평 막대 끝에 자체 변동성·기여도 수치를 직접 표기
  - 모바일 `MDD 방어력` 차트의 플로팅 툴팁을 제거하고 차트 상단 고정 요약 바에 선택 시점(기본 최신 일자)의 포트폴리오 및 3대 지수 낙폭을 표시하도록 개선
- **투자 원칙 문서 및 릴리즈 워크플로우 정비**
  - 국면별 1Y 목표 변동성 배수 밴드 및 스킬 정합성 반영, 릴리즈 스킬(`release-assetmanager`) 워크플로우 통합

---

## [2.16.0] - 2026-12-19

### Added
- **클라이언트(PC·모바일 PWA) 프론트엔드 로그 수집 및 시스템 로그 뷰어 통합** ([상세 스펙](.backlog/done/collect-client-pwa-logs/spec.md))
  - `POST /api/client-logs` 수집 API(`admin`·`viewer` 인증 허용, 배치·필드 길이 검증, 개행/제어문자 정규화, Rate Limiting)와 `backups/logs/client-pwa.log` 크기 기반 로테이션 저장 및 시스템 로그 뷰어(`log_type=client`) 통합 구현
  - 프론트엔드 경량 클라이언트 로거 전송 엔진(메모리 우선 배치 버퍼, 동일 에러 10초 중복 억제, `localStorage` 오프라인 큐 및 `pagehide`·`visibilitychange` 플러시) 구현
  - 전역 JavaScript 예외(`window.onerror`, `unhandledrejection`), React `ErrorBoundary`, API 요청 실패(5xx·네트워크·타임아웃·예외 4xx), PWA 실행 모드·Service Worker·네트워크(`online`/`offline`) 진단 훅 연결

### Changed
- **릴리즈 스킬(`release-assetmanager`) 워크플로우 개선**
  - 릴리즈 시작 시 로컬 브랜치 일괄 병합 및 머지 완료된 워크트리·브랜치 안전 정리(1단계) 절차를 추가

---

## [2.15.0] - 2026-12-18

### Added
- **개인정보처리방침 및 서비스 약관 공개 페이지·링크 추가**
  - 로그인 없이 접근 가능한 `/privacy`(`PrivacyPolicyPage`)·`/terms`(`TermsOfServicePage`) 공개 라우트, 공통 레이아웃(`LegalPageLayout`), 페이지 타이틀 매핑(`TitleManager`) 추가
  - 로그인 화면(`LoginPage`), 데스크탑 사이드바(`Sidebar`), 모바일 설정 화면(`MobileSettingsPage`)에 공통 법적 문서 링크 컴포넌트(`LegalLinks`) 및 단위 테스트 추가

### Fixed
- **PWA 서비스 워커의 `/api/` 내비게이션 요청 fallback 가로채기 수정**
  - `src/frontend/vite.config.js`의 Workbox 설정에 `navigateFallbackDenylist: [/^\/api\//]`를 추가하여 OAuth 로그인 등 `/api/` 내비게이션 요청이 SPA fallback(`index.html`)으로 가로채이지 않도록 수정하고 관련 단위 테스트(`pwaConfig.test.js`) 추가

---

## [2.14.0] - 2026-12-18

### Added
- **Google OAuth 2.0 PKCE 로그인 및 Fail-Closed DB 세션 인증 추가** ([상세 스펙](.backlog/done/google-oauth-and-tailscale-public/spec.md))
  - `settings.toml`의 `[auth]` 섹션 로더(환경변수 오버라이드 및 이메일 정규화), `auth_sessions` Alembic 마이그레이션, SHA-256 해시 세션 검증 및 운영(`APP_ENV=production`) Fail-Closed 글로벌 인증 가드 구현
  - `GET /api/auth/google/login`·`/callback`(S256 PKCE, 서명된 `state`, IP 기반 슬라이딩 윈도우 Rate Limiting)과 `GET /api/auth/me`·`POST /api/auth/logout` 엔드포인트 추가
  - 프론트엔드 전역 `AuthProvider`, 데스크탑·모바일 공통 로그인 게이트(`LoginPage`), `401` 세션 만료 자동 복구 및 로그아웃 버튼 연동
- **Admin/Viewer RBAC 권한 제어 및 개발용 역할 전환기 추가** ([상세 스펙](.backlog/done/google-oauth-and-tailscale-public/spec.md))
  - Viewer 역할은 일반 조회 `GET` 및 비파괴 시뮬레이션 계산(`POST /api/simulation/run*`)만 허용하고 `/api/system/*` 및 모든 쓰기 요청은 `403`으로 차단
  - 데스크탑·모바일 UI에서 Viewer용 관리·편집 메뉴/버튼 숨김 및 비허용 경로 리다이렉트 적용, 개발/E2E 전용 원클릭 Admin/Viewer 역할 전환기(`POST /api/auth/dev/role`) 제공
- **MCP API Key 최소 권한 인증 및 원격 HTTP 어댑터 연동 추가** ([상세 스펙](.backlog/done/google-oauth-and-tailscale-public/spec.md))
  - `X-API-Key` 상수 시간(`hmac.compare_digest`) 검증 및 MCP 최소 권한 스코프(조회 `GET`, `/api/dashboard/refresh`, `/api/system/db/*`, `/api/system/logs` 허용, `/api/system/settings*`·재시작·쓰기 차단) 구현
  - `HttpAssetQueryAdapter`에 `ASSET_MANAGER_API_KEY` 환경변수 헤더 자동 주입 연동 및 `mcp_config_guide.md` 퍼블릭 Tailscale URL 연동 가이드 갱신
- **데스크탑 인증·권한 설정 및 MCP API Key 관리 UI 추가** ([상세 스펙](.backlog/done/google-oauth-and-tailscale-public/spec.md))
  - 시스템 설정 화면에 `[auth]` 상태 확인(비밀키 마스킹), `admin_emails`/`viewer_emails` 편집(본인 Admin 자가 잠금 방지 및 제거된 이메일 활성 세션 즉시 폐기, `tomlkit` 주석·섹션 보존), MCP API Key 원클릭 발급·재발급(1회 원문 표시·복사) UI 추가
- **Tailscale Funnel 전환 운영 가이드 및 설정 템플릿 추가** ([상세 스펙](.backlog/done/google-oauth-and-tailscale-public/spec.md))
  - `settings.toml.example`에 `[auth]` 템플릿 및 `family-time`(:8443) 공존 안내 추가, `docs/guides/tailscale-funnel-cutover-guide.md` 전환·검증·롤백 절차 작성

### Changed
- **운영 환경 단일 포트(`8000`) 서빙 전환 및 웹/PWA 보안 강화** ([상세 스펙](.backlog/done/google-oauth-and-tailscale-public/spec.md))
  - FastAPI(`8000`)가 빌드된 프론트엔드 정적 자산과 SPA fallback을 직접 서빙하도록 전환하고 미존재 `/api/*` 경로는 `404` JSON을 반환하도록 구성, `scripts/run_prod.py`에서 `vite preview` 기동 제거
  - 모든 HTTP 응답에 보안 헤더(`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`) 추가 및 PWA Workbox의 `/api/` 런타임 캐시 제거
- **릴리즈 스크립트 커밋 대상 개선**
  - `release-assetmanager` 스킬의 릴리즈 커밋 대상에 `uv.lock`을 포함하고 `uv.lock` 프로젝트 버전을 동기화

---

## [2.13.0] - 2026-12-10

### Added
- **모바일 시장 지수 차트 상시 요약 바(현재 DD · 현재 VIX) 추가**
  - `/m/market` 시장 지수 차트 카드 상단에 홈 화면 자산추이 차트와 동일한 패턴의 2행 상시 요약 바(`MobileMarketChartSummaryBar`)를 추가해 차트 터치 없이도 현재 지수(종가·전일대비 등락률 배지), 선택 기간 고점 대비 현재 DD, 현재 VIX(리스크 상태 배지 포함)를 상시 표시
  - `src/frontend/src/utils/marketDomain.js`에 시계열 최신 유효 숫자 추출(`extractLatestNumeric`, `extractLatestDrawdown`) 및 시세 맵 우선/시계열 폴백 조회(`resolveIndexPriceInfo`) 도메인 헬퍼와 단위 테스트 추가

### Changed
- **모바일 시장 지수 차트 터치 상세 바 하단 배치 통일**
  - 기존 상단 `VIX 공포지수` 요약 카드는 유지하면서 `MobileSlimInspectorBar`를 차트 영역 아래로 이동하고 고정 높이(`min-h-[56px]`) 및 호버 강조 스타일을 적용해 홈 화면 자산추이 차트와 모바일 차트 UX를 통일

---

## [2.12.2] - 2026-12-09

### Changed
- **주간 종목 보고서 폴더 명명 규칙을 `{TICKER}_{종목명}` 형식으로 개선**
  - `stock-weekly-report` 스킬의 리포트 저장 경로를 `reports/stocks/{TICKER}_{종목명}/`으로 변경하고, 기존 `{TICKER}_*` 폴더 우선 재사용 및 파일시스템 금지 문자·끝 마침표 제거/공백 `_` 치환 규칙 명시
  - 단일 리포트 인덱스(`docs/reports/README.md`) 및 연관 스킬(`asset-advisor`, `asset-auditor`), 계약 테스트(`tests/test_stock_weekly_report_skill.py`, `tests/test_monthly_auditor_advisor_integration.py`)의 경로 표기를 일괄 정합화

### Added
- **2026년 11월 자산 월간 종합 보고서 추가**
  - `docs/reports/monthly/Asset_monthly_report_202611.md` 등록 및 `docs/reports/README.md` 월간 리포트 목록 갱신

---

## [2.12.1] - 2026-12-07

### Fixed
- **키움증권 다일 거래내역 동기화 Rate Limit(`HTTP 429`) 오류 수정**
  - `KiwoomTransactionService`의 계좌 전환 및 일자별 해외체결(`ust21510`) 등 연속 REST API 호출 사이에 기본 `0.25`초 스로틀링(`_throttle`)을 적용해 초당 호출 제한 초과를 방지
  - `AsyncKiwoomClient._is_transient_http_error`의 일시적 재시도 대상에 `HTTP 429 Too Many Requests`를 추가하고, 거래내역 동기화 API(`_post_api`)의 지수 백오프 재시도(`max_attempts=3`)를 활성화

---

## [2.12.0] - 2026-12-06

### Added
- **보유 알파 종목 주간 모니터링 스킬 및 종목별 뉴스·펀더멘털 배치 CLI 구축** ([상세 스펙](.backlog/done/alpha-holdings-weekly-monitor/spec.md))
  - 보유 중인 `'주식 > 알파(성장)'` 종목을 주 1회(직전 7일 범위) 점검해 개별 주간 리포트(`reports/stocks/{TICKER}/`)를 생성·텔레그램 발송하는 `stock-weekly-report` 스킬 및 출력 템플릿 신설
  - 한·미 종목의 차기 실적발표 예정일과 최근 분기 핵심 재무(매출·영업이익·순이익·FCF)를 출력하는 `scripts/query_stock_fundamentals.py` 배치 CLI 추가 (국내 `.KS`/`.KQ` 자동 해석 및 ETF·결측 안전 처리 포함)
  - 국내 뉴스 조회(`scripts/query_news.py`)에 `--days` 최근 N일 기간 필터·조기 종료를, 미국 뉴스 조회(`scripts/query_us_news.py`)에 `--ticker` 개별 종목 조회 및 검색 폴백을 확장
- **텔레그램 4,096자 초과 장문 메시지 자동 분할 전송(Chunking) 구현** ([상세 스펙](.backlog/done/alpha-holdings-weekly-monitor/spec.md))
  - `TelegramClient.send_message`가 HTML 변환 기준 4,096자 초과 시 문단(`\n\n`) → 줄바꿈(`\n`) → 안전 길이 순으로 자동 분할하여 순차 전송하고, 청크별 평문 폴백(4,096자 상한 가드 포함)을 지원하도록 확장

### Changed
- **리포트 인덱스 확장 및 월간·감사·자문 에이전트 스킬 연동** ([상세 스펙](.backlog/done/alpha-holdings-weekly-monitor/spec.md))
  - 단일 리포트 인덱스(`docs/reports/README.md`)에 `reports/stocks/{TICKER}/` 저장 계층 및 로컬 우선 조회 + `gdrive readonly` 폴백 절차 등록
  - `asset-monthly-report`에 당월(월중 청산 종목 포함) 종목별 주간 리포트 수집 절차와 `보유 알파 종목 월간 동향 & 가설 요약` 독립 섹션 신설
  - `asset-auditor` 및 `asset-advisor` 스킬이 종목별 주간 리포트를 로컬 우선 + `gdrive readonly` 폴백으로 함께 참조하도록 통합

---

## [2.11.0] - 2026-12-06

### Added
- **리포트 계층 분리(월간 레포 통합) 및 Google Drive 읽기 전용 폴백 체계 구축** ([상세 스펙](.backlog/done/tiered-report-storage-and-gdrive-link/spec.md))
  - 기존 월간 자산 리포트 3건(`202608`, `202609`, `202610`)을 레포지토리 내부(`docs/reports/monthly/`)로 이관하고, 월간 리포트 및 Google Drive 시황 리포트 폴더 ID·링크를 단일 관리하는 인덱스 문서(`docs/reports/README.md`) 신설
  - 리포트 계층 분리 및 Google Drive 읽기 전용 폴백 아키텍처 결정을 `ADR-0002`(`docs/adr/0002-tiered-report-storage-and-gdrive-readonly-fallback.md`)로 기록
- **국내·미국 일간 리포트 뉴스 기사 원문 수집 기능 보강**
  - 기사 본문 추출 공용 모듈(`scripts/article_extractor.py`) 및 단위 테스트(`tests/test_article_extractor.py`, `tests/test_query_news.py`, `tests/test_query_us_news.py`) 신설
  - `scripts/query_news.py` 및 `scripts/query_us_news.py`에서 주요 뉴스 기사의 원문 요약·본문을 함께 수집하도록 확장하고 국내·미국 일간 리포트 스킬에 연동

### Changed
- **자산 리포트·감사·자문 에이전트 스킬 정합화 및 템플릿 분리** ([상세 스펙](.backlog/done/tiered-report-storage-and-gdrive-link/spec.md))
  - `asset-monthly-report` 스킬을 v2.10 기준 및 레포지토리 단독 저장·안전 자동 커밋(생성 파일 1건 명시 스테이징)·`gdrive readonly` 폴백 구조로 개편하고 보고서 템플릿(`references/report-template.md`) 분리
  - `asset-auditor` 스킬의 변동성 보고서 양식을 개선하고 출력 템플릿(`OUTPUT-TEMPLATES.md`)을 분리하였으며, `asset-auditor`·`asset-advisor`의 시황 리포트 조회 경로를 로컬 우선 + Drive 폴백으로 정합화

### Removed
- **구버전 가이드 및 미사용 문서 정리**
  - 최신 UI와 맞지 않는 구버전 사용자 가이드(`docs/guide/` 및 스크린샷), 과거 스냅샷 분석 메모, 구 Gemini CLI 스킬 문서 및 키움 REST API PDF 등 22개 미사용 문서 삭제

---

## [2.10.0] - 2026-11-29

### Added
- **데스크탑 거래내역 UI 개선 및 현금성 거래 검증 일원화** ([상세 스펙](.backlog/done/transaction-ui-improvement/spec.md))
  - 데이터베이스 관리 페이지(`DbManagementPage`)의 고정 최대 폭(`max-w-6xl`) 제한을 해제하여 좌측 사이드바 접기 시 거래 내역 테이블이 뷰포트 전체 폭을 활용하도록 확장
  - 상단 신규 다중 입력 테이블과 하단 거래 내역 목록(인라인 수정 포함) 테이블에 열별 기본·최소 너비, 헤더 경계선 드래그 리사이즈(`useResizableColumns`), `localStorage` 영속화 및 `열 너비 초기화` 기능 추가
  - 원화(`KRW`) 거래의 입력·수정·조회 총액 셀 하단에 억/만 단위 한글 금액(`formatKoreanAmount`) 표기 추가 및 마스킹 모드 연동

### Changed
- **거래 테이블 `유형 → 자산` 선택 흐름 개편 및 FE·BE 현금성 자산 검증 강화** ([상세 스펙](.backlog/done/transaction-ui-improvement/spec.md))
  - 상·하단 거래 테이블의 열 순서를 `유형 → 자산`으로 재배치하고, 현금 전용·투자 전용·공통 거래 유형에 따라 허용 자산만 드롭다운에 필터링 및 자동 전환하도록 개선(`ledgerTransactionEngine.js`, `TransactionsTab.jsx`)
  - 백엔드 거래 서비스(`transaction_service.py`)의 단건 생성·일괄 생성·수정·이체 경로에서 현금 전용 거래 유형에 비현금 자산 지정 시 HTTP `400 Bad Request`를 반환하도록 도메인 검증 일원화

---

## [2.9.0] - 2026-11-29

### Added
- **격리 DB 기반 공식 Playwright E2E 하네스 및 핵심 사용자 여정 7개 스펙 구축** ([상세 스펙](.backlog/done/official-isolated-e2e-harness/spec.md))
  - 공유 개발 DB(`src/dev_assets.db`)를 건드리지 않는 격리 SQLite(`.e2e/e2e_assets.db`) + `FakeMarketAdapter` 기반 `@playwright/test` 하네스(`scripts/e2e_backend.py`, `src/frontend/playwright.config.js`) 신설
  - 대시보드, 원장 거래 관리, 스냅샷 5단계 위저드, 지출 관리, 비중·리스크 진단, 모바일 5대 탭을 검증하는 공식 E2E 스펙 및 통합 테스트 러너(`uv run scripts/test.py --e2e`, `--e2e-only`) 연결
- **관심종목·리스크·지출 백엔드 조회 응답 심화 및 단일 `AssetQueryPort` 정립** ([상세 스펙](.backlog/done/client-seam-and-expense-domain-deepening/spec.md))
  - 관심종목 시세 응답에 `stock_name`, 리스크 변동성 응답에 `max_mdd`·`risk_weight_ratio`·`top_risk_contributors`, 지출 목록 조회에 `category_name` 필터 및 전체 매칭 건수(`total_count`) 추가
  - 중립 패키지(`src/asset_query/`)에 `AssetQueryPort` 프로토콜과 단일 원격 HTTP 어댑터(`HttpAssetQueryAdapter`)·인프로세스 어댑터(`InProcessAssetQueryAdapter`) 도입
- **도메인 시나리오 빌더, 계약 검증 Fake HTTP 하네스 및 `ADR-0001` 기록** ([테스트 하네스 스펙](.backlog/done/test-seam-alignment-and-harness/spec.md), [스킬·ADR 스펙](.backlog/done/agent-skills-cli-cleanup-and-adr/spec.md))
  - 백엔드 선언적 시나리오 빌더(`tests/builders.py`)·`ASGITransport` 관통 테스트 픽스처 및 프론트엔드 계약 검증 `FakeFetch`·`renderWithProviders` 하네스(`src/frontend/src/test/`) 구축
  - 스킬 정책 마크다운 및 로컬 배치 CLI 유지 원칙을 `docs/adr/0001-keep-skill-policies-in-markdown-and-local-batch-cli.md`로 문서화

### Changed
- **시장 시세·환율·영업일 프로바이더 단일화 및 비동기 키움 클라이언트 통합** ([상세 스펙](.backlog/done/market-data-provider-unification/spec.md))
  - `MarketDataProvider`로 기준일 벌크 시세·환율 폴백·종목 검색·발행주식수·백그라운드 시세 갱신을 수렴하고, 단일 `AsyncKiwoomClient`(`src/kiwoom/client.py`)와 순수 `MarketCalendar`로 분리
  - 대시보드·포트폴리오·종목·섹터·시장·관심종목 라우터에 `Depends(get_market_provider)` DI 적용 및 `settings.toml` 통합 설정 로더 단일화
- **포트폴리오 원화 평가·시계열 수식·3중 백테스트 코어 심화** ([상세 스펙](.backlog/done/portfolio-valuation-and-timeseries-core/spec.md))
  - 일괄 원화 평가 모듈(`PortfolioValuation`), 순수 시계열 수식 모듈(`timeseries_metrics.py`), 거치식·적립식·동적 리밸런싱 단일 백테스트 코어(`simulation_backtest.py`) 추출 및 6개 도메인 모듈 중복 루프 대체
- **지출 도메인 모듈 추출 및 암호화 PDF 단일 복호화 파이프라인 구축** ([상세 스펙](.backlog/done/client-seam-and-expense-domain-deepening/spec.md))
  - 1,363줄 지출 라우터의 비즈니스 로직을 HTTP 비의존 `expense_service.py`로 추출하고, 암호화 PDF 기관 판별·파싱 시 복호화 및 텍스트 추출을 1회로 통합
  - 텔레그램 봇과 장마감 스케줄러의 자기 자신 HTTP 루프백을 제거하고 인프로세스 어댑터로 전환
- **프론트엔드 통신 단일화, 상태 머신 심화 및 데스크톱·모바일 공유 도메인 통합** ([통신·상태 머신 스펙](.backlog/done/frontend-transport-and-state-machines/spec.md), [공유 도메인 스펙](.backlog/done/frontend-shared-domain-modules/spec.md))
  - 19개 UI 모듈의 직접 `fetch()` 호출을 `apiClient`로 일원화하고, 원장 거래 행 순수 엔진(`ledgerTransactionEngine.js`) 및 스냅샷 5단계 위저드 상태 머신(`useSnapshotWizardEngine`) 심화
  - 시장·VIX·벤치마크(`marketDomain.js`), 리스크(`riskDomain.js`), 지출(`expenseDomain.js`), 비중(`ratioDomain.js`), 자산 추이(`assetTrendDomain.js`) 공유 도메인 구축 및 모바일→데스크톱 역참조 제거
- **정기 리포트 스킬 5종 정합화** ([상세 스펙](.backlog/done/agent-skills-cli-cleanup-and-adr/spec.md))
  - 5개 정기 리포트 스킬의 텔레그램 발송을 보고서 파일 경로 전달 방식으로 통일하고, `asset-monthly-report` 기여도 산출을 `get_benchmark_attribution` MCP 도구로 연동

### Fixed
- **과거 스냅샷 거래 경고 가드 및 정산·시계열 불일치 수정**
  - `TransactionsTab`이 실제 백엔드 응답 필드 `latest_date`를 읽도록 복구하여 과거 스냅샷 이전 거래 등록·수정·삭제 시 경고 모달이 정상 동작하도록 수정
  - USD 입출금(`tx.exchange_rate` 우선) 및 `TRANSFER` 순입출금 공식을 스냅샷 미리보기·계산·과거 재계산(`recalculate`)·대시보드에 일관 적용하고, 시장분석과 벤치마크 간 기간 수익률 기준가 공식을 통일
  - 스냅샷 위저드에서 연동 이체(`target_account_id`)·잔액 변경 시 영향 계좌 확정 상태를 원자적으로 무효화하고 예상 예수금 `EXCHANGE` 계산을 백엔드와 정렬
- **모바일 화면 데이터 정합성 및 새로고침·과잉 페칭 개선**
  - 모바일 지출 화면 초기 진입 시 상단 KPI·하단 거래 내역 기준월 동기화 및 `payment_method_alias` 계약 불일치 수정
  - 모바일 시장·리스크 새로고침이 실제 비동기 완료/실패를 대기하도록 개선하고, `MobileAssetsPage`의 불필요한 성과 히스토리 과잉 페칭 제거

### Removed
- 고아 CLI 스크립트 4종(`query_asset.py`, `query_market.py`, `query_stock.py`, `resolve_url.py`), 미사용 유령 `SnapshotService`, 얕은 `PriceService` 싱글톤, 방치된 레거시 E2E 스크립트 34종, 미사용 프론트엔드 서비스 메서드 및 위저드 레거시 별칭 제거

---

## [2.8.0] - 2026-11-22

### Added
- **모바일 비중 점검 탭 내 '리스크 관리(내재 변동성 진단)' 서브탭 추가**
  - 모바일 비중 점검 페이지(`MobileRatiosPage`)에 읽기 전용 리스크 관리 서브탭(`MobileRiskSection`) 신설
  - 조회 기간(`1M`, `3M`, `1Y`) 전환, S&P 500 대비 변동성 배수 상태 배지, 종목별 위험 지표 정렬(기여도순·자체 변동성순·보유금액순) 지원
  - 모바일 전용 2종 시각화 차트 카드(`MobileRiskChartsCard`: 종목별 자체 변동성 vs 기여도, 벤치마크 대비 낙폭(MDD) 방어력) 및 단위 테스트 구현
- **포트폴리오 내재 변동성 MCP 도구 추가 및 `asset-auditor` 리스크 검토 통합**
  - `get_portfolio_volatility` MCP 도구(`src/mcp/tools/risk.py`) 신설 및 서버 등록: 포트폴리오·벤치마크 변동성 요약, Max MDD, 위험 기여도 상위 종목(`top_risk_contributors`) 및 비중 대비 위험 배수(`risk_weight_ratio`) 반환
  - `asset-auditor` 스킬(`.agents/skills/asset-auditor/SKILL.md`)에 포트폴리오 내재 변동성·위험 기여도 기반 리스크 진단 항목 통합 및 MCP 서버 단위 테스트 추가

---

## [2.7.0] - 2026-11-22

### Added
- **리스크 관리 메뉴 전면 재설계 — 포트폴리오 내재 변동성 진단 및 실시간 매매 시뮬레이터** ([상세 스펙](.backlog/done/redesign-risk-management/spec.md))
  - 별도 DB 스키마 변경 없이 현재 보유 종목·예수금 비중과 유효 종가(`close_price > 0`) 기반 공분산 행렬을 실시간 계산하는 내재 변동성 API(`src/backend/routers/risk.py`, `src/backend/services/risk_service.py`) 구현
  - 데스크탑 리스크 관리 화면 3단 인터랙티브 UI 구축: 벤치마크(`S&P 500`, `NASDAQ`, `KOSPI`) 대비 변동성 스펙트럼 게이지·KPI 요약 카드·액셀/완충 자산 가이드 배너, `[종목별 자체 변동성 vs 기여도]`·`[벤치마크 대비 낙폭(MDD) 방어력]` 2종 시각화 차트 탭, 실제 현금 잔고 연동 What-if 매매 시뮬레이터 및 미보유/관심종목 편입 테스트 모달
- **데스크탑 시장분석 '환율분석' 서브메뉴 추가 및 키움 API 환율 일원화**
  - 사이드바 시장분석 하위에 `환율분석` 서브메뉴 및 전용 페이지(`ExchangeRateAnalysisPage`) 신설
  - 키움 API 기반 실시간 환율 동기화 및 하이브리드 환율 시계열·고저점 통계·주간 다운샘플링 분석 API 및 스케줄러 장애 알림 연동

### Changed
- **모바일 UI 클린 라이트(Clean Light) 테마 전면 개편**
  - 모바일 대시보드, 자산, 비중, 지출, 시장, 설정 전 페이지 및 공통 카드·탭바·차트 컴포넌트를 클린 라이트 디자인 시스템으로 전면 리디자인
  - `MobileHeaderContext` 및 `MobileStatusFeedback` 도입으로 모바일 상단 헤더 액션·상태 피드백 구조 일원화
- **MCP 리스크 요약 지표 전환 및 모바일 벤치마크 MDD 계산 정리**
  - `get_portfolio_status`, `get_asset_ratios` MCP 도구의 리스크 요약을 신규 포트폴리오 내재 변동성 지표로 전환
  - `MobileBenchmarkSection`의 포트폴리오 기간 MDD 산출을 벤치마크 차트 시계열 기반 계산으로 통합

### Removed
- **구버전 샤프·소티노 성과 분석 레거시 완전 삭제**
  - 기존 `/api/v1/performance/portfolio` 라우터(`src/backend/routers/performance.py`), 성과 서비스(`src/backend/services/performance_service.py`), 공식 안내 모달(`PerformanceInfoModal.jsx`) 및 관련 레거시 테스트 제거

---

## [2.6.0] - 2026-11-22

### Added
- **데스크탑·모바일 자산 추이 차트 상시 MDD 요약 바 및 하단 호버 상세 바 개선**
  - 데스크탑 `AssetChart` 및 모바일 `MobileAssetTrendCard`에 상시 MDD 요약 바 및 차트 하단 호버 상세 정보 바를 추가·개선하여 구간별 낙폭 및 시점별 지표를 직관적으로 확인 가능

### Changed
- **데스크탑 대시보드 레이아웃 재배치**
  - 대시보드(`DashboardPage`)의 자산 비중 및 자산 추이 차트를 상단 영역으로 재배치하여 핵심 현황 가시성 강화
- **데스크탑 사이드바 메뉴 순서 재정렬 및 '리스크 관리' 명칭 변경**
  - 사이드바(`Sidebar`) 메뉴 순서를 사용 빈도 기준으로 재정렬('비중 점검' 상단 이동, '시장분석' 하위 메뉴 정렬)
  - 기존 '위험조정 성과분석' 메뉴 및 페이지 타이틀 명칭을 '리스크 관리'로 변경

### Fixed
- **키움 토큰 갱신 재시도 추가 및 텔레그램 롱폴링 타임아웃 수정**
  - `KiwoomAuthManager` 토큰 발급/갱신 시 일시적 네트워크 오류에 대한 재시도 로직 및 `format_exception` 예외 포맷팅 보강
  - `TelegramClient.get_updates` 롱폴링 호출 시 재사용 `httpx.AsyncClient`의 기본 타임아웃 대신 요청별 전용 타임아웃(`timeout + 5`초)이 명시적으로 적용되도록 수정
- **yfinance 미국 뉴스 조회 시 Search fallback 로직 추가**
  - `scripts/query_us_news.py`에서 미국 종목 뉴스 조회 실패/빈 결과 시 `yfinance.Search` 기반 fallback 조회 경로 추가 및 단위 테스트 보강

---

## [2.5.0] - 2026-11-08

### Added
- **Tailscale HTTPS 연동 및 멀티 OS(Android/iOS) PWA 웹앱 환경 구축** ([상세 스펙](.backlog/done/tailscale-pwa-setup/spec.md))
  - 표준 PNG 규격 고해상도 앱 아이콘(`pwa-192x192.png`, `pwa-512x512.png`, `apple-touch-icon.png`) 생성 및 웹 매니페스트/HTML 메타 등록
  - Vite `allowedHosts` 설정을 통해 Tailscale HTTPS(`*.ts.net`) 직접 접속 및 Mixed Content 차단 방지를 위한 브라우저 API 기본 경로 상대화(`/api`) 적용
  - Android Chrome(WebAPK) 및 iOS Safari(홈 화면에 추가)에서 브라우저 주소창 없는 독립형(Standalone) 모바일 웹앱 구동 및 설치 가이드(`docs/pwa-install-guide.md`) 제공
- **지출관리 결제수단별 필터링 전환 및 요약 카드 인터랙션** ([상세 스펙](.backlog/done/expense-payment-method-filter/spec.md))
  - 지출 원장 툴바의 기존 '금융기관' 필터를 '결제수단' 드롭다운으로 전면 개편하고 상단 소유주 탭과 연동
  - 상단 '결제수단별 지출 요약' 카드 클릭 시 해당 결제수단으로 원장 필터 즉시 적용 및 활성 상태 시각화(토글 지원)
  - '현재 조건 전체 삭제' 시 선택된 결제수단 ID 기준 삭제 연동 및 확인 대화상자 조건 표시명 개선
- **실제 발생 손익(Actual P&L) 기반 개별 종목 포트폴리오 수익기여도(Attribution) 엔진 재설계** ([상세 스펙](.backlog/done/stock-attribution-redesign/spec.md))
  - 단순 기말 비중 곱하기 주가 등락률 근사 공식에서 단일 원장 거래 이력과 역사적 시세를 결합한 실제 발생 손익 기반 엔진으로 전면 개편
  - 미보유 기간 주가 등락 왜곡 제거, 분할 매수/매도 단가 반영, 기간 중 전량 매도(청산) 종목 분석 대상 포함
  - 주가 변동에 따른 자본 손익(Capital P&L)과 배당/이자 세후 손익(Dividend P&L) 분리 산출
  - 미국 종목(USD) 기본 통화 유지 및 기준일 단일 환율 체급 매칭으로 환차손 왜곡 배제
  - MCP `get_benchmark_attribution` 스키마 및 `asset-auditor` 스킬 동기화

### Improved
- **지수분석(MarketAnalysisPage) 초기 화면 로딩 속도 최적화** ([상세 스펙](.backlog/done/market-analysis-performance/spec.md))
  - `MarketCalendar` 공휴일 인스턴스 캐싱 및 `HistoricalPriceCache` 영업일 중복 연산 제거
  - `get_index_comparison_table` N+1 시세 조회를 4회 병렬 조회 및 인메모리 일괄 연산으로 전환
  - 프론트엔드 지수분석 '4대 지수 연간 수익률 비교' 탭 지연 로딩(Lazy Loading) 및 상태 캐싱 적용
- **GitHub Actions 러너 안정성 강화**
  - 장기 실행 러너 소켓 먹통 방지를 위해 PM2 주간 재시작(`cron_restart`) 설정 추가

---

## [2.4.0] - 2026-11-07

### Added
- **증권계좌 스냅샷 예수금 2단 비교 대조 UI 및 5단계 평가액 표기 개선** ([상세 스펙](.backlog/done/brokerage-snapshot-cash-comparison/spec.md))
  - 스냅샷 위저드 4단계(`Step4BrokerageDetail`)에 DB 원장 잔액과 신규 거래/이체 입금을 실시간 합산한 '현재 계좌 예상 원화/달러 예수금' 카드 배치 및 `[동일 적용 →]` 원클릭 버튼 제공
  - 실제 예수금 타이핑 시 예상 예수금과의 차액(`차액 없음`, `+원화`, `-달러`) 실시간 안내 배지 구현
  - 스냅샷 5단계(`Step5FinalConfirm`) 최종 확인 테이블에서 증권계좌 총 평가액(주식+예수금 합산)을 메인 굵은 글씨로 표시하고 하단 보조 텍스트로 예수금 잔액 병기
  - 백엔드 계좌 기준일 현금 잔액 조회 경량 엔드포인트(`GET /api/db/accounts/{account_id}/cash-balance`) 신설 및 증권 정산 응답(`BrokerageCalculateResponse`)에 `total_valuation` 필드 확장
- **거래내역 다중 입력 시트 및 인라인(In-line) 수정 UI 개편** ([상세 스펙](.backlog/done/transaction-sheet-and-inline-edit/spec.md))
  - 상단 신규 거래 다중 행 입력 시트 컴포넌트 신설 및 다중 행 추가/삭제, 키보드 Tab/Enter 빠른 입력, 원자적 일괄 등록(`POST /api/db/transactions/bulk`) API 및 서비스 구현
  - 하단 거래내역 테이블 컬럼을 9개(ID, 일자, 계좌명, 자산분류, 유형, 종목/내용, 금액/수량, 단가/수수료, 메모/작업)로 전면 개편
  - 거래내역 행 더블클릭 또는 '수정' 버튼 클릭 시 테이블 제자리(In-line) 편집 모드 전환 및 단일 거래 즉시 수정/취소 지원
- **입출금 제외 자산 수익 지수 및 실시간 추이 시각화** ([상세 스펙](.backlog/done/visualize-net-asset-returns/spec.md))
  - 스냅샷 주기별 TWR(시간가중수익률) 기반 순수 자산 수익 지수(1,000pt 기준) 산출 및 현재 실시간 평가액을 연결하는 실시간 차트 끝점 병합 API 구현
  - 데스크톱 대시보드 자산 추이 차트(`AssetChart`) 내 `수익 지수(Index)` 탭 신설, 벤치마크(S&P 500, KOSPI) 대비 상대 성과 및 순수 투자 성과 곡선 시각화
  - 모바일 대시보드 상단 2번째 위치에 자산 추이 및 수익 지수를 토글할 수 있는 전용 카드(`MobileAssetTrendCard`) 신설

---

## [2.3.0] - 2026-11-01

### Added
- **asset-auditor 7단계 파이프라인 개편 및 투자가설/감사 저널 SSOT 체계 구축**
  - 자산 점검, 포트폴리오 성과 진단, 매매 복기 및 1:1 투자 원칙 검증(Grill-Me)을 수행하는 7단계 표준 감사 파이프라인 정립
  - 종목별 투자 가설 문서(`docs/theses/*.md`) 및 감사 리포트/저널(`docs/audits/`) 저장소 내 영속화

### Changed
- **주식 서브 카테고리 '배당주' 제거 및 배당 분석 탭 개편** ([상세 스펙](.backlog/done/remove-dividend-category/spec.md))
  - 주식 서브 카테고리(`SubCategoryEnum`)에서 `DIVIDEND`(배당주) 항목 제거 및 유효성 검증 정합성 수정
  - 배당 분석 페이지를 특정 서브 카테고리 기준에서 주식/채권/전체 자산 관점의 배당 흐름 및 배당률 분석으로 개편
  - 기존 배당주 카테고리 참조 단위 테스트 및 프론트엔드 테스트 코드 동기화

### Improved
- **테스트 및 개발 환경 안정화**
  - SQLite In-memory 락 경합 방지를 위한 `GEMINI.md` pytest 순차 실행 준수 규칙 명시

---

## [2.2.0] - 2026-11-01

### Added
- **Alembic 기반 데이터베이스 버전 및 마이그레이션 관리 시스템 구축** ([상세 스펙](.backlog/done/alembic-db-migrations/spec.md))
  - SQLAlchemy Alembic 환경 구축 및 SQLite Batch Mode 지원 (`alembic.ini`, `alembic/`)
  - 서버 기동 시 미적용 마이그레이션 자동 감지, 사전 자동 백업(`./backups/assets_*.db`) 및 안전 업그레이드 연동
  - `AccountSnapshot` 유니크 제약조건 모델 반영 및 초기 Baseline 마이그레이션 확립
  - 과거 레거시 일회성 마이그레이션 스크립트 정리 및 `GEMINI.md` 스키마 관리 규칙 문서화
- **데스크톱 웹 환경 설정 관리 및 서버 재시작 기능** ([상세 스펙](.backlog/done/desktop-settings-and-server-restart/spec.md))
  - 사이드바 내 '환경 설정 및 서버 관리' (`/system/settings`) 전용 관리 화면 신설
  - Dual Mode 편집기 제공 (섹션별 구조화된 폼 UI 및 Raw TOML 텍스트 에디터)
  - `tomlkit` 라이브러리를 활용한 한글 주석 보존, TOML 스키마 유효성 검증 지원
  - 파일 저장 직전 자동 백업(`settings.toml.bak`) 생성 및 '직전 설정 복원' 기능 지원
  - 웹 UI 및 REST API 기반 서버 비동기 재시작(`POST /api/v1/system/restart`) 및 실시간 헬스체크 폴링
- **스냅샷 위저드 순서 변경(현금계좌 우선) 및 계좌 이체(TRANSFER) 자동 연동** ([상세 스펙](.backlog/done/snapshot-bank-first-and-transfer/spec.md))
  - 스냅샷 생성 위저드를 현금계좌(은행) → 주식계좌(증권) 순으로 5단계 재구성
  - 위저드 단계별 신규 거래 추가 시 이체(`TRANSFER`) 유형 및 도착 계좌 선택 지원
  - 타 계좌에서 송금된 이체 내역을 도착 계좌 거래 테이블에 읽기 전용 입금(`DEPOSIT`) 행으로 자동 연동 렌더링
  - 도착 계좌 정산 시 이체 입금을 자동 반영하여 이론 잔액(`theoretical_krw`) 및 차액 왜곡 해소
  - 통합 저장 시 고유 `transfer_pair_id`를 공유하는 출금+입금 쌍 원자적 영속화
- **계좌 이체(TRANSFER) 거래 내역 수정 및 도착 계좌 연동** ([상세 스펙](.backlog/done/transfer-transaction-edit/spec.md))
  - 마스터 관리 거래 내역 탭에서 기존 거래를 이체(`TRANSFER`) 유형으로 수정하거나 도착 계좌 변경 지원
  - 백엔드 `TransactionSchema`에 `target_account_id` 추가 및 서비스 레이어 이체 쌍 동기화 로직 구현
  - 기존 이체 쌍을 일반 거래로 수정 시 상대 짝 거래 자동 삭제 및 단독 거래 전환 지원

---

## [2.1.7] - 2026-10-31

### Added
- **지출 관리 계좌 입금 음수 지출 반영 및 거래 일괄 삭제** ([상세 스펙](.backlog/expense-negative-deposit-and-bulk-delete/spec.md))
  - 은행 계좌 입금 거래의 음수(`-`) 지출 변환 및 통계 상계 집계 반영
  - 데스크톱 지출관리 화면 일괄 삭제(선택 삭제 및 조건별 전체 삭제) UI 및 API 구현
  - 명세서 업로드 미리보기 모달 UI 개선 (입출금 뱃지 및 음수 금액 렌더링)

### Fixed
- **텔레그램 봇 안정화**
  - `/restart` 명령 시 무한 재시작 방지 및 안전 부팅 메커니즘 구축

---

## [2.1.6] - 2026-10-30

### Added
- **벤치마크 다기간 성과 및 포트폴리오 종목별 손익 기여도(Attribution)** ([상세 스펙](.backlog/done/benchmark-attribution/spec.md))
  - 벤치마크 다기간 성과 및 보유 종목 손익 기여도 계산 백엔드 API 구현
  - `get_benchmark_attribution` MCP 도구 구현
  - `asset-auditor` 스킬 개정 및 벤치마크 기여도 MCP 연동

---

## [2.1.5] - 2026-10-29

### Added
- **국민은행 및 신한은행 암호화 거래내역 명세서 지원** ([상세 스펙](.backlog/done/expense-bank-statement-support/spec.md))
  - 국민은행 및 신한은행 다중 월 암호화 거래내역 PDF 파서 및 업로드 미리보기 API 구현
  - 결제수단-명세서 금융기관 일치 검증 로직 및 오업로드 방지 에러 구현
  - 명세서 업로드 모달 UI 개선 (대상 월 선택기, PDF 안내, 제외 경고 배너)

### Changed
- **동적 리밸런싱 전략 강화**
  - S&P 500 MDD 및 VIX 기반 동적 리밸런싱 원칙 추가 및 관련 스킬 리팩토링
