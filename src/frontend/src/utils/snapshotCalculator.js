/**
 * 스냅샷 위저드 순수 금융 연산, 포맷팅 및 DTO 조립 유틸리티 모듈
 * React나 DOM 의존성이 없는 순수 자바스크립트 함수로 구성됩니다.
 */

import { formatWithCommas, parseCommas } from './formatters';
import {
  applyTransactionFieldChange,
  getAssetCurrency,
  isCashAsset,
  isSameId,
  serializeTransactionPayload,
  validateTransactionRow,
} from './ledgerTransactionEngine';

export { formatWithCommas, parseCommas };

/**
 * 거래 내역 유형 상수 객체
 */
export const TRANSACTION_TYPES = Object.freeze({
  DEPOSIT: 'DEPOSIT',
  WITHDRAW: 'WITHDRAW',
  TRANSFER: 'TRANSFER',
  INTEREST: 'INTEREST',
  FEE: 'FEE',
  TAX: 'TAX',
  DIVIDEND: 'DIVIDEND',
  CASH_ADJUSTMENT: 'CASH_ADJUSTMENT',
  BUY: 'BUY',
  SELL: 'SELL',
  EXCHANGE: 'EXCHANGE',
});

/**
 * 증권계좌 4단계 인라인 거래 입력에서 지원하는 8종 유형 옵션 목록 (안 A 확정 순서)
 */
export const BROKERAGE_TX_TYPE_OPTIONS = Object.freeze([
  { value: 'BUY', label: '매수' },
  { value: 'SELL', label: '매도' },
  { value: 'INTEREST', label: '배당/이자' },
  { value: 'TAX', label: '세금' },
  { value: 'DEPOSIT', label: '입금' },
  { value: 'WITHDRAW', label: '출금' },
  { value: 'TRANSFER', label: '이체' },
  { value: 'EXCHANGE', label: '환전' },
]);

export const INTEGRITY_DIFF_THRESHOLD = 0.01;

export const findAssetById = (assets, assetId) => {
  if (!Array.isArray(assets) || assetId === undefined || assetId === null || assetId === '') {
    return null;
  }
  return assets.find((a) => isSameId(a.id, assetId)) || null;
};

/**
 * 증권계좌 신규 거래 행의 기본 객체를 생성합니다 (KRW 현금 자산 우선 선택).
 * @param {Array<object>} [assets=[]] - 자산 마스터 목록
 * @param {string} [inputDate=''] - 기본 거래 일자
 * @returns {object}
 */
export const createDefaultBrokerageTx = (assets = [], inputDate = '') => {
  const defaultCash =
    assets.find((a) => isCashAsset(a) && a.ticker === 'KRW') ||
    assets.find(isCashAsset) ||
    null;
  return {
    type: TRANSACTION_TYPES.DEPOSIT,
    asset_id: defaultCash ? defaultCash.id : '',
    target_asset_id: '',
    target_account_id: null,
    currency: defaultCash ? getAssetCurrency(defaultCash) : 'KRW',
    quantity: '',
    price: '',
    amount: '',
    date: inputDate,
    memo: '',
  };
};

const ASSET_REQUIRED_TYPES = [
  TRANSACTION_TYPES.BUY,
  TRANSACTION_TYPES.SELL,
  TRANSACTION_TYPES.EXCHANGE,
];

/**
 * 증권계좌 신규 거래 행의 필드 변경을 원장 거래 도메인 엔진 규칙에 따라 적용합니다.
 * - 위저드 필드명(`date`, `amount`)과 원장 엔진 필드명(`transaction_date`, `total_amount`)을 매핑합니다.
 * - `TRANSFER` 전환 시 외화 직접 이체 불가 불변식에 따라 원화(`KRW`) 자산·통화로 고정합니다.
 * - `USD → KRW` 환전(`EXCHANGE`)은 한국 고시환율 관행에 따라 `도착 수량(₩) ÷ 환율`로 지불 총액(`$`)을 산출합니다.
 *
 * @param {object} tx - 현재 위저드 거래 행
 * @param {string} field - 변경된 필드명
 * @param {any} value - 새 값
 * @param {object} [context={}] - 컨텍스트 ({ accId, accounts, assets })
 * @returns {object} 연쇄 전이 규칙이 반영된 다음 거래 행
 */
