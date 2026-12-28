// @vitest-environment node
import { describe, it, expect } from 'vitest';
import * as snapshotCalculator from './snapshotCalculator';
import {
  formatWithCommas,
  parseCommas,
  calculateExpectedBrokerageCash,
  getIncomingTransferDeposits,
  validateAccountTransferTargets,
  validateBrokerageTransactions,
  BROKERAGE_TX_TYPE_OPTIONS,
  buildBrokerageCalculatePayload,
  buildBankCalculatePayload,
  buildSnapshotPayload,
  evaluateAccountIntegrity,
  evaluateWizardIntegrity,
  validateStep1,
  validateStep2,
  validateStep3,
  validateStep4,
  validateStep5,
} from './snapshotCalculator';
import { TRANSACTION_TYPES, applyTransactionFieldChange } from './ledgerTransactionEngine';

describe('snapshotCalculator - 포맷팅 및 파싱 유틸리티', () => {
  it('천단위 쉼표 포맷팅이 올바르게 동작해야 한다', () => {
    expect(formatWithCommas(1000)).toBe('1,000');
    expect(formatWithCommas('1234567.89')).toBe('1,234,567.89');
    expect(formatWithCommas(0)).toBe('0');
    expect(formatWithCommas('')).toBe('');
    expect(formatWithCommas(null)).toBe('');
    expect(formatWithCommas(undefined)).toBe('');
    expect(formatWithCommas('invalid')).toBe('invalid');
  });

  it('쉼표가 포함된 문자열을 부동소수점 숫자로 올바르게 파싱해야 한다', () => {
    expect(parseCommas('1,000')).toBe(1000);
    expect(parseCommas('1,234,567.89')).toBe(1234567.89);
    expect(parseCommas(0)).toBe(0);
    expect(parseCommas('')).toBe(0);
    expect(parseCommas(null)).toBe(0);
    expect(parseCommas(undefined)).toBe(0);
  });
});

describe('snapshotCalculator - 순수 금융 연산', () => {
  it('유령 유형(DIVIDEND, FEE), applyBrokerageTxFieldChange 중복 래퍼 및 중계 재-export가 제거되어 있다', () => {
    expect(Object.keys(TRANSACTION_TYPES)).not.toContain('DIVIDEND');
    expect(Object.keys(TRANSACTION_TYPES)).not.toContain('FEE');
    expect(snapshotCalculator.applyBrokerageTxFieldChange).toBeUndefined();
    expect(snapshotCalculator.TRANSACTION_TYPES).toBeUndefined();
    expect(snapshotCalculator.findAssetById).toBeUndefined();
  });

  it('validateAccountTransferTargets: TRANSFER 거래의 도착 계좌 미선택 여부를 올바르게 검증한다', () => {
    expect(validateAccountTransferTargets([
      { type: 'TRANSFER', total_amount: '100,000', target_account_id: null }
    ]).isValid).toBe(false);

    expect(validateAccountTransferTargets([
      { type: 'TRANSFER', total_amount: '100,000', target_account_id: 2 }
    ]).isValid).toBe(true);

    expect(validateAccountTransferTargets([
      { type: 'DEPOSIT', total_amount: '100,000' }
    ]).isValid).toBe(true);
  });
});

