# 01 — 프론트엔드 거래·스냅샷 규칙 단일화 및 유령 유형 정리

**Spec:** [spec.md](../spec.md)

**What to build:** 프론트엔드 거래 행 스키마와 환전(`USD→KRW` 나눗셈)·이체(`TRANSFER` KRW 고정)·검증 규칙을 단일 거래 도메인 모듈로 통합해 거래내역 탭과 스냅샷 위저드가 동일한 규칙을 공유하게 하고, 유령 유형(`DIVIDEND`/`FEE`) 및 중복 래퍼를 제거한다.

**Blocked by:** None — can start immediately

**Status:** ready-for-agent

- [ ] 거래내역 탭과 스냅샷 위저드 모두에서 `USD→KRW` 환전 나눗셈과 `TRANSFER` KRW 고정 불변식이 단일 거래 도메인 모듈을 통해 동일하게 동작한다.
- [ ] 백엔드에 존재하지 않는 유령 거래유형(`DIVIDEND`/`FEE`) 분기와 위저드 계산 모듈의 중복 거래 규칙·필드명 변환 래퍼가 제거된다.
- [ ] 거래내역 탭 및 스냅샷 위저드 직렬화·계산 회귀 테스트와 프론트엔드 전체 테스트(`pnpm test`)가 통과한다.