export const applyBrokerageTxFieldChange = (
  tx,
  field,
  value,
  { accId, accounts = [], assets = [] } = {}
) => {
  const engineField = field === 'amount' ? 'total_amount' : field === 'date' ? 'transaction_date' : field;
  const adapted = {
    ...tx,
    account_id: accId ?? tx.account_id ?? '',
    transaction_date: tx.date || tx.transaction_date || '',
    total_amount: tx.amount ?? tx.total_amount ?? '',
  };
  const next = applyTransactionFieldChange(adapted, engineField, value, { accounts, assets });

  if (field === 'type' && value === TRANSACTION_TYPES.TRANSFER) {
    const krwCash = assets.find((a) => isCashAsset(a) && a.ticker === 'KRW');
    if (krwCash) {
      next.asset_id = krwCash.id;
    }
    next.currency = 'KRW';
  }

  if (
    next.type === TRANSACTION_TYPES.EXCHANGE &&
    ['quantity', 'price', 'asset_id', 'target_asset_id', 'type'].includes(field)
  ) {
    const srcAsset = findAssetById(assets, next.asset_id);
    const targetAsset = findAssetById(assets, next.target_asset_id);
    const srcCurrency = srcAsset ? getAssetCurrency(srcAsset) : next.currency;
    const targetCurrency = targetAsset ? getAssetCurrency(targetAsset) : '';

    if (srcCurrency === 'USD' && targetCurrency === 'KRW') {
      const targetKrwQty = parseCommas(next.quantity);
      const rate = parseCommas(next.price);
      const paidUsd = rate > 0 ? Math.round((targetKrwQty / rate) * 100) / 100 : 0;
      next.total_amount = paidUsd.toString();
    }
  }

  return {
    ...next,
    date: next.transaction_date,
    amount: next.total_amount,
  };
};

/**
 * 신규 거래 내역 중 이체(TRANSFER)의 도착 계좌 선택 여부를 검증합니다.
 * @param {Array<object>} newTransactions
 * @returns {{ isValid: boolean, message?: string }}
 */
export const validateAccountTransferTargets = (newTransactions = []) => {
  const unassigned = (newTransactions || []).find(
    (tx) => tx.type === TRANSACTION_TYPES.TRANSFER && !tx.target_account_id
  );
  if (unassigned) {
    return { isValid: false, message: '이체(TRANSFER) 거래의 도착 계좌를 선택해주세요.' };
  }
  return { isValid: true };
};

/**
 * 증권계좌 4단계 신규 거래 목록의 필수 입력값(자산, 매매 수량·총액, 환전 도착 통화, 이체 도착 계좌)을 검증합니다.
 * @param {Array<object>} [newTransactions=[]] - 검증할 신규 거래 목록
 * @param {Array<object>} [assets=[]] - 자산 마스터 목록
 * @param {number|string|null} [accountId=null] - 출발 계좌 ID
 * @returns {{ isValid: boolean, message?: string }}
 */
