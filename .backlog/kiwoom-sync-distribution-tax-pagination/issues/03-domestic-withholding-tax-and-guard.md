# 03 — 국내 배당·분배금 원천징수세 분리 기록 및 과거 소급 보호 가드

**Spec:** [spec.md](../spec.md)

**What to build:** 국내 원화 배당·분배금에 원천징수세(`incm_resi_tax > 0`)가 포함된 경우 세전 `INTEREST`와 원천징수세 파생 `TAX`를 2건으로 분리 적재하고, 이미 DB에 동일 부모 `external_id`의 `INTEREST`가 존재하는 과거 배당 건은 소급 조회 시 파생 `TAX` 생성을 스킵하여 기존 수동 `CASH_ADJUSTMENT`와의 이중 차감을 방지한다.

**Blocked by:** 02-etf-distribution-and-proc-tm

**Status:** ready-for-agent

- [ ] 국내 원화 배당/분배금(`fc_amt <= 0`)에서 `incm_resi_tax > 0`인 경우, 세전 금액(`trde_amt`)의 `INTEREST` 항목 직후에 원천징수세(`incm_resi_tax`)를 `type="TAX"`, `currency="KRW"`, `external_id="{trde_dt}_{trde_no}_TAX"`(원본 `ext_id` 존재 시), `memo="키움 자동저장 (배당세)"`, `parent_external_id` 메타데이터가 포함된 파생 항목으로 생성한다.
- [ ] 해외 배당(`fc_amt > 0`)에서는 파생 `TAX`를 생성하지 않고 기존 별도 `해외배당세출금` 행 처리 동작을 유지한다.
- [ ] `sync_transactions` 적재 루프에서 이미 DB에 동일 `external_id`(신규 `{YYYYMMDD}_{trde_no}` 및 레거시 `{trde_no}` 포맷 포함)의 `INTEREST`가 존재하여 스킵된 과거 국내 배당 건의 파생 `TAX`는 생성하지 않고 스킵한다.
- [ ] 신규 국내 배당/분배금(`incm_resi_tax > 0`)은 `INTEREST`와 파생 `TAX` 2건이 함께 정상 커밋되고, 재동기화 시 두 건 모두 `external_id` 중복 검사로 멱등하게 스킵된다.
- [ ] `KiwoomTransactionService.sync_transactions` 심에서 ① 신규 국내 배당·분배금 2건 분리 적재 및 멱등성 ② 기존 DB에 신규·레거시 `external_id`로 저장된 과거 국내 배당 소급 시 파생 `TAX` 스킵 ③ `incm_resi_tax == 0`인 분배금의 `TAX` 미생성 ④ 해외 배당·해외배당세 회귀 없음을 검증하는 테스트가 모두 통과하고, 전체 백엔드 순차 테스트(`uv run pytest`) 회귀가 없다.
