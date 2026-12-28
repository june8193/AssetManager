# Spec: 네이티브 `<dialog>` 모달 전환 및 Popover API·Anchor Positioning 도입

## Problem Statement (문제 정의)

앱 전체 14곳의 모달·바텀시트가 모두 수동 `fixed inset-0` 오버레이로 구현되어 있어 포커스 트랩·포커스 복원·배경 비활성화(`inert`)·`Esc` 닫기·스크롤 연쇄 차단이 일관되지 않거나 누락되어 있다(예: 과거 거래 경고 모달은 `role="dialog"`, `Esc`, 포커스 트랩 전무). 또한 PC 리스크 지표 설명 팝오버는 전역 `document` 이벤트 리스너와 정적 좌우 정렬 prop에 의존해 뷰포트 가장자리나 `overflow-hidden` 컨테이너에서 클리핑될 수 있다.

## Solution (해결 방안)

확장-축소(expand-contract) 패턴으로 공용 네이티브 `<dialog>` 래퍼를 먼저 구축하고 핵심 모달 4종 → 잔여 모달 10곳 순으로 2단계에 걸쳐 마이그레이션한다. 이어서 PC 리스크 지표 팝오버를 네이티브 `Popover API` + CSS Anchor Positioning으로 전환한다.

## User Stories (사용자 스토리)

1. As a 사용자(키보드·마우스·모바일), I want 모든 모달과 모바일 바텀시트가 열릴 때 배경이 자동 비활성화되고 포커스가 모달 안에 머물며 `Esc`나 바깥 클릭으로 닫힌 뒤 원래 버튼으로 포커스가 돌아오기를, so that Chrome과 맥/아이폰 Safari 어디서나 안정적이고 접근성 높게 조작할 수 있다.
2. As a PC 사용자, I want 리스크 지표 `ⓘ` 설명 팝오버가 상위 컨테이너의 스크롤·클리핑에 잘리지 않고 화면 가장자리에서 자동으로 반대 방향으로 펼쳐지며 바깥 클릭·`Esc`로 깔끔하게 닫히기를, so that 표나 카드 끝자락의 지표 설명도 가리지 않고 읽을 수 있다.

## Implementation Decisions (구현 결정사항)

- **공용 네이티브 `<dialog>` 래퍼 구축**:
  - `ref`를 통해 `showModal()`/`close()` 생명주기를 관리해 브라우저 기본 top-layer, 자동 포커스 트랩·복원, 배경 `inert`, `Esc`·모바일 뒤로가기 닫기를 활용한다.
  - 네이티브 모달에 `role="dialog"`·`aria-modal`을 중복 부여하지 않고 `aria-labelledby`/`aria-label`로 접근 가능한 이름을 연결하며, 파괴적 확인 모달은 안전 동작(`취소`) 버튼에 `autofocus`를 부여한다.
  - `dialog:modal { overscroll-behavior: contain; }` 및 `dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }`를 적용하며, `html`/`body`에 `overflow: hidden`·`position: fixed` 스크롤 잠금을 넣지 않는다.
  - 바깥 클릭 닫기를 허용하는 모달에는 `closedby="any"`를 부여하되, **권장 브라우저 폴백 정책**에 따라 `'closedBy' in HTMLDialogElement.prototype` 기능 감지 후 Safari 미지원 환경에서는 `pointerdown`+`pointerup` 좌표 판정 경량 폴백을 실행한다(드래그 선택 중 바깥에서 포인터를 놓을 때 오닫힘 방지).
- **확장-축소 2단계 마이그레이션**: 배치 1에서 공용 래퍼 신설 + 핵심·핫스팟 모달 4종(과거 거래 경고, 스냅샷 재계산, 모바일 리스크 바텀시트, 리스크 티커 추가)을 전환하고, 배치 2에서 지출 모달 4종·동적 리밸런싱 프리셋 3종·관심종목·시스템 설정 잔여 10곳을 전환한 뒤 수동 `fixed inset-0` 모달 오버레이 패턴을 제거한다.
- **네이티브 Popover + CSS Anchor Positioning**:
  - PC 리스크 지표 팝오버를 `useId()` 기반 고유 ID + `popover="auto"` + `popovertarget`으로 전환하고 수동 `document` `keydown`/`mousedown` 리스너를 제거한다.
  - **권장 브라우저 폴백 정책**에 따라 외부 폴리필 패키지를 추가하지 않고, CSS `@supports (position-area: block-end)` 내부에서만 `inset: auto; margin: 0; position-area: block-end span-inline-end; position-try-fallbacks: flip-block, flip-inline, flip-block flip-inline;`을 적용하며, 미지원 브라우저(Firefox)용 `@supports not` 안전 배치 폴백을 제공한다.

## Testing Decisions (테스트 결정사항)

- **검증 기준**: 수동 오버레이 클래스나 내부 리스너 구현이 아니라, 모달·팝오버의 열기/닫기/취소/확인, `Esc` 및 바깥 클릭 닫기, 포커스 복원 및 `closedby` 폴백 경로를 검증한다.
- **사전 합의된 테스트 심 (Pre-agreed Seams)**:
  - **Vitest + RTL 컴포넌트 심 (`happy-dom` 환경 `<dialog>`/`showModal` 및 `closedby` 폴백 경로 테스트)**: Catches 모달 열기/닫기/취소/확인 콜백, `Esc`/`cancel` 이벤트, `'closedBy' in HTMLDialogElement.prototype === false` 분기의 `pointerdown`/`pointerup` 좌표 판정 폴백, 파괴적 모달 안전 버튼 포커스, Popover 토글 및 기존 기능 회귀 / Misses 실제 브라우저 top-layer 스태킹 및 CSS Anchor Positioning 좌표 플립
  - **Playwright E2E 브라우저 심 (실제 Chromium + 격리 개발 서버)**: Catches 네이티브 `<dialog>` top-layer 렌더링, `::backdrop`, `Esc` 및 바깥 클릭 닫기, 닫힘 후 트리거 버튼 포커스 복원, 모바일 리스크 바텀시트·PC 리스크 팝오버 표시 및 잘림 방지 / Misses Safari/Firefox 네이티브 엔진 차이(폴백 코드 경로는 Vitest로 별도 검증)
- **참고할 기존 테스트 패턴(Prior art)**: 스냅샷 재계산·지출 관리·리스크 지표 설명 모달/팝오버 단위 테스트 및 Playwright E2E.

## Out of Scope (범위 제외 사항)

- 외부 폴리필 패키지(`@oddbird/popover-polyfill`, `@oddbird/css-anchor-positioning`) 도입.
- 모달 내부 비즈니스 폼 로직 변경.
- 모바일·데스크톱 색상·디자인 전면 개편.

## Further Notes (기타 참고사항)

- `happy-dom` 테스트 환경의 `HTMLDialogElement.prototype.showModal`/`close` 지원 여부를 확인하고 필요 시 테스트 셋업에 표준 호환 스텁을 보완한다.