export const validateBrokerageTransactions = (newTransactions = [], assets = [], accountId = null) => {
  const hasAssets = Array.isArray(assets) && assets.length > 0;

  for (let i = 0; i < (newTransactions || []).length; i += 1) {
    const tx = newTransactions[i];
    const rowLabel = `${i + 1}번째 신규 거래: `;
    const requiresAsset = hasAssets || ASSET_REQUIRED_TYPES.includes(tx.type);

    if (requiresAsset && !tx.asset_id) {
      return { isValid: false, message: `${rowLabel}종목/자산을 선택해주세요.` };
    }

    if (tx.type === TRANSACTION_TYPES.TRANSFER) {
      if (!tx.target_account_id) {
        return { isValid: false, message: '이체(TRANSFER) 거래의 도착 계좌를 선택해주세요.' };
      }
      if (accountId !== null && accountId !== undefined && isSameId(accountId, tx.target_account_id)) {
        return { isValid: false, message: `${rowLabel}출발 계좌와 다른 도착 계좌를 선택해주세요.` };
      }
      continue;
    }

    if (tx.type === TRANSACTION_TYPES.EXCHANGE) {
      if (!tx.target_asset_id || isSameId(tx.asset_id, tx.target_asset_id)) {
        return { isValid: false, message: `${rowLabel}환전 도착 통화를 출발 통화와 다르게 선택해주세요.` };
      }
      continue;
    }

    if (hasAssets && tx.asset_id) {
      const baseValidation = validateTransactionRow({
        ...tx,
        account_id: accountId ?? tx.account_id ?? 'brokerage',
      }, i);
      if (!baseValidation.isValid) {
        return { isValid: false, message: baseValidation.errorMessage };
      }
    }

    if (tx.type === TRANSACTION_TYPES.BUY || tx.type === TRANSACTION_TYPES.SELL) {
      const selectedAsset = findAssetById(assets, tx.asset_id);
      if (selectedAsset && isCashAsset(selectedAsset)) {
        return { isValid: false, message: `${rowLabel}매수/매도 거래는 비현금(주식·채권) 종목을 선택해주세요.` };
      }
      if (parseCommas(tx.quantity) <= 0) {
        return { isValid: false, message: `${rowLabel}매수/매도 수량을 0보다 크게 입력해주세요.` };
      }
      if (parseCommas(tx.amount ?? tx.total_amount) <= 0) {
        return { isValid: false, message: `${rowLabel}매수/매도 총액을 0보다 크게 입력해주세요.` };
      }
    }
  }

  return { isValid: true };
};

/**
 * 계좌의 표시용 이름을 반환합니다. 별칭이 있는 경우 '계좌명 (별칭)' 형식으로 반환합니다.
 * @param {{ name: string, alias?: string }} acc
 * @returns {string}
 */
export const getAccountDisplayName = (acc) => {
  if (!acc) return '';
  return acc.alias ? `${acc.name} (${acc.alias})` : acc.name;
};

/**
 * 기초 원장 예수금과 신규 거래, 연동 이체 입금을 통화별로 실시간 합산하여 예상 예수금을 계산합니다.
 * @param {object} [params]
 * @param {number|string} [params.baseKrw=0] - 기초 원화 원장 예수금
 * @param {number|string} [params.baseUsd=0] - 기초 달러 원장 예수금
 * @param {Array<object>} [params.newTransactions=[]] - 신규 거래 목록
 * @param {Array<object>} [params.incomingTransfers=[]] - 타 계좌발 연동 이체 입금 목록
 * @returns {{ expectedKrw: number, expectedUsd: number }}
 */
export const calculateExpectedBrokerageCash = ({
  baseKrw = 0,
  baseUsd = 0,
  newTransactions = [],
  incomingTransfers = [],
  assets = [],
} = {}) => {
  let expectedKrw = Number(parseCommas(baseKrw)) || 0;
  let expectedUsd = Number(parseCommas(baseUsd)) || 0;

  const combined = [...(newTransactions || []), ...(incomingTransfers || [])];

  combined.forEach((tx) => {
    const rawAmt = tx.amount ?? tx.total_amount ?? 0;
    const amt = typeof rawAmt === 'number' ? rawAmt : parseCommas(rawAmt);
    const srcAsset = findAssetById(assets, tx.asset_id);
    const currency = String(
      tx.asset_ticker || (srcAsset ? getAssetCurrency(srcAsset) : tx.currency || 'KRW')
    ).toUpperCase();

    if (tx.type === TRANSACTION_TYPES.EXCHANGE) {
      if (currency === 'USD') {
        expectedUsd -= amt;
      } else {
        expectedKrw -= amt;
      }
      const targetAsset = findAssetById(assets, tx.target_asset_id);
      const targetCurrency = String(
        tx.target_currency ||
          tx.target_asset_ticker ||
          tx.target_asset?.ticker ||
          (targetAsset ? getAssetCurrency(targetAsset) : '')
      ).toUpperCase();
      const rawQty = tx.quantity ?? tx.target_amount ?? 0;
      const qty = typeof rawQty === 'number' ? rawQty : parseCommas(rawQty);
      if (targetCurrency === 'USD') {
        expectedUsd += qty;
      } else if (targetCurrency === 'KRW') {
        expectedKrw += qty;
      }
      return;
    }

    let delta = 0;
    switch (tx.type) {
      case TRANSACTION_TYPES.DEPOSIT:
      case TRANSACTION_TYPES.INTEREST:
      case TRANSACTION_TYPES.DIVIDEND:
      case TRANSACTION_TYPES.CASH_ADJUSTMENT:
      case TRANSACTION_TYPES.SELL:
        delta = amt;
        break;
      case TRANSACTION_TYPES.WITHDRAW:
      case TRANSACTION_TYPES.TRANSFER:
      case TRANSACTION_TYPES.TAX:
      case TRANSACTION_TYPES.FEE:
      case TRANSACTION_TYPES.BUY:
        delta = -amt;
        break;
      default:
        delta = 0;
    }

    if (currency === 'USD') {
      expectedUsd += delta;
    } else {
      expectedKrw += delta;
    }
  });

  return {
    expectedKrw,
    expectedUsd,
  };
};