describe('snapshotCalculator - calculateExpectedBrokerageCash 증권 예상 예수금 산출', () => {
  it('기초 예수금만 주어졌을 때 그대로 예상 예수금으로 반환해야 한다', () => {
    const res = calculateExpectedBrokerageCash({ baseKrw: 1000000, baseUsd: 500.5 });
    expect(res).toEqual({ expectedKrw: 1000000, expectedUsd: 500.5 });
  });

  it('인자가 비어있거나 누락되었을 때 기본값 0을 반환해야 한다', () => {
    const res = calculateExpectedBrokerageCash();
    expect(res).toEqual({ expectedKrw: 0, expectedUsd: 0 });
  });

  it('원화 거래 가산(DEPOSIT, INTEREST, CASH_ADJUSTMENT, SELL) 및 차감(WITHDRAW, TRANSFER, TAX, BUY)을 정확히 계산하고 미지원 유령 유형(DIVIDEND, FEE)은 무시한다', () => {
    const res = calculateExpectedBrokerageCash({
      baseKrw: 1000000,
      baseUsd: 0,
      newTransactions: [
        { type: 'DEPOSIT', total_amount: '200,000', currency: 'KRW' },
        { type: 'INTEREST', total_amount: '10,000', currency: 'KRW' },
        { type: 'DIVIDEND', total_amount: '30,000', currency: 'KRW' }, // 유령 유형: 무시
        { type: 'CASH_ADJUSTMENT', total_amount: '5,000', currency: 'KRW' },
        { type: 'SELL', total_amount: '500,000', currency: 'KRW' },
        { type: 'WITHDRAW', total_amount: '50,000', currency: 'KRW' },
        { type: 'TRANSFER', total_amount: '100,000', currency: 'KRW' },
        { type: 'TAX', total_amount: '1,500', currency: 'KRW' },
        { type: 'FEE', total_amount: '500', currency: 'KRW' }, // 유령 유형: 무시
        { type: 'BUY', total_amount: '300,000', currency: 'KRW' },
      ],
    });
    // 1,000,000 + 200,000 + 10,000 + 5,000 + 500,000 - 50,000 - 100,000 - 1,500 - 300,000 = 1,263,500
    expect(res.expectedKrw).toBe(1263500);
    expect(res.expectedUsd).toBe(0);
  });

  it('달러 거래 가산 및 차감을 USD 통화에만 독립적으로 합산해야 한다', () => {
    const res = calculateExpectedBrokerageCash({
      baseKrw: 500000,
      baseUsd: 1000,
      newTransactions: [
        { type: 'INTEREST', total_amount: '50.25', currency: 'USD' },
        { type: 'BUY', total_amount: 200.5, currency: 'USD' },
        { type: 'DEPOSIT', total_amount: '100,000', currency: 'KRW' },
      ],
    });
    // USD: 1000 + 50.25 - 200.50 = 849.75
    // KRW: 500000 + 100000 = 600000
    expect(res.expectedUsd).toBeCloseTo(849.75, 2);
    expect(res.expectedKrw).toBe(600000);
  });

  it('타 계좌발 연동 이체 입금(incomingTransfers)이 정확히 합산되어야 한다', () => {
    const res = calculateExpectedBrokerageCash({
      baseKrw: 100000,
      baseUsd: 50,
      newTransactions: [
        { type: 'WITHDRAW', total_amount: '20,000', currency: 'KRW' },
      ],
      incomingTransfers: [
        { type: 'DEPOSIT', total_amount: '300,000', currency: 'KRW' },
        { type: 'DEPOSIT', total_amount: '100', currency: 'USD' },
      ],
    });
    // KRW: 100000 - 20000 + 300000 = 380000
    // USD: 50 + 100 = 150
    expect(res.expectedKrw).toBe(380000);
    expect(res.expectedUsd).toBe(150);
  });

  it('EXCHANGE 환전 거래는 백엔드 LedgerEngine과 동일하게 출금 통화를 차감하고 도착 통화에 quantity를 가산해야 한다', () => {
    const res = calculateExpectedBrokerageCash({
      baseKrw: 2000000,
      baseUsd: 100,
      newTransactions: [
        {
          type: TRANSACTION_TYPES.EXCHANGE,
          currency: 'KRW',
          total_amount: 1350000,
          target_currency: 'USD',
          quantity: 1000,
        },
        {
          type: TRANSACTION_TYPES.EXCHANGE,
          asset_ticker: 'USD',
          total_amount: '100',
          target_asset: { ticker: 'KRW' },
          quantity: '135,000',
        },
      ],
    });
    // KRW: 2,000,000 - 1,350,000 + 135,000 = 785,000
    // USD: 100 + 1,000 - 100 = 1,000
    expect(res.expectedKrw).toBe(785000);
    expect(res.expectedUsd).toBe(1000);
  });
});

