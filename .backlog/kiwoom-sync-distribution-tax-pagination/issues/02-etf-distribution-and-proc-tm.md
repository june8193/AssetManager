# 02 — 국내 ETF 분배금 적요 파싱 및 처리시각(proc_tm) 반영

**Spec:** [spec.md](../spec.md)

**What to build:** 종합거래내역(`kt00015`) 파서가 국내 상장 ETF의 `"수익분배금입금"` 등 `"분배금"` 포함 적요를 `INTEREST` 거래로 수집해 분배금 전용 메모로 저장하고, `proc_tm` 처리시각을 `traded_at`에 반영하여 동기화 결과 및 알림에 시각까지 포함되도록 구현한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 종합거래내역 배당/분배금 분기 조건을 `"배당금"` 또는 `"분배금"` 포함(단 `"환전"`·`"정산"` 키워드 제외)으로 확장하여 `수익분배금입금` 등 국내 ETF 분배금이 `INTEREST`로 파싱·적재된다.
- [ ] 적요명에 `"분배금"`이 포함된 경우 소급 여부에 따라 `"키움 자동저장 (소급 분배금)"` 또는 `"키움 자동저장 (분배금)"` 메모로 저장하고, 기존 `"배당금"` 적요의 메모 표기는 유지한다.
- [ ] `kt00015` 거래 시각 추출 우선순위에 `proc_tm` 폴백(`trde_tm` → `cntr_tm` → `proc_tm`)을 추가하여 `"11:50:26"` 같은 처리시각이 `traded_at`에 `"YYYY-MM-DD HH:MM"` 형식으로 반영된다(시각 필드가 모두 없으면 기존과 동일하게 `"YYYY-MM-DD"` 유지).
- [ ] `KiwoomTransactionService.sync_transactions` 심에서 `TIGER 미국달러단기채권액티브(A329750)`의 `수익분배금입금` 425,200원(`incm_resi_tax=0`, `proc_tm="11:50:26"`)이 당일/소급 동기화 모두 정상 적재되고 `external_id`, `memo`, `traded_at`이 기대값과 일치하며 재동기화 시 중복 적재되지 않음을 검증한다.