/**
 * 타 계좌에서 현재 계좌(targetAccId)로 전송된 이체(TRANSFER) 거래들을 추출하여
 * 도착 계좌에 표시/정산할 DEPOSIT 트랜잭션 목록으로 변환합니다.
 * @param {number|string} targetAccId - 대상 계좌 ID
 * @param {object} accountsFormData - 계좌별 폼 데이터 맵
 * @param {Array<object>} accounts - 전체 계좌 목록
 * @returns {Array<object>}
 */
export const getIncomingTransferDeposits = (targetAccId, accountsFormData = {}, accounts = []) => {
  if (!targetAccId || !accountsFormData) return [];

  const targetIdStr = String(targetAccId);
  const incoming = [];

  Object.entries(accountsFormData).forEach(([srcAccId, formData]) => {
    // 본인 계좌에서 입력한 거래는 제외
    if (String(srcAccId) === targetIdStr) return;

    const newTxs = formData?.newTransactions || [];
    newTxs.forEach((tx) => {
      if (tx.type === 'TRANSFER' && tx.target_account_id && String(tx.target_account_id) === targetIdStr) {
        const sourceAcc = (accounts || []).find((a) => String(a.id) === String(srcAccId));
        const sourceName = getAccountDisplayName(sourceAcc) || (sourceAcc ? sourceAcc.name : '타 계좌');
        const transferMemo = tx.memo ? `이체 연동: ${sourceName} (${tx.memo})` : `이체 연동: ${sourceName}`;

        incoming.push({
          source_account_id: Number(srcAccId),
          source_account_name: sourceName,
          transaction_date: tx.date || '',
          date: tx.date || '',
          type: 'DEPOSIT',
          amount: tx.amount,
          total_amount: parseCommas(tx.amount),
          currency: 'KRW',
          quantity: parseCommas(tx.amount),
          price: 1.0,
          memo: transferMemo,
          is_incoming_transfer: true,
        });
      }
    });
  });

  return incoming;
};

const mapWizardTransactionToPayload = (accId, tx, snapshotDate, assets = []) => {
  const numericAssetId = Number(tx.asset_id);
  if (Number.isFinite(numericAssetId) && numericAssetId > 0) {
    const selectedAsset = findAssetById(assets, numericAssetId);
    const rowForSerialize = {
      ...tx,
      account_id: accId,
      asset_id: numericAssetId,
      transaction_date: tx.date || tx.transaction_date || snapshotDate,
      total_amount: tx.amount ?? tx.total_amount ?? 0,
      currency: tx.currency || (selectedAsset ? getAssetCurrency(selectedAsset) : 'KRW'),
    };
    return serializeTransactionPayload(rowForSerialize, assets);
  }

  const mapped = {
    account_id: accId,
    asset_id: tx.asset_id || 0,
    transaction_date: tx.date || tx.transaction_date || snapshotDate,
    type: tx.type,
    total_amount: parseCommas(tx.amount ?? tx.total_amount),
    currency: tx.currency || 'KRW',
    quantity: parseCommas(tx.amount ?? tx.quantity),
    price: 1.0,
    memo: tx.memo || '',
  };
  if (tx.type === 'TRANSFER' && tx.target_account_id) {
    mapped.target_account_id = Number(tx.target_account_id);
  }
  return mapped;
};