describe('snapshotCalculator - getIncomingTransferDeposits 이체 입금 추출', () => {
  const accounts = [
    { id: 1, name: '미래에셋증권', alias: '주식계좌' },
    { id: 2, name: 'KB국민은행', alias: '급여통장' },
    { id: 3, name: '신한은행', alias: '적금통장' },
  ];

  it('타 계좌에서 현재 계좌로 보낸 TRANSFER 거래를 DEPOSIT 목록으로 변환해야 한다', () => {
    const accountsFormData = {
      2: {
        newTransactions: [
          { type: 'TRANSFER', total_amount: '500,000', target_account_id: 1, transaction_date: '2026-08-17', memo: '예수금 충전' },
          { type: 'WITHDRAW', total_amount: '100,000', transaction_date: '2026-08-17' },
        ],
      },
      3: {
        newTransactions: [
          { type: 'TRANSFER', total_amount: '300,000', target_account_id: 1, transaction_date: '2026-08-17', memo: '' },
          { type: 'TRANSFER', total_amount: '200,000', target_account_id: 2, transaction_date: '2026-08-17' },
        ],
      },
      1: {
        newTransactions: [
          // 자기 자신 계좌의 거래
          { type: 'TRANSFER', total_amount: '50,000', target_account_id: 2, transaction_date: '2026-08-17' },
        ],
      },
    };

    const incomingFor1 = getIncomingTransferDeposits(1, accountsFormData, accounts);
    expect(incomingFor1).toHaveLength(2);
    expect(incomingFor1[0]).toMatchObject({
      source_account_id: 2,
      source_account_name: 'KB국민은행 (급여통장)',
      transaction_date: '2026-08-17',
      type: 'DEPOSIT',
      total_amount: 500000,
      currency: 'KRW',
      is_incoming_transfer: true,
    });
    expect(incomingFor1[0].date).toBeUndefined();
    expect(incomingFor1[0].amount).toBeUndefined();
    expect(incomingFor1[0].memo).toContain('이체 연동: KB국민은행 (급여통장)');
    expect(incomingFor1[0].memo).toContain('예수금 충전');

    expect(incomingFor1[1]).toMatchObject({
      source_account_id: 3,
      source_account_name: '신한은행 (적금통장)',
      transaction_date: '2026-08-17',
      type: 'DEPOSIT',
      total_amount: 300000,
      currency: 'KRW',
      is_incoming_transfer: true,
    });
  });

  it('해당 계좌로의 이체가 없으면 빈 배열을 반환해야 한다', () => {
    const accountsFormData = {
      2: {
        newTransactions: [
          { type: 'TRANSFER', total_amount: '500,000', target_account_id: 3, transaction_date: '2026-08-17' },
        ],
      },
    };
    expect(getIncomingTransferDeposits(1, accountsFormData, accounts)).toEqual([]);
  });
});

