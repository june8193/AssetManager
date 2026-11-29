// @vitest-environment node
import { describe, it, expect } from 'vitest';
import {
  createInitialDraftRow,
  createInlineEditRow,
  applyTransactionFieldChange,
  validateTransactionRow,
  serializeTransactionPayload,
  isPastTransactionDate,
  getTransactionBadgeProps,
  getTransactionDisplayInfo,
  getAllowedAssetsForType,
} from './ledgerTransactionEngine';

const mockAccounts = [
  { id: 1, name: '메인 계좌', provider: '토스증권', alias: '토스' },
  { id: 2, name: '서브 계좌', provider: '키움증권', alias: '키움' },
];

const mockAssets = [
  { id: 10, ticker: '005930', name: '삼성전자', category: 'STOCK', country: 'KR' },
  { id: 20, ticker: 'KRW', name: '원화 현금', category: 'CASH', country: 'KR' },
  { id: 30, ticker: 'USD', name: '달러 현금', category: 'CASH', country: 'US' },
  { id: 40, ticker: 'AAPL', name: 'Apple', category: 'STOCK', country: 'US' },
];

describe('ledgerTransactionEngine - 초기 행 생성 및 인라인 초기화', () => {
  it('createInitialDraftRow는 기본 계좌/자산/통화/대체 대상을 초기화하고 baseRow의 날짜와 계좌를 계승한다', () => {
    const firstRow = createInitialDraftRow({
      accounts: mockAccounts,
      assets: mockAssets,
      defaultAccountId: 2,
    });

    expect(firstRow.tempId).toMatch(/^draft-/);
    expect(firstRow.account_id).toBe(2);
    expect(firstRow.target_account_id).toBe(1);
    expect(firstRow.asset_id).toBe(10);
    expect(firstRow.type).toBe('BUY');
    expect(firstRow.currency).toBe('KRW');
    expect(firstRow.price).toBe('0');
    expect(firstRow.target_asset_id).toBe(20);

    const nextRow = createInitialDraftRow({
      accounts: mockAccounts,
      assets: mockAssets,
      baseRow: { transaction_date: '2026-05-15', account_id: 1 },
    });

    expect(nextRow.transaction_date).toBe('2026-05-15');
    expect(nextRow.account_id).toBe(1);
    expect(nextRow.target_account_id).toBe(2);
  });

  it('createInlineEditRow는 이체 페어의 DEPOSIT 행을 편집할 때 WITHDRAW 행 계좌를 출발 계좌로 반전 매핑한다', () => {
    const withdrawTx = {
      id: 101,
      account_id: 1,
      asset_id: 20,
      transaction_date: '2026-05-01',
      type: 'WITHDRAW',
      quantity: 50000,
      price: 1,
      total_amount: 50000,
      currency: 'KRW',
      transfer_pair_id: 'pair-1',
    };
    const depositTx = {
      id: 102,
      account_id: 2,
      asset_id: 20,
      transaction_date: '2026-05-01',
      type: 'DEPOSIT',
      quantity: 50000,
      price: 1,
      total_amount: 50000,
      currency: 'KRW',
      transfer_pair_id: 'pair-1',
    };

    const form = createInlineEditRow(depositTx, {
      accounts: mockAccounts,
      assets: mockAssets,
      transactions: [withdrawTx, depositTx],
    });

    expect(form.type).toBe('TRANSFER');
    expect(form.account_id).toBe(1);
    expect(form.target_account_id).toBe(2);
    expect(form.total_amount).toBe('50000');
  });
});

