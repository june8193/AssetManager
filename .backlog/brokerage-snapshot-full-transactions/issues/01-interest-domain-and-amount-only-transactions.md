# 01 — 배당/이자(INTEREST) 공용 계약 복원 및 거래내역 금액 전용 입력 통일

**Spec:** [spec.md](../spec.md)

**What to build:** 백엔드 거래 서비스의 `INTEREST` 현금 전용 제한을 해제해 현금(이자)과 비현금(종목 배당/분배금) 자산을 모두 허용하고, **DB 관리 > 마스터관리 > 거래내역**(다중 입력·인라인 수정) 및 원장 거래 도메인 엔진에서 미지원 `DIVIDEND`를 정리하며 금액 전용 유형 6종(`INTEREST`, `TAX`, `DEPOSIT`, `WITHDRAW`, `TRANSFER`, `CASH_ADJUSTMENT`)이 수량·단가 없이 `총액` 1칸만 입력되도록 E2E로 동작하게 구현한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 백엔드 거래 생성·일괄 생성·수정 경로에서 `INTEREST` 유형에 현금 자산과 비현금(주식·채권) 자산 모두 정상 저장되고, 현금 전용 유형(`DEPOSIT`, `WITHDRAW`, `TRANSFER`, `EXCHANGE`, `CASH_ADJUSTMENT`)에 비현금 자산 전달 시 `400` 오류가 반환되며, 미지원 `DIVIDEND`·`FEE`는 `422`로 거부된다.
- [ ] 원장 거래 도메인 엔진과 **DB 관리 > 거래내역**(상단 다중 입력 및 하단 인라인 수정)에서 미지원 `DIVIDEND` 옵션이 제거되고, `INTEREST`가 `배당/이자 (INTEREST)` 공용 유형으로 현금·비현금 전체 자산을 허용하며 `BUY`/`SELL`은 비현금 자산만, 현금 전용 5종은 현금 자산만 필터링된다.
- [ ] **DB 관리 > 거래내역**(상단 다중 입력·하단 인라인 수정)에서 `BUY`, `SELL`, `EXCHANGE`만 수량·단가(환율)를 입력받고, 금액 전용 6종(`INTEREST`, `TAX`, `DEPOSIT`, `WITHDRAW`, `TRANSFER`, `CASH_ADJUSTMENT`)은 수량·단가 열에 `-`를 표시하고 `총액` 1칸만 입력받는다(원화 한글 금액 보조 표기 유지).
- [ ] 직렬화 시 비현금 자산의 `INTEREST`/`TAX`는 `quantity=0`, `price=0`, `total_amount=입력 금액`으로 전송되고(키움 자동동기화 형식 일치), 현금 자산 금액 전용 거래는 `quantity=total_amount`, `price=1`로 전송되며, USD 매매(`BUY`/`SELL`)의 수량×단가 자동 계산은 소수점 2자리까지 보존된다.
- [ ] 모바일 거래 목록 등 프론트엔드 공통 배지/필터에서도 `INTEREST` 라벨(`배당/이자`)과 일관성이 유지되고 미지원 `DIVIDEND` 의존이 정리된다.
- [ ] 사전 합의된 테스트 심(백엔드 거래 API·서비스 심, 프론트엔드 거래 도메인 엔진·거래내역 탭 심)의 단위/통합 테스트가 모두 통과한다.