describe('snapshotCalculator - API DTO 페이로드 생성', () => {
  it('증권 정산 요청 페이로드를 표준 원장 DTO 스키마로 조립해야 한다', () => {
    const payload = buildBrokerageCalculatePayload({
      accountId: 1,
      snapshotDate: '2026-08-17',
      newTransactions: [
        { type: 'DEPOSIT', total_amount: '1,000,000', currency: 'KRW', transaction_date: '2026-08-17', memo: '월급 입금' },
        { type: 'WITHDRAW', total_amount: '100', currency: 'USD', transaction_date: '2026-08-17', memo: '해외 출금' },
      ],
      currentKrw: '2,500,000',
      currentUsd: '500',
      exchangeRate: '1350.50',
    });

    expect(payload).toEqual({
      account_id: 1,
      snapshot_date: '2026-08-17',
      new_transactions: [
        {
          account_id: 1,
          target_account_id: null,
          asset_id: 0,
          target_asset_id: null,
          transaction_date: '2026-08-17',
          type: 'DEPOSIT',
          total_amount: 1000000,
          currency: 'KRW',
          quantity: 1000000,
          price: 1,
          exchange_rate: null,
          memo: '월급 입금',
        },
        {
          account_id: 1,
          target_account_id: null,
          asset_id: 0,
          target_asset_id: null,
          transaction_date: '2026-08-17',
          type: 'WITHDRAW',
          total_amount: 100,
          currency: 'USD',
          quantity: 100,
          price: 1,
          exchange_rate: null,
          memo: '해외 출금',
        },
      ],
      current_krw: 2500000,
      current_usd: 500,
      exchange_rate: 1350.5,
    });
  });

  it('은행 정산 요청 페이로드를 표준 원장 DTO 스키마로 조립해야 한다', () => {
    const payload = buildBankCalculatePayload({
      accountId: 2,
      snapshotDate: '2026-08-17',
      newTransactions: [
        { type: 'INTEREST', total_amount: '5,000', transaction_date: '2026-08-17', memo: '예금 이자' },
      ],
    });

    expect(payload).toEqual({
      account_id: 2,
      snapshot_date: '2026-08-17',
      new_transactions: [
        {
          account_id: 2,
          target_account_id: null,
          asset_id: 0,
          target_asset_id: null,
          transaction_date: '2026-08-17',
          type: 'INTEREST',
          total_amount: 5000,
          currency: 'KRW',
          quantity: 5000,
          price: 1,
          exchange_rate: null,
          memo: '예금 이자',
        },
      ],
    });
  });

  it('증권 정산 요청 페이로드에 이체 입금(incomingTransfers)이 DEPOSIT으로 자동 합산되어야 한다', () => {
    const payload = buildBrokerageCalculatePayload({
      accountId: 1,
      snapshotDate: '2026-08-17',
      newTransactions: [
        { type: 'WITHDRAW', total_amount: '100,000', currency: 'KRW', transaction_date: '2026-08-17', memo: '출금' },
      ],
      incomingTransfers: [
        {
          source_account_id: 2,
          source_account_name: 'KB국민은행',
          type: 'DEPOSIT',
          total_amount: '500,000',
          currency: 'KRW',
          transaction_date: '2026-08-17',
          memo: '이체 연동: KB국민은행',
        },
      ],
      currentKrw: '1,500,000',
      currentUsd: '0',
      exchangeRate: '1350.0',
    });

    expect(payload.new_transactions).toHaveLength(2);
    expect(payload.new_transactions[0]).toMatchObject({
      type: 'WITHDRAW',
      total_amount: 100000,
    });
    expect(payload.new_transactions[1]).toMatchObject({
      type: 'DEPOSIT',
      total_amount: 500000,
      currency: 'KRW',
      memo: '이체 연동: KB국민은행',
    });
  });

  it('은행 정산 요청 페이로드에 이체 입금(incomingTransfers)이 DEPOSIT으로 자동 합산되어야 한다', () => {
    const payload = buildBankCalculatePayload({
      accountId: 2,
      snapshotDate: '2026-08-17',
      newTransactions: [
        { type: 'INTEREST', total_amount: '5,000', transaction_date: '2026-08-17', memo: '예금 이자' },
      ],
      incomingTransfers: [
        {
          source_account_id: 1,
          source_account_name: '미래에셋증권',
          type: 'DEPOSIT',
          total_amount: '200,000',
          currency: 'KRW',
          transaction_date: '2026-08-17',
          memo: '이체 연동: 미래에셋증권',
        },
      ],
    });

    expect(payload.new_transactions).toHaveLength(2);
    expect(payload.new_transactions[1]).toMatchObject({
      type: 'DEPOSIT',
      total_amount: 200000,
      memo: '이체 연동: 미래에셋증권',
    });
  });

  it('최종 스냅샷 통합 저장 DTO 페이로드에 TRANSFER 타입과 target_account_id가 올바르게 포함되어야 한다', () => {
    const payload = buildSnapshotPayload({
      snapshotDate: '2026-08-17',
      exchangeRate: '1350.00',
      brokerageAccountIds: [1],
      bankAccountIds: [2],
      accountsFormData: {
        1: {
          newTransactions: [],
          calcResult: { diff_krw: 0, diff_usd: 0 },
        },
        2: {
          newTransactions: [
            {
              type: 'TRANSFER',
              total_amount: '500,000',
              currency: 'KRW',
              target_account_id: 1,
              transaction_date: '2026-08-17',
              memo: '증권계좌로 이체',
            },
          ],
          totalValuation: '2,500,000',
        },
      },
    });

    expect(payload.bank_accounts[0].new_transactions).toHaveLength(1);
    expect(payload.bank_accounts[0].new_transactions[0]).toMatchObject({
      type: 'TRANSFER',
      total_amount: 500000,
      currency: 'KRW',
      target_account_id: 1,
      memo: '증권계좌로 이체',
    });
    // 도착 계좌(1)에는 백엔드가 쌍을 생성하므로 프론트에서는 중복 tx를 넣지 않음
    expect(payload.brokerage_accounts[0].new_transactions).toHaveLength(0);
  });
});