describe('ledgerTransactionEngine - 필드 연쇄 전이 (asset_id 변경)', () => {
  it('비현금 자산으로 전환 시 EXCHANGE/TRANSFER/현금전용 유형을 BUY로 복원하고 통화를 갱신한다', () => {
    const context = { accounts: mockAccounts, assets: mockAssets };
    const exchangeRow = {
      account_id: 1,
      asset_id: 20,
      target_asset_id: 30,
      type: 'EXCHANGE',
      quantity: '100',
      price: '1350',
      total_amount: '135000',
      currency: 'KRW',
    };

    const next = applyTransactionFieldChange(exchangeRow, 'asset_id', '40', context);
    expect(next.asset_id).toBe('40');
    expect(next.type).toBe('BUY');
    expect(next.currency).toBe('USD');

    const interestRow = { ...exchangeRow, type: 'INTEREST', price: '1' };
    const nextFromInterest = applyTransactionFieldChange(interestRow, 'asset_id', '10', context);
    expect(nextFromInterest.type).toBe('BUY');
    expect(nextFromInterest.currency).toBe('KRW');
  });

  it('현금 자산으로 전환 시 단가를 1로 고정하고 비현금 유형(BUY)을 DEPOSIT으로 전환한다', () => {
    const context = { accounts: mockAccounts, assets: mockAssets };
    const stockRow = {
      account_id: 1,
      asset_id: 10,
      type: 'BUY',
      quantity: '1,000',
      price: '70000',
      total_amount: '70000000',
      currency: 'KRW',
    };

    const next = applyTransactionFieldChange(stockRow, 'asset_id', '30', context);
    expect(next.type).toBe('DEPOSIT');
    expect(next.currency).toBe('USD');
    expect(next.price).toBe('1');
    expect(next.total_amount).toBe('1000');
  });

  it('EXCHANGE 상태에서 출발 통화를 도착 통화와 동일하게 변경하면 도착 통화를 다른 현금 자산으로 교체한다', () => {
    const context = { accounts: mockAccounts, assets: mockAssets };
    const exchangeRow = {
      account_id: 1,
      asset_id: 20,
      target_asset_id: 30,
      type: 'EXCHANGE',
      quantity: '100',
      price: '1350',
      total_amount: '135000',
      currency: 'KRW',
    };

    const next = applyTransactionFieldChange(exchangeRow, 'asset_id', '30', context);
    expect(next.asset_id).toBe('30');
    expect(next.target_asset_id).toBe(20);
    expect(next.currency).toBe('USD');
  });
});