/**
 * 증권 계좌 정산 계산용 API 요청 페이로드를 생성합니다.
 * 타 계좌발 연동 이체 입금(incomingTransfers)이 있는 경우 new_transactions에 합산합니다.
 * @param {object} params
 * @returns {object}
 */
export const buildBrokerageCalculatePayload = ({
  accountId,
  snapshotDate,
  newTransactions = [],
  incomingTransfers = [],
  assets = [],
  currentKrw = 0,
  currentUsd = 0,
  exchangeRate = 1.0,
}) => {
  const combinedTxs = [...(newTransactions || []), ...(incomingTransfers || [])];

  return {
    account_id: accountId,
    snapshot_date: snapshotDate,
    new_transactions: combinedTxs.map((tx) =>
      mapWizardTransactionToPayload(accountId, tx, snapshotDate, assets)
    ),
    current_krw: parseCommas(currentKrw),
    current_usd: parseCommas(currentUsd),
    exchange_rate: parseFloat(exchangeRate) || 1.0,
  };
};

/**
 * 은행 계좌 잔액 계산용 API 요청 페이로드를 생성합니다.
 * 타 계좌발 연동 이체 입금(incomingTransfers)이 있는 경우 new_transactions에 합산합니다.
 * @param {object} params
 * @returns {object}
 */
export const buildBankCalculatePayload = ({
  accountId,
  snapshotDate,
  newTransactions = [],
  incomingTransfers = [],
}) => {
  const combinedTxs = [...(newTransactions || []), ...(incomingTransfers || [])];

  return {
    account_id: accountId,
    snapshot_date: snapshotDate,
    new_transactions: combinedTxs.map((tx) => ({
      account_id: accountId,
      asset_id: tx.asset_id || 0,
      transaction_date: tx.date || tx.transaction_date || snapshotDate,
      type: tx.type,
      total_amount: parseCommas(tx.amount ?? tx.total_amount),
      currency: 'KRW',
      quantity: parseCommas(tx.amount ?? tx.quantity),
      price: 1.0,
      memo: tx.memo || '',
    })),
  };
};

/**
 * 최종 스냅샷 통합 저장 API 요청 DTO 페이로드를 조립합니다.
 * TRANSFER 거래의 경우 target_account_id를 포함합니다.
 * 읽기 전용 연동 이체 입금 행은 백엔드에서 쌍으로 생성하므로 포함하지 않습니다.
 * @param {object} params
 * @returns {object}
 */
export const buildSnapshotPayload = ({
  snapshotDate,
  exchangeRate,
  brokerageAccountIds = [],
  bankAccountIds = [],
  assets = [],
  accountsFormData = {},
}) => {
  return {
    snapshot_date: snapshotDate,
    exchange_rate: parseFloat(exchangeRate),
    brokerage_accounts: brokerageAccountIds.map((accId) => {
      const data = accountsFormData[accId] || { newTransactions: [] };
      return {
        account_id: accId,
        new_transactions: (data.newTransactions || []).map((tx) =>
          mapWizardTransactionToPayload(accId, tx, snapshotDate, assets)
        ),
        diff_krw: parseFloat(data.calcResult?.diff_krw || 0),
        diff_usd: parseFloat(data.calcResult?.diff_usd || 0),
      };
    }),
    bank_accounts: bankAccountIds.map((accId) => {
      const data = accountsFormData[accId] || { newTransactions: [] };
      return {
        account_id: accId,
        new_transactions: (data.newTransactions || []).map((tx) =>
          mapWizardTransactionToPayload(accId, tx, snapshotDate, assets)
        ),
        total_valuation: data.totalValuation
          ? parseCommas(data.totalValuation)
          : (data.calcResult?.theoretical_krw ?? null),
      };
    }),
  };
};