describe('snapshotCalculator - 스텝 유효성 검사', () => {
  it('Step 1 기본 정보 검증', () => {
    expect(validateStep1({ inputDate: '', exchangeRate: '1300' }).isValid).toBe(false);
    expect(validateStep1({ inputDate: '2026-08-17', exchangeRate: '' }).isValid).toBe(false);
    expect(validateStep1({ inputDate: '2026-08-17', exchangeRate: 'invalid' }).isValid).toBe(false);
    expect(validateStep1({ inputDate: '2026-08-17', exchangeRate: '1300' }).isValid).toBe(true);
  });

  it('Step 2(은행) 및 Step 4(증권) 계좌 확정 상태 검증', () => {
    const formData = {
      1: { isConfirmed: true, newTransactions: [] },
      2: { isConfirmed: false, newTransactions: [] },
    };
    // Step 2: 은행 상세 확정 검증 (selectedBankIds)
    expect(validateStep2({ currentAccIdx: 0, selectedBankIds: [1], accountsFormData: formData }).isValid).toBe(true);
    expect(validateStep2({ currentAccIdx: 0, selectedBankIds: [2], accountsFormData: formData }).isValid).toBe(false);
    // Step 4: 증권 상세 확정 검증 (selectedBrokerageIds)
    expect(validateStep4({ currentAccIdx: 0, selectedBrokerageIds: [1], accountsFormData: formData }).isValid).toBe(true);
    expect(validateStep4({ currentAccIdx: 0, selectedBrokerageIds: [2], accountsFormData: formData }).isValid).toBe(false);
  });

  it('Step 2 및 Step 4에서 TRANSFER 거래의 도착 계좌(target_account_id)가 누락되면 유효성 검사에 실패해야 한다', () => {
    const invalidFormData = {
      1: {
        isConfirmed: true,
        newTransactions: [
          { type: 'TRANSFER', total_amount: '100,000', target_account_id: null },
        ],
      },
    };
    const validFormData = {
      1: {
        isConfirmed: true,
        newTransactions: [
          { type: 'TRANSFER', total_amount: '100,000', target_account_id: 2 },
        ],
      },
    };

    const resInvalidStep2 = validateStep2({ currentAccIdx: 0, selectedBankIds: [1], accountsFormData: invalidFormData });
    expect(resInvalidStep2.isValid).toBe(false);
    expect(resInvalidStep2.message).toContain('도착 계좌');

    const resValidStep2 = validateStep2({ currentAccIdx: 0, selectedBankIds: [1], accountsFormData: validFormData });
    expect(resValidStep2.isValid).toBe(true);

    // 은행 Step 2 자기 이체(account_id === target_account_id) 차단 검증
    const selfTransferFormData = {
      1: {
        isConfirmed: true,
        newTransactions: [
          { type: 'TRANSFER', total_amount: '100,000', target_account_id: 1 },
        ],
      },
    };
    const resSelfStep2 = validateStep2({ currentAccIdx: 0, selectedBankIds: [1], accountsFormData: selfTransferFormData });
    expect(resSelfStep2.isValid).toBe(false);
    expect(resSelfStep2.message).toContain('도착 계좌');

    const resInvalidStep4 = validateStep4({ currentAccIdx: 0, selectedBrokerageIds: [1], accountsFormData: invalidFormData });
    expect(resInvalidStep4.isValid).toBe(false);
    expect(resInvalidStep4.message).toContain('도착 계좌');

    const resValidStep4 = validateStep4({ currentAccIdx: 0, selectedBrokerageIds: [1], accountsFormData: validFormData });
    expect(resValidStep4.isValid).toBe(true);
  });

  it('Step 3 최소 계좌 선택 검증', () => {
    expect(validateStep3({ selectedBrokerageIds: [], selectedBankIds: [] }).isValid).toBe(false);
    expect(validateStep3({ selectedBrokerageIds: [1], selectedBankIds: [] }).isValid).toBe(true);
    expect(validateStep3({ selectedBrokerageIds: [], selectedBankIds: [2] }).isValid).toBe(true);
  });

  it('Step 5 모든 선택 계좌 확정 검증', () => {
    const formData = {
      1: { isConfirmed: true },
      2: { isConfirmed: false },
    };
    expect(validateStep5({ selectedAccountIds: [1], accountsFormData: formData }).isValid).toBe(true);
    expect(validateStep5({ selectedAccountIds: [1, 2], accountsFormData: formData }).isValid).toBe(false);
    expect(validateStep5({ selectedAccountIds: [], accountsFormData: formData }).isValid).toBe(false);
  });
});

describe('snapshotCalculator - 정합성 경고 단일 판정 (evaluateAccountIntegrity / evaluateWizardIntegrity)', () => {
  const brokerageAcc = { id: 1, name: '미래에셋', account_type: 'BROKERAGE' };
  const bankAcc = { id: 2, name: '국민은행', alias: '생활비', account_type: 'BANK' };

  it('증권 계좌: 0.01 이하 차액은 정상, 0.01 초과 차액이나 integrity_warnings가 있으면 경고를 반환한다', () => {
    expect(evaluateAccountIntegrity(brokerageAcc, { calcResult: { diff_krw: 0.005, diff_usd: -0.01 } })).toEqual({
      hasWarning: false,
      warnings: [],
    });

    const krwWarn = evaluateAccountIntegrity(brokerageAcc, { calcResult: { diff_krw: 50000, diff_usd: 0 } });
    expect(krwWarn.hasWarning).toBe(true);
    expect(krwWarn.warnings).toHaveLength(1);
    expect(krwWarn.warnings[0]).toContain('50,000원');

    const serverWarn = evaluateAccountIntegrity(brokerageAcc, {
      calcResult: { diff_krw: 0, integrity_warnings: ['서버 경고 메시지'] },
    });
    expect(serverWarn).toEqual({ hasWarning: true, warnings: ['서버 경고 메시지'] });
  });

  it('은행 계좌: 기간 수익 또는 입력 잔액과 예상 잔액 차액이 0.01 초과이면 경고를 반환한다', () => {
    expect(
      evaluateAccountIntegrity(bankAcc, {
        totalValuation: '1,000,000',
        calcResult: { theoretical_krw: 1000000, period_profit: 0.005 },
      })
    ).toEqual({ hasWarning: false, warnings: [] });

    const bankWarn = evaluateAccountIntegrity(bankAcc, {
      totalValuation: '1,050,000',
      calcResult: { theoretical_krw: 1000000, period_profit: 10000 },
    });
    expect(bankWarn.hasWarning).toBe(true);
    expect(bankWarn.warnings).toHaveLength(2);
  });

  it('evaluateWizardIntegrity: 선택된 모든 계좌의 경고를 [계좌표시명] 접두어와 함께 집계한다', () => {
    const res = evaluateWizardIntegrity(
      [1, 2],
      [brokerageAcc, bankAcc],
      {
        1: { calcResult: { diff_krw: 1000, diff_usd: 0 } },
        2: { totalValuation: '1,000,000', calcResult: { theoretical_krw: 1000000, period_profit: 0 } },
      }
    );
    expect(res.hasStep5Warnings).toBe(true);
    expect(res.step5Warnings).toHaveLength(1);
    expect(res.step5Warnings[0]).toContain('[미래에셋]');
  });
});