describe('ledgerTransactionEngine - 필드 연쇄 전이 (type/account/금액 변경)', () => {
  const context = { accounts: mockAccounts, assets: mockAssets };

  it('TRANSFER 선택 시 대체 계좌를 배정하고 KRW 자산·단가 1·수량=총액을 맞춘다', () => {
    const row = {
      account_id: 1,
      target_account_id: 1,
      asset_id: 10,
      type: 'BUY',
      quantity: '5',
      price: '70000',
      total_amount: '350000',
      currency: 'KRW',
    };

    const next = applyTransactionFieldChange(row, 'type', 'TRANSFER', context);
    expect(next.target_account_id).toBe(2);
    expect(next.asset_id).toBe(20); // KRW
    expect(next.price).toBe('1');
    expect(next.quantity).toBe('350000');
  });

  it('TRANSFER 상태에서 출발 계좌를 도착 계좌와 같게 변경하면 대체 도착 계좌를 배정한다', () => {
    const row = {
      account_id: 1,
      target_account_id: 2,
      asset_id: 20,
      type: 'TRANSFER',
      quantity: '100000',
      price: '1',
      total_amount: '100000',
      currency: 'KRW',
    };

    const next = applyTransactionFieldChange(row, 'account_id', '2', context);
    expect(next.target_account_id).toBe(1);
  });

  it('EXCHANGE 선택 시 비현금 출발 자산을 현금 자산으로 교정하고 도착 통화를 비중복 배정하며 총액을 계산한다', () => {
    const row = {
      account_id: 1,
      asset_id: 10, // 주식
      target_asset_id: 20, // KRW
      type: 'BUY',
      quantity: '1,000',
      price: '1,350',
      total_amount: '0',
      currency: 'KRW',
    };

    const next = applyTransactionFieldChange(row, 'type', 'EXCHANGE', context);
    expect(next.asset_id).toBe(20); // 첫 현금 자산 KRW
    expect(next.target_asset_id).toBe(30); // 비중복 USD
    expect(next.total_amount).toBe('1350000');
  });

  it('quantity/price/total_amount 변경 시 거래 유형에 맞게 총액 또는 이체 수량을 계산한다', () => {
    const stockRow = {
      asset_id: 10,
      type: 'BUY',
      quantity: '10',
      price: '1,500',
      total_amount: '15000',
    };
    const afterQty = applyTransactionFieldChange(stockRow, 'quantity', '20.5', context);
    expect(afterQty.total_amount).toBe('30750');

    const transferRow = {
      asset_id: 20,
      type: 'TRANSFER',
      quantity: '0',
      price: '1',
      total_amount: '0',
    };
    const afterTotal = applyTransactionFieldChange(transferRow, 'total_amount', '50000', context);
    expect(afterTotal.quantity).toBe('50000');
    expect(afterTotal.price).toBe('1');
  });

  it('getAllowedAssetsForType는 거래 유형에 따라 허용 자산(현금/비현금/전체)을 필터링한다', () => {
    for (const cashType of ['DEPOSIT', 'WITHDRAW', 'TRANSFER', 'EXCHANGE', 'INTEREST', 'CASH_ADJUSTMENT']) {
      const allowed = getAllowedAssetsForType(cashType, mockAssets);
      expect(allowed.map((a) => a.id)).toEqual([20, 30]);
    }
    for (const investType of ['BUY', 'SELL', 'DIVIDEND']) {
      const allowed = getAllowedAssetsForType(investType, mockAssets);
      expect(allowed.map((a) => a.id)).toEqual([10, 40]);
    }
    expect(getAllowedAssetsForType('TAX', mockAssets).map((a) => a.id)).toEqual([10, 20, 30, 40]);
  });

  it('현금 전용 유형 선택 시 기존 자산이 비현금이면 KRW 우선 현금 자산으로 자동 전환한다', () => {
    const stockRow = {
      account_id: 1,
      asset_id: 10, // 삼성전자 (비현금)
      type: 'BUY',
      quantity: '50000',
      price: '70000',
      total_amount: '3500000000',
      currency: 'KRW',
    };

    for (const cashType of ['DEPOSIT', 'WITHDRAW', 'INTEREST', 'CASH_ADJUSTMENT']) {
      const next = applyTransactionFieldChange(stockRow, 'type', cashType, context);
      expect(next.asset_id).toBe(20); // KRW 우선
      expect(next.currency).toBe('KRW');
      expect(next.price).toBe('1');
      expect(next.total_amount).toBe('50000');
    }
  });

  it('투자 전용 유형(BUY/SELL/DIVIDEND) 선택 시 기존 자산이 현금이면 첫 번째 비현금 자산으로 자동 전환한다', () => {
    const cashRow = {
      account_id: 1,
      asset_id: 20, // KRW (현금)
      type: 'DEPOSIT',
      quantity: '10',
      price: '1',
      total_amount: '10',
      currency: 'KRW',
    };

    for (const investType of ['BUY', 'SELL', 'DIVIDEND']) {
      const next = applyTransactionFieldChange(cashRow, 'type', investType, context);
      expect(next.asset_id).toBe(10); // 첫 비현금 자산
      expect(next.currency).toBe('KRW');
      expect(next.total_amount).toBe('10');
    }
  });

  it('공통 유형(TAX) 선택 시 기존 자산(현금/비현금)을 유지한다', () => {
    const cashRow = { account_id: 1, asset_id: 20, type: 'DEPOSIT', quantity: '1000', price: '1', total_amount: '1000', currency: 'KRW' };
    expect(applyTransactionFieldChange(cashRow, 'type', 'TAX', context).asset_id).toBe(20);

    const stockRow = { account_id: 1, asset_id: 40, type: 'BUY', quantity: '2', price: '100', total_amount: '200', currency: 'USD' };
    expect(applyTransactionFieldChange(stockRow, 'type', 'TAX', context).asset_id).toBe(40);
  });
});