/**
 * Step 1 기본 정보 유효성 검사
 * @param {{ inputDate: string, exchangeRate: string|number }} params
 * @returns {{ isValid: boolean, message?: string }}
 */
export const validateStep1 = ({ inputDate, exchangeRate }) => {
  if (!inputDate || !inputDate.trim()) {
    return { isValid: false, message: '기준 일자를 선택해주세요.' };
  }
  if (!exchangeRate || isNaN(Number(exchangeRate)) || Number(exchangeRate) <= 0) {
    return { isValid: false, message: '올바른 환율을 입력해주세요.' };
  }
  return { isValid: true };
};

/**
 * 개별 계좌 상세 정산 확정 상태 공통 검증 헬퍼
 * @private
 * @param {{ currentAccIdx: number, accountIds: number[], accountsFormData: object, accountTypeLabel: string }} params
 * @returns {{ isValid: boolean, message?: string }}
 */
const validateAccountConfirmed = ({
  currentAccIdx,
  accountIds = [],
  accountsFormData = {},
  accountTypeLabel = '계좌',
  validateTransactions,
}) => {
  const currentAccountId = accountIds[currentAccIdx];
  if (!currentAccountId) {
    return { isValid: false, message: `선택된 ${accountTypeLabel}가 없습니다.` };
  }
  const currentData = accountsFormData[currentAccountId];

  const txValidation = validateTransactions
    ? validateTransactions(currentData?.newTransactions, currentAccountId)
    : validateAccountTransferTargets(currentData?.newTransactions);
  if (!txValidation.isValid) {
    return txValidation;
  }

  if (!currentData?.isConfirmed) {
    return { isValid: false, message: '현재 계좌의 정산 결과를 확인하고 확정 버튼을 눌러주세요.' };
  }
  return { isValid: true };
};

/**
 * Step 2 은행 계좌 정산 확정 유효성 검사
 * @param {{ currentAccIdx: number, selectedBankIds?: number[], selectedBrokerageIds?: number[], selectedAccountIds?: number[], accountsFormData: object }} params
 * @returns {{ isValid: boolean, message?: string }}
 */
export const validateStep2 = ({ currentAccIdx, selectedBankIds = [], selectedBrokerageIds = [], selectedAccountIds, accountsFormData = {} }) => {
  const accountIds = selectedAccountIds || (selectedBankIds.length > 0 ? selectedBankIds : selectedBrokerageIds);
  return validateAccountConfirmed({
    currentAccIdx,
    accountIds,
    accountsFormData,
    accountTypeLabel: '은행 계좌',
  });
};

/**
 * Step 3 계좌 선택 유효성 검사 (최소 1개 이상 계좌 선택 필요)
 * @param {{ selectedBrokerageIds?: number[], selectedBankIds?: number[] }} params
 * @returns {{ isValid: boolean, message?: string }}
 */
export const validateStep3 = ({ selectedBrokerageIds = [], selectedBankIds = [] }) => {
  if (selectedBrokerageIds.length === 0 && selectedBankIds.length === 0) {
    return { isValid: false, message: '최소 하나 이상의 계좌(증권 또는 은행)를 선택해야 합니다.' };
  }
  return { isValid: true };
};

/**
 * Step 4 증권 계좌 정산 확정 유효성 검사
 * @param {{ currentAccIdx: number, selectedBrokerageIds?: number[], selectedBankIds?: number[], selectedAccountIds?: number[], accountsFormData: object, assets?: Array<object> }} params
 * @returns {{ isValid: boolean, message?: string }}
 */
export const validateStep4 = ({ currentAccIdx, selectedBrokerageIds = [], selectedBankIds = [], selectedAccountIds, accountsFormData = {}, assets = [] }) => {
  const accountIds = selectedAccountIds || (selectedBrokerageIds.length > 0 ? selectedBrokerageIds : selectedBankIds);
  return validateAccountConfirmed({
    currentAccIdx,
    accountIds,
    accountsFormData,
    accountTypeLabel: '증권 계좌',
    validateTransactions: (txs, accId) => validateBrokerageTransactions(txs, assets, accId),
  });
};

