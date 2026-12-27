# 02 — 종합원장 소급 국내 매매의 정산 배치 시각(proc_tm) 오표시 제거

**Spec:** [spec.md](../spec.md)

**What to build:** `kt00015` 종합거래내역의 소급 국내 주식 매매 파싱 시 야간 정산 배치 시각(`proc_tm`, 예: `01:57:03`, `prcsr="DAILY"`)이 `traded_at`에 체결 시각처럼 결합되지 않도록 `proc_tm` 폴백을 제외하고, 배당·분배금·배당세·환전의 `proc_tm` 반영은 그대로 유지한다.

**Blocked by:** 01-cross-source-domestic-trade-dedup

**Status:** resolved

- [x] `_select_ledger_time`이 `proc_tm` 폴백 허용 여부(`include_proc_tm`)를 제어할 수 있으며, `_parse_ledger_entries`의 소급 국내 주식 매매(`장내매수`/`장내매도`) 파싱에서는 `proc_tm`을 제외하고 `trde_tm` → `cntr_tm`만 참조한다(유효 시각이 없으면 `traded_at`은 `"YYYY-MM-DD"` 포맷).
- [x] 배당금·분배금(`INTEREST`), 배당세(`TAX`), 환전(`EXCHANGE`) 항목은 기존과 동일하게 `proc_tm` 처리시각이 `traded_at`에 `"YYYY-MM-DD HH:MM"`으로 정상 반영된다.
- [x] `KiwoomTransactionService.sync_transactions` 심에서 ① `proc_tm="01:57:03"`, `prcsr="DAILY"`인 소급 국내 매매의 `traded_at`이 `"YYYY-MM-DD"`(시각 제외)로 출력됨 ② `trde_tm` 또는 `cntr_tm`이 존재하는 소급 매매는 해당 시각이 반영됨 ③ `proc_tm="11:50:26"`인 분배금의 `traded_at`이 `"YYYY-MM-DD 11:50"`으로 유지됨을 검증하는 테스트가 통과하고, 전체 백엔드 순차 테스트(`uv run pytest`) 회귀가 없다.

## Comments

- **완료 커밋**: `0a13441` (`fix(kiwoom-sync): 소급 국내 매매 거래시각에서 정산 배치 시각(proc_tm) 폴백 제외`)
- **검증**: 신규 테스트 3건 통과, 전체 백엔드 순차 테스트 `1017 passed, 1 skipped` (50.24s), 단일 파일 재검증 `38 passed`, 2축 병렬 코드 리뷰 1회차 통과 (Hard Violation 0건, Spec 결함 0건).