describe('ledgerTransactionEngine - 유효성 검증·직렬화·과거 스냅샷 판별', () => {
  it('validateTransactionRow는 계좌·자산 누락 및 TRANSFER/EXCHANGE 중복 대상을 검출한다', () => {
    expect(validateTransactionRow({ account_id: '', asset_id: 10 }, 0)).toEqual({
      isValid: false,
      errorMessage: '1번째 행의 계좌를 선택해주세요.',
    });

    expect(
      validateTransactionRow({ account_id: 1, asset_id: 20, type: 'TRANSFER', target_account_id: 1 })
    ).toEqual({
      isValid: false,
      errorMessage: '도착 계좌를 올바르게 선택해주세요.',
    });

    expect(
      validateTransactionRow({ account_id: 1, asset_id: 20, type: 'EXCHANGE', target_asset_id: 20 }, 1)
    ).toEqual({
      isValid: false,
      errorMessage: '2번째 행의 도착 통화를 올바르게 선택해주세요.',
    });

    expect(
      validateTransactionRow({ account_id: 1, asset_id: 10, type: 'BUY' }, 0)
    ).toEqual({
      isValid: true,
      errorMessage: null,
    });
  });

  it('serializeTransactionPayload는 쉼표 포함 숫자를 parseCommas로 파싱하고 유형별 필드를 정확히 직렬화한다', () => {
    const exchangePayload = serializeTransactionPayload({
      account_id: '1',
      asset_id: '20',
      target_asset_id: '30',
      transaction_date: '2026-08-01',
      type: 'EXCHANGE',
      quantity: '1,000',
      price: '1,350.5',
      total_amount: '1,350,500',
      currency: 'KRW',
      memo: '  환전 테스트  ',
    });

    expect(exchangePayload).toEqual({
      account_id: 1,
      target_account_id: null,
      asset_id: 20,
      target_asset_id: 30,
      transaction_date: '2026-08-01',
      type: 'EXCHANGE',
      quantity: 1000,
      price: 1350.5,
      total_amount: 1350500,
      currency: 'KRW',
      exchange_rate: 1350.5,
      memo: '환전 테스트',
    });

    const transferPayload = serializeTransactionPayload({
      account_id: '1',
      target_account_id: '2',
      asset_id: '20',
      transaction_date: '2026-08-02',
      type: 'TRANSFER',
      quantity: '0',
      price: '0',
      total_amount: '50,000',
      currency: 'KRW',
      memo: '   ',
    });

    expect(transferPayload).toEqual({
      account_id: 1,
      target_account_id: 2,
      asset_id: 20,
      target_asset_id: null,
      transaction_date: '2026-08-02',
      type: 'TRANSFER',
      quantity: 50000,
      price: 1,
      total_amount: 50000,
      currency: 'KRW',
      exchange_rate: null,
      memo: null,
    });
  });

  it('isPastTransactionDate는 기준일 이전 또는 당일 거래만 과거 거래로 판별한다', () => {
    expect(isPastTransactionDate('2026-07-31', '2026-08-01')).toBe(true);
    expect(isPastTransactionDate('2026-08-01', '2026-08-01')).toBe(true);
    expect(isPastTransactionDate('2026-08-02', '2026-08-01')).toBe(false);
    expect(isPastTransactionDate('2026-08-01', null)).toBe(false);
  });
});

describe('ledgerTransactionEngine - 거래 배지 및 표시 메타데이터', () => {
  it('getTransactionBadgeProps는 데스크톱과 모바일 변형에 맞는 라벨과 스타일을 반환한다', () => {
    expect(getTransactionBadgeProps('EXCHANGE', 'desktop')).toEqual({
      label: '환전',
      style: 'bg-emerald-100 text-emerald-800 border border-emerald-200',
    });
    expect(getTransactionBadgeProps('INTEREST', 'desktop').style).toContain('bg-emerald-50 text-emerald-600');
    expect(getTransactionBadgeProps('TAX', 'desktop').style).toContain('bg-red-50 text-red-600');

    expect(getTransactionBadgeProps('BUY', 'mobile')).toEqual({
      label: '매수',
      style: 'bg-[#FFF0F1] text-[#F04452]',
    });
    expect(getTransactionBadgeProps('UNKNOWN', 'mobile')).toEqual({
      label: 'UNKNOWN',
      style: 'bg-[#F2F4F6] text-[#6B7684]',
    });
  });

  it('getTransactionDisplayInfo는 환전 표시 문자열과 이체 상대 계좌 정보를 일관되게 계산한다', () => {
    const exchangeTx = {
      id: 1,
      account_id: 1,
      asset_id: 20,
      target_asset_id: 30,
      type: 'EXCHANGE',
      quantity: 1000,
      price: 1350,
      total_amount: 1350000,
      currency: 'KRW',
    };

    const exchangeDisplay = getTransactionDisplayInfo(exchangeTx, {
      accounts: mockAccounts,
      assets: mockAssets,
    });

    expect(exchangeDisplay.isExchangeTx).toBe(true);
    expect(exchangeDisplay.tickerDisplay).toBe('KRW ➔ USD');
    expect(exchangeDisplay.nameDisplay).toBe('원화 현금 ➔ 달러 현금');

    const withdrawTx = {
      id: 2,
      account_id: 1,
      asset_id: 20,
      type: 'WITHDRAW',
      transfer_pair_id: 'pair-9',
    };
    const depositTx = {
      id: 3,
      account_id: 2,
      asset_id: 20,
      type: 'DEPOSIT',
      transfer_pair_id: 'pair-9',
    };

    const transferDisplay = getTransactionDisplayInfo(withdrawTx, {
      accounts: mockAccounts,
      assets: mockAssets,
      transactions: [withdrawTx, depositTx],
    });

    expect(transferDisplay.isTransferTx).toBe(true);
    expect(transferDisplay.transferCounterpart).toEqual({
      arrow: '➔',
      accountName: '서브 계좌',
    });
  });
});
