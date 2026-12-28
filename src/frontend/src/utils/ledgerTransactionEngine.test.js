// @vitest-environment node
import { describe, it, expect } from 'vitest';
import {
  TRANSACTION_TYPES,
  findAssetById,
  getExchangeDisplayMeta,
  isUsdToKrwExchangePair,
  createInitialDraftRow,
  createInlineEditRow,
  applyTransactionFieldChange,
  validateTransactionRow,
  serializeTransactionPayload,
  isPastTransactionDate,
  getTransactionBadgeProps,
  getTransactionDisplayInfo,
  getAllowedAssetsForType,
  isAmountOnlyType,
  TRANSACTION_TYPE_OPTIONS,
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
  it('비현금 자산으로 전환 시 EXCHANGE는 BUY로 복원하고 공용 INTEREST/TAX는 유형을 유지하며 수량·단가를 0으로 맞춘다', () => {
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

    const interestRow = { ...exchangeRow, type: 'INTEREST', price: '1', quantity: '50000', total_amount: '50000' };
    const nextFromInterest = applyTransactionFieldChange(interestRow, 'asset_id', '10', context);
    expect(nextFromInterest.type).toBe('INTEREST');
    expect(nextFromInterest.currency).toBe('KRW');
    expect(nextFromInterest.quantity).toBe('0');
    expect(nextFromInterest.price).toBe('0');
    expect(nextFromInterest.total_amount).toBe('50000');

    const taxRow = { ...exchangeRow, type: 'TAX', asset_id: 10, price: '0', quantity: '0', total_amount: '7700' };
    const nextTaxCash = applyTransactionFieldChange(taxRow, 'asset_id', '20', context);
    expect(nextTaxCash.type).toBe('TAX');
    expect(nextTaxCash.currency).toBe('KRW');
    expect(nextTaxCash.quantity).toBe('7700');
    expect(nextTaxCash.price).toBe('1');
    expect(nextTaxCash.total_amount).toBe('7700');
  });

  it('현금 자산으로 전환 시 단가를 1로 고정하고 비현금 유형(BUY)을 DEPOSIT으로 전환하며 총액을 기준으로 수량을 맞춘다', () => {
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
    expect(next.quantity).toBe('70000000');
    expect(next.total_amount).toBe('70000000');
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

  it('quantity/price/total_amount 변경 시 거래 유형과 통화에 맞게 총액 또는 금액 전용 수량을 계산한다', () => {
    const stockRow = {
      asset_id: 10,
      type: 'BUY',
      quantity: '10',
      price: '1,500',
      total_amount: '15000',
      currency: 'KRW',
    };
    const afterQty = applyTransactionFieldChange(stockRow, 'quantity', '20.5', context);
    expect(afterQty.total_amount).toBe('30750');

    // USD 매매는 소수점 2자리까지 보존
    const usStockRow = {
      asset_id: 40,
      type: 'BUY',
      quantity: '3',
      price: '19.99',
      total_amount: '0',
      currency: 'USD',
    };
    expect(applyTransactionFieldChange(usStockRow, 'price', '19.99', context).total_amount).toBe('59.97');
    expect(applyTransactionFieldChange(usStockRow, 'quantity', '2.5', { ...context }).total_amount).toBe('49.98');

    const usSellRow = { ...usStockRow, type: 'SELL', quantity: '1.5', price: '100.33' };
    expect(applyTransactionFieldChange(usSellRow, 'price', '100.33', context).total_amount).toBe('150.5');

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

    // 금액 전용 비현금 INTEREST/TAX는 총액 입력 시 quantity=0, price=0 유지
    const stockInterestRow = {
      asset_id: 10,
      type: 'INTEREST',
      quantity: '0',
      price: '0',
      total_amount: '0',
    };
    const afterDividendTotal = applyTransactionFieldChange(stockInterestRow, 'total_amount', '36100', context);
    expect(afterDividendTotal.quantity).toBe('0');
    expect(afterDividendTotal.price).toBe('0');
    expect(afterDividendTotal.total_amount).toBe('36100');

    // 금액 전용 현금 DEPOSIT/INTEREST 등은 총액 입력 시 quantity=total_amount, price=1 유지
    const cashInterestRow = {
      asset_id: 20,
      type: 'INTEREST',
      quantity: '0',
      price: '1',
      total_amount: '0',
    };
    const afterInterestTotal = applyTransactionFieldChange(cashInterestRow, 'total_amount', '12000', context);
    expect(afterInterestTotal.quantity).toBe('12000');
    expect(afterInterestTotal.price).toBe('1');
    expect(afterInterestTotal.total_amount).toBe('12000');
  });

  it('USD→KRW 환전은 도착 수량(₩) ÷ 환율로 지불 총액($, 소수점 2자리 반올림)을 계산하고 target_asset_id 변경 시에도 재계산한다', () => {
    const usdToKrwRow = {
      account_id: 1,
      asset_id: 30, // USD
      target_asset_id: 20, // KRW
      type: 'EXCHANGE',
      quantity: '135,000',
      price: '1,350',
      total_amount: '0',
      currency: 'USD',
    };

    expect(isUsdToKrwExchangePair(findAssetById(mockAssets, 30), findAssetById(mockAssets, 20))).toBe(true);
    expect(isUsdToKrwExchangePair(findAssetById(mockAssets, 20), findAssetById(mockAssets, 30))).toBe(false);
    expect(getExchangeDisplayMeta(usdToKrwRow, mockAssets)).toEqual({
      srcAsset: findAssetById(mockAssets, 30),
      targetAsset: findAssetById(mockAssets, 20),
      srcCurrency: 'USD',
      targetCurrency: 'KRW',
      operator: '÷',
      targetTicker: 'KRW',
    });
    expect(
      getExchangeDisplayMeta({ ...usdToKrwRow, asset_id: 20, target_asset_id: 30, currency: 'KRW' }, mockAssets)
    ).toEqual({
      srcAsset: findAssetById(mockAssets, 20),
      targetAsset: findAssetById(mockAssets, 30),
      srcCurrency: 'KRW',
      targetCurrency: 'USD',
      operator: '×',
      targetTicker: 'USD',
    });

    const afterQty = applyTransactionFieldChange(usdToKrwRow, 'quantity', '135000', context);
    expect(afterQty.total_amount).toBe('100');

    const afterOddQty = applyTransactionFieldChange(afterQty, 'quantity', '100000', context);
    expect(afterOddQty.total_amount).toBe('74.07');

    // 출발 통화를 KRW→USD로 전환하면 곱셈으로 즉시 재계산
    const switchedToKrwSrc = applyTransactionFieldChange(afterQty, 'asset_id', '20', context);
    expect(switchedToKrwSrc.asset_id).toBe('20');
    expect(switchedToKrwSrc.target_asset_id).toBe(30);
    expect(switchedToKrwSrc.currency).toBe('KRW');
    expect(switchedToKrwSrc.total_amount).toBe('182250000');

    // target_asset_id를 KRW로 변경해도 재계산
    const krwToUsdRow = {
      ...usdToKrwRow,
      asset_id: 20,
      target_asset_id: 30,
      quantity: '100',
      price: '1350',
      currency: 'KRW',
      total_amount: '135000',
    };
    const afterTargetChange = applyTransactionFieldChange(krwToUsdRow, 'target_asset_id', '30', context);
    expect(afterTargetChange.total_amount).toBe('135000');
    const afterSwitchToUsd = applyTransactionFieldChange(krwToUsdRow, 'asset_id', '30', context);
    expect(afterSwitchToUsd.target_asset_id).toBe(20);
    expect(afterSwitchToUsd.total_amount).toBe('0.07');
  });

  it('USD 현금 행에서 TRANSFER로 전환하거나 TRANSFER 상태에서 USD 자산을 선택하면 KRW 자산·통화로 강제 고정한다', () => {
    const usdRow = {
      account_id: 1,
      target_account_id: null,
      asset_id: 30, // USD
      type: 'DEPOSIT',
      quantity: '100',
      price: '1',
      total_amount: '100',
      currency: 'USD',
    };

    const toTransfer = applyTransactionFieldChange(usdRow, 'type', 'TRANSFER', context);
    expect(toTransfer.asset_id).toBe(20); // KRW
    expect(toTransfer.currency).toBe('KRW');
    expect(toTransfer.target_account_id).toBe(2);
    expect(toTransfer.quantity).toBe('100');
    expect(toTransfer.price).toBe('1');

    // TRANSFER 상태에서 USD 자산 선택 또는 통화 직접 변경을 시도해도 KRW 고정 유지
    const tryUsdOnTransfer = applyTransactionFieldChange(toTransfer, 'asset_id', '30', context);
    expect(tryUsdOnTransfer.asset_id).toBe(20);
    expect(tryUsdOnTransfer.currency).toBe('KRW');

    const tryUsdCurrencyOnTransfer = applyTransactionFieldChange(toTransfer, 'currency', 'USD', context);
    expect(tryUsdCurrencyOnTransfer.asset_id).toBe(20);
    expect(tryUsdCurrencyOnTransfer.currency).toBe('KRW');

    // 직접 직렬화 시에도 TRANSFER는 KRW 자산 ID 및 KRW 통화로 고정
    const serialized = serializeTransactionPayload(
      {
        account_id: '1',
        target_account_id: '2',
        asset_id: '30', // 외화 USD를 직접 넘겨도 KRW로 보정
        transaction_date: '2026-08-05',
        type: 'TRANSFER',
        total_amount: '50,000',
        currency: 'USD',
      },
      mockAssets
    );
    expect(serialized.asset_id).toBe(20);
    expect(serialized.currency).toBe('KRW');
    expect(serialized.quantity).toBe(50000);
    expect(serialized.price).toBe(1);

    // 자산 미지정 은행 계좌 모드에서는 INTEREST/TAX 폼 상태도 현금(quantity=total, price=1)으로 일관 유지
    const bankInterest = applyTransactionFieldChange(
      { account_id: 1, asset_id: 0, type: 'DEPOSIT', total_amount: '5000', quantity: '5000', price: '1', currency: 'KRW' },
      'type',
      'INTEREST',
      { accounts: mockAccounts, assets: [], treatMissingAssetAsCash: true }
    );
    expect(bankInterest.quantity).toBe('5000');
    expect(bankInterest.price).toBe('1');
  });

  it('TRANSACTION_TYPES와 TRANSACTION_TYPE_OPTIONS에서 유령 유형(DIVIDEND, FEE)이 제거되어 있다', () => {
    expect(Object.keys(TRANSACTION_TYPES)).not.toContain('DIVIDEND');
    expect(Object.keys(TRANSACTION_TYPES)).not.toContain('FEE');
    expect(Object.values(TRANSACTION_TYPES)).not.toContain('DIVIDEND');
    expect(Object.values(TRANSACTION_TYPES)).not.toContain('FEE');
    const values = TRANSACTION_TYPE_OPTIONS.map((o) => o.value);
    expect(values).not.toContain('DIVIDEND');
    expect(values).not.toContain('FEE');
    expect(TRANSACTION_TYPE_OPTIONS.find((o) => o.value === 'INTEREST')).toEqual({
      value: 'INTEREST',
      label: '배당/이자 (INTEREST)',
    });
  });

  it('isAmountOnlyType는 금액 전용 6종에만 true를 반환한다', () => {
    for (const amountOnly of ['INTEREST', 'TAX', 'DEPOSIT', 'WITHDRAW', 'TRANSFER', 'CASH_ADJUSTMENT']) {
      expect(isAmountOnlyType(amountOnly)).toBe(true);
    }
    for (const qtyPrice of ['BUY', 'SELL', 'EXCHANGE']) {
      expect(isAmountOnlyType(qtyPrice)).toBe(false);
    }
  });

  it('getAllowedAssetsForType는 거래 유형에 따라 허용 자산(TRANSFER는 KRW 전용, 나머지 현금형은 현금, 투자형은 비현금, 공용형은 전체)을 필터링한다', () => {
    for (const cashType of ['DEPOSIT', 'WITHDRAW', 'EXCHANGE', 'CASH_ADJUSTMENT']) {
      const allowed = getAllowedAssetsForType(cashType, mockAssets);
      expect(allowed.map((a) => a.id)).toEqual([20, 30]);
    }
    expect(getAllowedAssetsForType('TRANSFER', mockAssets).map((a) => a.id)).toEqual([20]);
    for (const investType of ['BUY', 'SELL']) {
      const allowed = getAllowedAssetsForType(investType, mockAssets);
      expect(allowed.map((a) => a.id)).toEqual([10, 40]);
    }
    for (const sharedType of ['INTEREST', 'TAX']) {
      expect(getAllowedAssetsForType(sharedType, mockAssets).map((a) => a.id)).toEqual([10, 20, 30, 40]);
    }
  });

  it('현금 전용 유형 선택 시 기존 자산이 비현금이면 KRW 우선 현금 자산으로 자동 전환하고 총액을 보존한다', () => {
    const stockRow = {
      account_id: 1,
      asset_id: 10, // 삼성전자 (비현금)
      type: 'BUY',
      quantity: '50',
      price: '1000',
      total_amount: '50000',
      currency: 'KRW',
    };

    for (const cashType of ['DEPOSIT', 'WITHDRAW', 'CASH_ADJUSTMENT']) {
      const next = applyTransactionFieldChange(stockRow, 'type', cashType, context);
      expect(next.asset_id).toBe(20); // KRW 우선
      expect(next.currency).toBe('KRW');
      expect(next.price).toBe('1');
      expect(next.quantity).toBe('50000');
      expect(next.total_amount).toBe('50000');
    }
  });

  it('투자 전용 유형(BUY/SELL) 선택 시 기존 자산이 현금이면 첫 번째 비현금 자산으로 자동 전환한다', () => {
    const cashRow = {
      account_id: 1,
      asset_id: 20, // KRW (현금)
      type: 'DEPOSIT',
      quantity: '10',
      price: '1',
      total_amount: '10',
      currency: 'KRW',
    };

    for (const investType of ['BUY', 'SELL']) {
      const next = applyTransactionFieldChange(cashRow, 'type', investType, context);
      expect(next.asset_id).toBe(10); // 첫 비현금 자산
      expect(next.currency).toBe('KRW');
      expect(next.total_amount).toBe('10');
    }
  });

  it('공용 유형(INTEREST, TAX) 선택 시 기존 자산(현금/비현금)을 유지하고 수량·단가 규칙을 적용한다', () => {
    const cashRow = { account_id: 1, asset_id: 20, type: 'DEPOSIT', quantity: '1000', price: '1', total_amount: '1000', currency: 'KRW' };
    for (const sharedType of ['INTEREST', 'TAX']) {
      const nextCash = applyTransactionFieldChange(cashRow, 'type', sharedType, context);
      expect(nextCash.asset_id).toBe(20);
      expect(nextCash.quantity).toBe('1000');
      expect(nextCash.price).toBe('1');
      expect(nextCash.total_amount).toBe('1000');
    }

    const stockRow = { account_id: 1, asset_id: 40, type: 'BUY', quantity: '2', price: '100', total_amount: '200', currency: 'USD' };
    for (const sharedType of ['INTEREST', 'TAX']) {
      const nextStock = applyTransactionFieldChange(stockRow, 'type', sharedType, context);
      expect(nextStock.asset_id).toBe(40);
      expect(nextStock.quantity).toBe('0');
      expect(nextStock.price).toBe('0');
      expect(nextStock.total_amount).toBe('200');
    }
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

    // 비현금 자산의 INTEREST/TAX는 레거시 quantity/price가 남아 있어도 quantity=0, price=0으로 직렬화
    for (const sharedType of ['INTEREST', 'TAX']) {
      const stockSharedPayload = serializeTransactionPayload(
        {
          account_id: '1',
          asset_id: '40', // AAPL (비현금)
          transaction_date: '2026-08-03',
          type: sharedType,
          quantity: '10',
          price: '5',
          total_amount: '123.45',
          currency: 'USD',
          memo: '배당 테스트',
        },
        mockAssets
      );
      expect(stockSharedPayload).toMatchObject({
        asset_id: 40,
        type: sharedType,
        quantity: 0,
        price: 0,
        total_amount: 123.45,
        currency: 'USD',
      });
    }

    // 현금 자산의 금액 전용 6종은 quantity=total_amount, price=1로 직렬화
    for (const cashAmountType of ['INTEREST', 'TAX', 'DEPOSIT', 'WITHDRAW', 'TRANSFER', 'CASH_ADJUSTMENT']) {
      const cashPayload = serializeTransactionPayload(
        {
          account_id: '1',
          target_account_id: cashAmountType === 'TRANSFER' ? '2' : '',
          asset_id: '20', // KRW (현금)
          transaction_date: '2026-08-04',
          type: cashAmountType,
          quantity: '0',
          price: '0',
          total_amount: '15,000',
          currency: 'KRW',
        },
        mockAssets
      );
      expect(cashPayload).toMatchObject({
        asset_id: 20,
        type: cashAmountType,
        quantity: 15000,
        price: 1,
        total_amount: 15000,
        currency: 'KRW',
      });
    }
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
    expect(getTransactionBadgeProps('INTEREST', 'mobile')).toEqual({
      label: '배당/이자',
      style: 'bg-[#EEF2FF] text-[#4F46E5]',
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
