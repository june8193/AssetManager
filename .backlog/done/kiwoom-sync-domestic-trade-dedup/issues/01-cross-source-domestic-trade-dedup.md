# 01 — 키움 국내 매매 당일 체결·소급 원장 교차 중복 방지 가드

**Spec:** [spec.md](../spec.md)

**What to build:** `kt00015` 소급 국내 주식 매매(`BUY`/`SELL`, `KRW`) 적재 시 이미 당일 체결(`ka10076`)로 저장된 `AUTO_KIWOOM` 비원장 거래와의 교차 중복을 `external_id` 선필터링 + `(account_id, asset_id, transaction_date, type)` 단위 그룹 합계·1:1 소비 혼합 매칭으로 차단하고, 재동기화 시 완전 멱등성을 보장한다.

**Blocked by:** None — can start immediately

**Status:** resolved

- [x] 원장 식별자(`^\d{8}_`)와 비원장 체결 식별자(주문번호 및 레거시 `None`)를 구분하고, `kt00015` 소급 국내 매매 적재 전 `external_id` 선필터링으로 이미 DB에 존재하는 원장 행을 먼저 제외한다.
- [x] 미매칭 소급 국내 매매를 `(account_id, asset_id, transaction_date, type)` 단위로 그룹화해 동일 그룹의 기존 `AUTO_KIWOOM` 비원장 체결 총 수량(`existing_exec_qty`)과 미매칭 소급 총 수량(`remaining_ledger_qty`)을 비교한다:
  - `existing_exec_qty >= remaining_ledger_qty`이면 단일 주문·복수 주문·분할 체결(평균단가 반올림 오차 포함) 모두 일괄 스킵한다.
  - `0 < existing_exec_qty < remaining_ledger_qty`이면 기존 체결 풀에서 `(quantity, total_amount)` 일치 건을 1:1 소비해 스킵하고 미반영 소급 매매만 신규 적재한다.
  - `existing_exec_qty == 0`이면 기존 수동 거래 매칭 및 신규 적재 흐름을 그대로 유지한다.
- [x] 교차 중복으로 스킵된 소급 매매는 `synced_transactions`에 포함하지 않으며, 기존 `ka10076` DB 행의 `external_id`와 `memo`를 수정하지 않고 보존한다.
- [x] `KiwoomTransactionService.sync_transactions` 심에서 ① 단일 주문 교차 중복 차단(12/17 사례) ② 호가별 분할 체결 교차 중복 차단(1행 65주 vs 3행 19+22+24주) ③ 부분 반영 1:1 소비 및 후속 재동기화 완전 멱등성 ④ 레거시 `ka10076`(`external_id=None`) 교차 중복 차단 ⑤ 기존 체결 미존재 시 분할 체결 3행 정상 적재 및 원장 `external_id` 재동기화 멱등성을 검증하는 테스트가 모두 통과하고, 전체 백엔드 순차 테스트(`uv run pytest`) 회귀가 없다.

## Comments

- **완료 커밋**: `0e6cf32` (`feat(kiwoom-sync): 당일 체결·소급 원장 간 국내 매매 교차 중복 방지 가드 추가`)
- **검증**: 신규 테스트 6건 통과, 전체 백엔드 순차 테스트 `1014 passed, 1 skipped` (49.59s), 2축 병렬 코드 리뷰 2회차 통과 (Hard Violation 0건, Spec 이슈 0건).
