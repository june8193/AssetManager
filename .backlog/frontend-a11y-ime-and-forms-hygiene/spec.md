# Spec: 한국어 IME 안전 가드, 접근성 랜드마크·ARIA, 동적 뷰포트 및 폼·JS 위생 개선

## Problem Statement (문제 정의)

거래내역 탭의 `Enter` 키다운 핸들러가 한글 IME 조합 상태를 확인하지 않아 조합 확정 시 조기 저장·행 추가 버그가 발생한다. 또한 한국어 앱임에도 문서 언어가 `<html lang="en">`으로 잘못 선언되어 있고, 데스크톱 레이아웃의 `<main>`·스킵 링크와 사이드바 `<aside>`·ARIA 상태가 누락되어 있다. 모바일 앱 쉘은 정적 `100vh`(`h-screen`)를 사용해 주소창 변화 시 클리핑 위험이 있고, 금융 숫자 입력 `inputMode`·위저드 진행바 `aria-current="step"`·ES2023 비변이 배열 메서드(`.toSorted`/`.toReversed`)가 미적용 상태다.

## Solution (해결 방안)

한국어 IME Enter 안전 가드(Safari `keyCode === 229` 병행 폴백 포함), `<html lang="ko">`·데스크톱 랜드마크·사이드바 ARIA, `h-dvh`/`min-h-dvh` 동적 뷰포트, 숫자 입력 `inputMode`·위저드 진행바 시맨틱, ES2023 비변이 배열 메서드를 단계적으로 적용해 `legacy-scan` 검증 이슈 0건과 접근성·모바일 입력 품질을 확보한다.

## User Stories (사용자 스토리)

1. As a 한국어 사용자, I want 거래내역 메모를 한글로 입력하고 `Enter`로 조합을 확정할 때 인라인 수정이 조기 저장되거나 새 행이 의도치 않게 추가되지 않기를, so that Safari와 Chrome 모두에서 오입력 없이 거래를 기록할 수 있다.
2. As a 키보드·보조기기 사용자, I want 한국어 문서 언어(`lang="ko"`), 데스크톱 `<main>`·스킵 링크, 사이드바 펼침/현재 페이지/마스킹 상태 ARIA, 스냅샷 위저드 단계 진행 시맨틱이 정확히 전달되기를, so that 키보드와 스크린 리더로 화면을 혼란 없이 탐색할 수 있다.
3. As a 모바일·태블릿 사용자, I want 브라우저 주소창이 접히고 펼쳐져도 하단 탭 바가 잘리지 않고(`dvh`), 금액·수량 입력 시 숫자 키패드(`inputMode`)가 바로 열리기를, so that 모바일 PWA와 태블릿에서 편리하게 조회·입력할 수 있다.

## Implementation Decisions (구현 결정사항)

- **IME 안전 가드**: 거래내역 인라인 수정과 신규 행 메모 입력의 `Enter` 키다운 핸들러에 `isComposing || keyCode === 229` 가드를 적용한다(Safari WebKit #165004 `compositionend` 순서 버그 대응).
- **ES2023 비변이 배열**: 정적 스캔(`legacy-scan`)으로 검증된 일반 배열 8곳의 얕은 복사 후 정렬/역순(`[...arr].sort()`/`[...arr].reverse()`)을 `.toSorted()`/`.toReversed()`로 치환한다.
- **문서 언어·랜드마크·사이드바 ARIA**: 문서 루트를 `<html lang="ko">`로 교정하고, 데스크톱 레이아웃에 단일 `<main>` 랜드마크와 키보드 포커스 시 노출되는 `.visually-hidden` 스킵 링크를 추가한다. 사이드바 외곽을 `<aside>`로 전환하고 하위 메뉴 토글(`aria-expanded`), 활성 메뉴 링크(`aria-current="page"`), 마스킹 토글(`aria-pressed`) 상태를 노출한다.
- **동적 뷰포트 및 폼 시맨틱**: 모바일·데스크톱 앱 쉘·로그인·에러 화면의 정적 `h-screen`/`min-h-screen`을 `h-dvh`/`min-h-dvh`로 전환한다. 거래·스냅샷 숫자 `<input type="text">`에 `inputMode="decimal"`(원화 정수 금액은 `numeric`)과 `enterKeyHint`를 추가한다. 스냅샷 위저드 진행바를 `<nav aria-label="스냅샷 생성 단계"><ol>` 및 활성 단계 `aria-current="step"`으로 구조화하고 단계 전환 시 새 단계 제목(`tabindex="-1"`)으로 포커스를 이동한다.
- **브라우저 지원·폴백 정책**: 권장안 확정 — 외부 폴리필 없이 경량 네이티브/CSS 점진적 향상만 적용(`keyCode === 229` 병행 외 `dvh`, `inputmode`, `toSorted`, ARIA는 모두 Baseline Widely available).

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 내부 핸들러 이름이 아니라, IME 조합/비조합 키보드 입력 결과, DOM 랜드마크·ARIA 상태, `inputMode`, 정렬 불변성 및 정적 스캔 0건 여부를 검증한다.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  - **Vitest + RTL UI 상호작용 심 (`renderWithProviders`)**: Catches IME 조합 중(`isComposing: true` / `keyCode: 229`) Enter 무시 및 비조합 Enter 정상 동작, 랜드마크·사이드바·위저드 ARIA 속성, `inputMode`, 비변이 정렬 출력 정합성 / Misses 실제 iOS Safari 물리 키보드·동적 주소창 높이 변화
  - **`legacy-scan` 정적 검증 + Playwright E2E 심**: Catches `legacy-scan` 검증 이슈 0건 달성, 실제 브라우저에서 스킵 링크·사이드바·거래내역·스냅샷 위저드 및 모바일 뷰포트 레이아웃 회귀 / Misses 스크린 리더 음성 엔진(VoiceOver) 실청취 품질
- **참고할 기존 테스트 패턴(Prior art)**: 거래내역 탭·사이드바·모바일 레이아웃·위저드 단계 컴포넌트 Vitest 테스트 및 거래내역·위저드 Playwright E2E.

## Out of Scope (범위 제외 사항)

- 모달 `<dialog>` 및 팝오버 전환(별도 스펙 `frontend-native-dialog-and-popover`에서 다룸).
- 시각적 디자인·컬러 팔레트 개편.
- 거래 도메인 계산 규칙 변경(`transaction-and-snapshot-settlement-unification` 스펙에서 다룸).

## Further Notes (기타 참고사항)

- `transaction-and-snapshot-settlement-unification` 및 `frontend-performance-bundle-and-fonts` 완료 후 착수하면 편집 충돌을 피할 수 있다.