/**
 * Step 5 최종 확정 유효성 검사 (선택된 모든 계좌가 확정되었는지 확인)
 * @param {{ selectedAccountIds: number[], accountsFormData: object }} params
 * @returns {{ isValid: boolean, message?: string }}
 */
export const validateStep5 = ({ selectedAccountIds = [], accountsFormData = {} }) => {
  if (!selectedAccountIds || selectedAccountIds.length === 0) {
    return { isValid: false, message: '선택된 계좌가 없습니다.' };
  }
  const allConfirmed = selectedAccountIds.every((id) => accountsFormData[id]?.isConfirmed);
  if (!allConfirmed) {
    return { isValid: false, message: '모든 선택된 계좌의 정산 결과가 확정되어야 합니다.' };
  }
  return { isValid: true };
};

/**
 * 단일 계좌의 정합성 경고 여부와 경고 메시지 목록을 판정합니다.
 * @param {object|null|undefined} acc - 계좌 객체
 * @param {object|null|undefined} formData - 계좌 폼 데이터
 * @returns {{ hasWarning: boolean, warnings: string[] }}
 */
export const evaluateAccountIntegrity = (acc, formData = {}) => {
  const calc = formData?.calcResult;
  if (!calc) {
    return { hasWarning: false, warnings: [] };
  }

  if (Array.isArray(calc.integrity_warnings) && calc.integrity_warnings.length > 0) {
    return { hasWarning: true, warnings: calc.integrity_warnings };
  }

  const warnings = [];
  if (acc?.account_type === 'BROKERAGE') {
    if (Math.abs(calc.diff_krw || 0) > INTEGRITY_DIFF_THRESHOLD) {
      warnings.push(`원화 차액(${Math.round(calc.diff_krw).toLocaleString()}원)이 감지되었습니다.`);
    }
    if (Math.abs(calc.diff_usd || 0) > INTEGRITY_DIFF_THRESHOLD) {
      warnings.push(`달러 차액($${calc.diff_usd})이 감지되었습니다.`);
    }
  } else {
    const theoreticalVal = calc.theoretical_krw || 0;
    const currentVal = formData?.totalValuation ? parseCommas(formData.totalValuation) : theoreticalVal;
    const valuationDiff = currentVal - theoreticalVal;
    if (Math.abs(calc.period_profit || 0) > INTEGRITY_DIFF_THRESHOLD) {
      warnings.push(
        `은행 계좌에서 기간 수익(${Math.round(calc.period_profit).toLocaleString()}원)이 발생했습니다. 이자/세금 외 입출금 누락 여부를 확인해주세요.`
      );
    }
    if (Math.abs(valuationDiff) > INTEGRITY_DIFF_THRESHOLD) {
      warnings.push(
        `시스템 예상 잔액과 입력 잔액 간 ${Math.round(Math.abs(valuationDiff)).toLocaleString()}원의 차액이 발생했습니다.`
      );
    }
  }

  return {
    hasWarning: warnings.length > 0,
    warnings,
  };
};

/**
 * 위저드 전체 선택 계좌의 정합성 경고를 집계합니다 (5단계 최종 확인용).
 * @param {Array<number>} selectedAccountIds
 * @param {Array<object>} accounts
 * @param {object} accountsFormData
 * @returns {{ hasStep5Warnings: boolean, step5Warnings: string[], accountWarnings: Record<number, { hasWarning: boolean, warnings: string[] }> }}
 */
export const evaluateWizardIntegrity = (selectedAccountIds = [], accounts = [], accountsFormData = {}) => {
  const accountWarnings = {};
  const step5Warnings = [];

  (selectedAccountIds || []).forEach((id) => {
    const acc = (accounts || []).find((a) => a.id === id);
    const data = accountsFormData?.[id] || {};
    const result = evaluateAccountIntegrity(acc, data);
    accountWarnings[id] = result;
    if (result.hasWarning) {
      const accName = getAccountDisplayName(acc);
      result.warnings.forEach((w) => {
        step5Warnings.push(accName ? `[${accName}] ${w}` : w);
      });
    }
  });

  return {
    hasStep5Warnings: step5Warnings.length > 0,
    step5Warnings,
    accountWarnings,
  };
};