describe('snapshotCalculator - 증권 전 거래 유형 도메인 계약 (안 A)', () => {
  const mockAccounts = [
    { id: 1, name: '미래에셋증권', account_type: 'BROKERAGE', is_active: true },
    { id: 2, name: 'KB국민은행', account_type: 'BANK', is_active: true },
  ];
  const mockAssets = [
    { id: 10, ticker: 'KRW', name: '원화 예수금', category: 'CASH', country: 'KR' },
    { id: 11, ticker: 'USD', name: '달러 예수금', category: 'CASH', country: 'US' },
    { id: 20, ticker: '005930', name: '삼성전자', category: 'EQUITY', country: 'KR' },
    { id: 21, ticker: 'AAPL', name: '애플', category: 'EQUITY', country: 'US' },
  ];

  it('BROKERAGE_TX_TYPE_OPTIONS는 8종(매수, 매도, 배당/이자, 세금, 입금, 출금, 이체, 환전)만 포함한다', () => {
    expect(BROKERAGE_TX_TYPE_OPTIONS.map((o) => o.value)).toEqual([
      'BUY',
      'SELL',
      'INTEREST',
      'TAX',
      'DEPOSIT',
      'WITHDRAW',
      'TRANSFER',
      'EXCHANGE',
    ]);
    expect(BROKERAGE_TX_TYPE_OPTIONS.map((o) => o.value)).not.toContain('DIVIDEND');
    expect(BROKERAGE_TX_TYPE_OPTIONS.map((o) => o.value)).not.toContain('FEE');
    expect(BROKERAGE_TX_TYPE_OPTIONS.map((o) => o.value)).not.toContain('CASH_ADJUSTMENT');
  });

  it('applyTransactionFieldChange: 위저드도 래퍼 없이 원장 엔진을 직접 사용해 허용 자산 자동 매핑 및 통화/수량·단가/환전/이체 규칙을 공유한다', () => {
    const context = { accounts: mockAccounts, assets: mockAssets };
    const base = {
      account_id: 1,
      transaction_date: '2026-08-17',
      type: 'DEPOSIT',
      asset_id: 10,
      target_asset_id: '',
      target_account_id: null,
      currency: 'KRW',
      quantity: '',
      price: '',
      total_amount: '100000',
      memo: '',
    };

    // BUY 전환 시 비현금 종목으로 자동 변경
    const buyRow = applyTransactionFieldChange(base, 'type', 'BUY', context);
    expect(buyRow.asset_id).toBe(20);
    expect(buyRow.currency).toBe('KRW');

    // 해외 주식(AAPL)으로 변경 후 USD 소수점 2자리 반올림 계산
    const usBuy = applyTransactionFieldChange(buyRow, 'asset_id', '21', context);
    expect(usBuy.currency).toBe('USD');
    const withQty = applyTransactionFieldChange(usBuy, 'quantity', '3', context);
    const withPrice = applyTransactionFieldChange(withQty, 'price', '10.125', context);
    expect(withPrice.total_amount).toBe('30.38');

    // INTEREST 전환 시 비현금 자산 유지 및 금액 전용 규칙 적용
    const divRow = applyTransactionFieldChange(withPrice, 'type', 'INTEREST', context);
    expect(String(divRow.asset_id)).toBe('21');
    const divWithAmt = applyTransactionFieldChange(divRow, 'total_amount', '25.5', context);
    expect(divWithAmt.total_amount).toBe('25.5');
    expect(divWithAmt.quantity).toBe('0');
    expect(divWithAmt.price).toBe('0');

    // EXCHANGE 전환 시 현금 출발/도착 통화 자동 매핑 및 도착수량×환율=지불총액
    const exRow = applyTransactionFieldChange(divWithAmt, 'type', 'EXCHANGE', context);
    expect(exRow.asset_id).toBe(10);
    expect(exRow.target_asset_id).toBe(11);
    const exQty = applyTransactionFieldChange(exRow, 'quantity', '100', context);
    const exRate = applyTransactionFieldChange(exQty, 'price', '1350.4', context);
    expect(exRate.total_amount).toBe('135040');

    // TRANSFER 전환 시 현금 자산 및 타 계좌 자동 선택
    const tfRow = applyTransactionFieldChange(divWithAmt, 'type', 'TRANSFER', context);
    expect(tfRow.asset_id).toBe(10);
    expect(tfRow.target_account_id).toBe(2);

    // USD 현금 거래에서 TRANSFER로 전환해도 KRW 자산·통화로 강제 초기화된다
    const usdDeposit = {
      ...base,
      type: 'DEPOSIT',
      asset_id: 11,
      currency: 'USD',
      total_amount: '100',
    };
    const usdToTransfer = applyTransactionFieldChange(usdDeposit, 'type', 'TRANSFER', context);
    expect(usdToTransfer.asset_id).toBe(10);
    expect(usdToTransfer.currency).toBe('KRW');
    expect(usdToTransfer.target_account_id).toBe(2);

    // USD -> KRW 환전은 도착수량(₩) ÷ 환율 = 지불총액($, 소수점 2자리 반올림)으로 계산한다
    const usdToKrw = applyTransactionFieldChange(
      {
        ...base,
        type: 'EXCHANGE',
        asset_id: 11,
        target_asset_id: 10,
        currency: 'USD',
        quantity: '135000',
        price: '1350',
        total_amount: '0',
      },
      'quantity',
      '135000',
      context
    );
    expect(usdToKrw.total_amount).toBe('100');

    const usdToKrwOdd = applyTransactionFieldChange(usdToKrw, 'quantity', '100000', context);
    expect(usdToKrwOdd.total_amount).toBe('74.07');
  });

  it('calculateExpectedBrokerageCash: assets 맵으로 asset_id/target_asset_id를 해석해 해외 종목 및 EXCHANGE를 정확히 반영한다', () => {
    const res = calculateExpectedBrokerageCash({
      baseKrw: 2000000,
      baseUsd: 500,
      assets: mockAssets,
      newTransactions: [
        { type: 'BUY', asset_id: 20, total_amount: '700,000' }, // KRW -700,000
        { type: 'SELL', asset_id: 21, total_amount: '200.5' }, // USD +200.5
        { type: 'INTEREST', asset_id: 21, total_amount: '15.25' }, // USD +15.25
        { type: 'TAX', asset_id: 21, total_amount: '2.25' }, // USD -2.25
        { type: 'EXCHANGE', asset_id: 10, target_asset_id: 11, quantity: '100', total_amount: '135,000' }, // KRW -135,000, USD +100
      ],
    });
    expect(res.expectedKrw).toBe(1165000);
    expect(res.expectedUsd).toBeCloseTo(813.5, 2);
  });

  it('validateBrokerageTransactions 및 validateStep4: 종목 미선택, BUY/SELL 수량·총액, EXCHANGE 도착 통화, TRANSFER 도착 계좌를 검증한다', () => {
    expect(
      validateBrokerageTransactions([{ type: 'DEPOSIT', asset_id: '', total_amount: '1000' }], mockAssets).isValid
    ).toBe(false);

    expect(
      validateBrokerageTransactions(
        [{ type: 'BUY', asset_id: 10, quantity: '1', total_amount: '1000' }],
        mockAssets
      ).isValid
    ).toBe(false);

    expect(
      validateBrokerageTransactions(
        [{ type: 'BUY', asset_id: 20, quantity: '0', total_amount: '70000' }],
        mockAssets
      ).isValid
    ).toBe(false);

    expect(
      validateBrokerageTransactions(
        [{ type: 'SELL', asset_id: 20, quantity: '2', total_amount: '0' }],
        mockAssets
      ).isValid
    ).toBe(false);

    expect(
      validateBrokerageTransactions(
        [{ type: 'EXCHANGE', asset_id: 10, target_asset_id: '', quantity: '10', total_amount: '13500' }],
        mockAssets
      ).isValid
    ).toBe(false);

    expect(
      validateBrokerageTransactions(
        [{ type: 'EXCHANGE', asset_id: 10, target_asset_id: 10, quantity: '10', total_amount: '13500' }],
        mockAssets
      ).isValid
    ).toBe(false);

    expect(
      validateBrokerageTransactions(
        [{ type: 'TRANSFER', asset_id: 10, target_account_id: 1, total_amount: '50000' }],
        mockAssets,
        1
      ).isValid
    ).toBe(false);

    const step4Invalid = validateStep4({
      currentAccIdx: 0,
      selectedBrokerageIds: [1],
      assets: mockAssets,
      accountsFormData: {
        1: {
          isConfirmed: true,
          newTransactions: [{ type: 'BUY', asset_id: 20, quantity: '', total_amount: '' }],
        },
      },
    });
    expect(step4Invalid.isValid).toBe(false);

    const validTxs = [
      { type: 'BUY', asset_id: 20, quantity: '2', price: '70000', total_amount: '140000' },
      { type: 'INTEREST', asset_id: 21, total_amount: '15.5' },
      { type: 'TAX', asset_id: 21, total_amount: '2.3' },
      { type: 'EXCHANGE', asset_id: 10, target_asset_id: 11, quantity: '100', price: '1350', total_amount: '135000' },
      { type: 'TRANSFER', asset_id: 10, target_account_id: 2, total_amount: '50000' },
    ];
    expect(validateBrokerageTransactions(validTxs, mockAssets, 1).isValid).toBe(true);
  });

  it('buildBrokerageCalculatePayload / buildSnapshotPayload: 자산·수량·단가·환율·도착통화를 정확히 직렬화한다', () => {
    const newTxs = [
      { transaction_date: '2026-08-17', type: 'BUY', asset_id: 20, currency: 'KRW', quantity: '2', price: '70,000', total_amount: '140,000', memo: '삼성매수' },
      { transaction_date: '2026-08-17', type: 'INTEREST', asset_id: 21, currency: 'USD', quantity: '99', price: '99', total_amount: '15.5', memo: '애플배당' },
      { transaction_date: '2026-08-17', type: 'TAX', asset_id: 10, currency: 'KRW', quantity: '0', price: '0', total_amount: '1,200', memo: '예수금세금' },
      { transaction_date: '2026-08-17', type: 'EXCHANGE', asset_id: 10, target_asset_id: 11, currency: 'KRW', quantity: '100', price: '1,350', total_amount: '135,000', memo: '달러환전' },
      { transaction_date: '2026-08-17', type: 'TRANSFER', asset_id: 10, target_account_id: 2, currency: 'KRW', total_amount: '50,000', memo: '은행이체' },
    ];

    const calcPayload = buildBrokerageCalculatePayload({
      accountId: 1,
      snapshotDate: '2026-08-17',
      newTransactions: newTxs,
      assets: mockAssets,
      currentKrw: '1,000,000',
      currentUsd: '100',
      exchangeRate: '1350',
    });

    expect(calcPayload.new_transactions[0]).toMatchObject({
      asset_id: 20,
      target_asset_id: null,
      type: 'BUY',
      quantity: 2,
      price: 70000,
      total_amount: 140000,
      currency: 'KRW',
      exchange_rate: null,
      memo: '삼성매수',
    });
    expect(calcPayload.new_transactions[1]).toMatchObject({
      asset_id: 21,
      type: 'INTEREST',
      quantity: 0,
      price: 0,
      total_amount: 15.5,
      currency: 'USD',
    });
    expect(calcPayload.new_transactions[2]).toMatchObject({
      asset_id: 10,
      type: 'TAX',
      quantity: 1200,
      price: 1,
      total_amount: 1200,
    });
    expect(calcPayload.new_transactions[3]).toMatchObject({
      asset_id: 10,
      target_asset_id: 11,
      type: 'EXCHANGE',
      quantity: 100,
      price: 1350,
      exchange_rate: 1350,
      total_amount: 135000,
      currency: 'KRW',
    });
    expect(calcPayload.new_transactions[4]).toMatchObject({
      asset_id: 10,
      target_account_id: 2,
      type: 'TRANSFER',
      quantity: 50000,
      price: 1,
      total_amount: 50000,
    });

    const savePayload = buildSnapshotPayload({
      snapshotDate: '2026-08-17',
      exchangeRate: '1350',
      brokerageAccountIds: [1],
      bankAccountIds: [],
      assets: mockAssets,
      accountsFormData: {
        1: { newTransactions: newTxs, calcResult: { diff_krw: 0, diff_usd: 0 } },
      },
    });
    expect(savePayload.brokerage_accounts[0].new_transactions).toEqual(calcPayload.new_transactions);
  });
});
