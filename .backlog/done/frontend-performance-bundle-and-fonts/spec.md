# Spec: 프론트엔드 초기 번들 코드 스플리팅 및 폰트·Workbox 로딩 최적화

## Problem Statement (문제 정의)

프론트엔드 앱이 데스크톱·모바일 25개 이상 페이지를 최상위에서 정적 import하고 벤더 청킹을 설정하지 않아 초기 진입 시 1.5 MB 단일 JS 번들을 다운로드·파싱한다. 또한 코드베이스 어디에서도 사용하지 않는 `Material+Symbols+Outlined` Google Fonts CSS를 렌더-블로킹으로 로드하고, 버전 고정 Pretendard CDN 스타일시트에 SRI(`integrity`·`crossorigin`·`referrerpolicy`)가 누락되어 있으며, Google Fonts `preconnect` 누락 및 Workbox의 opaque 응답(`status: 0`) `CacheFirst` 캐싱이 존재한다.

## Solution (해결 방안)

미사용 폰트 스타일시트를 제거하고 Pretendard CDN SRI·`Referrer-Policy`·Google Fonts `preconnect` 및 안전한 Workbox 폰트 캐싱을 적용한 뒤, 라우트 단위 `React.lazy`+`<Suspense>`와 Vite 벤더 청킹으로 단일 진입 번들을 분할한다.

## User Stories (사용자 스토리)

1. As a 모바일·데스크톱 사용자, I want 초기 진입 시 현재 화면에 필요한 코드만 내려받고 불필요한 외부 아이콘 폰트 다운로드를 기다리지 않기를, so that 앱 첫 화면 로딩(LCP)과 반응성(INP)이 눈에 띄게 빨라진다.
2. As a 사용자, I want 외부 CDN에서 불러오는 웹 폰트 스타일시트가 암호학적 무결성(SRI)과 Referrer 제한으로 보호되기를, so that 서드파티 CDN 변조나 경로 정보 유출 위험을 줄일 수 있다.

## Implementation Decisions (구현 결정사항)

- **폰트 리소스 정리 및 힌트**: 미사용 `Material+Symbols+Outlined` `<link>`를 제거하고, 실제 사용하는 Google Fonts 출처에 `preconnect`를 추가한다(`fonts.gstatic.com`은 `crossorigin` 포함).
- **외부 서브리소스 보안(SRI)**: 버전 고정 Pretendard v1.3.9 CDN `<link rel="stylesheet">`에 빌드·릴리즈 시점에 검증된 `integrity="sha384-..."`, `crossorigin="anonymous"`, `referrerpolicy="no-referrer"`를 적용하고, 문서 기본 `<meta name="referrer" content="strict-origin-when-cross-origin">`을 선언한다.
- **Workbox 캐싱 정책 교정**: 서드파티 폰트 런타임 캐싱에서 opaque 응답(`status: 0`)을 `CacheFirst`로 저장하지 않도록 CORS 요청 또는 `StaleWhileRevalidate` 전략으로 조정한다.
- **코드 스플리팅 및 벤더 청킹**: 앱의 데스크톱·모바일·관리자 페이지 라우트를 `React.lazy` + `<Suspense>` 로딩 폴백으로 전환하고, Vite `manualChunks`로 핵심 프레임워크(React)·차트(Recharts)·애니메이션(Framer Motion) 벤더 청크를 분리한다.
- **브라우저 지원·폴백 정책**: ES Dynamic `import()`, `<link rel="preconnect">`, HTML `<link>` SRI 모두 Baseline Widely available이므로 외부 폴리필을 추가하지 않는다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 내부 청크 이름 세부사항이 아니라, 프로덕션 빌드 산출물의 분할·보안 속성·PWA 설정 정합성과 실제 라우트 전환 동작을 검증한다.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  - **Vite 프로덕션 빌드 & 정적 산출물 계약 심 (`pnpm build` + `legacy-scan` + HTML/PWA 설정 테스트)**: Catches 초기 진입 JS 단일 번들 분할 달성, 미사용 `Material Symbols` 제거, Pretendard SRI·`crossorigin`·`referrerpolicy`·`preconnect` 존재, Workbox opaque `CacheFirst` 회귀 / Misses 실제 브라우저에서의 지연 로딩 라우트 전환 체감 및 에러 바운더리 동작
  - **Vitest 라우팅 테스트 + Playwright E2E 심 (실제 Chromium + 격리 개발 서버)**: Catches `React.lazy` 페이지 전환 시 흰 화면·무한 로딩·viewer 권한 리다이렉트·PWA 프리캐시 오동작 회귀 / Misses 실모바일 저속 네트워크 대역폭에서의 실제 LCP 수치
- **참고할 기존 테스트 패턴(Prior art)**: PWA·Vite 설정 계약 테스트, 앱 라우팅 테스트, Playwright E2E 스위트.

## Out of Scope (범위 제외 사항)

- 웹 폰트 자체의 셀프 호스팅 전환.
- 디자인·타이포그래피 변경.
- 모달·팝오버·접근성 리팩토링(별도 스펙에서 다룸).

## Further Notes (기타 참고사항)

- Pretendard SRI 해시는 고정 버전 v1.3.9 에셋 바이트에서 SHA-384로 산출해 하드코딩한다(런타임 원격 해시 계산 금지).
