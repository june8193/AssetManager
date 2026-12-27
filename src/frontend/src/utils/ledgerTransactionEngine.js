/**
 * 원장 거래 행 전이·검증·직렬화·표시 메타데이터 순수 도메인 모듈
 * 다중 입력 시트, 인라인 편집, 모바일 거래 목록이 동일한 규칙을 공유합니다.
 */
import { parseCommas } from './formatters';

/**
 * 현금 자산에만 허용되는 전용 거래 유형 목록(5종)입니다.
 */
export const CASH_ONLY_TYPES = [
  'DEPOSIT',
  'WITHDRAW',
  'TRANSFER',
  'EXCHANGE',
  'CASH_ADJUSTMENT',
];

/**
 * 수량·단가 없이 총액(금액) 1칸만 입력받는 거래 유형 목록(6종)입니다.
 */
export const AMOUNT_ONLY_TYPES = [
  'INTEREST',
  'TAX',
  'DEPOSIT',
  'WITHDRAW',
  'TRANSFER',
  'CASH_ADJUSTMENT',
];

/**
 * 현금 자산에서 선택 가능한 거래 유형 목록(현금 전용 5종 + 공용 2종)입니다.
 */
export const CASH_TRANSACTION_TYPES = [...CASH_ONLY_TYPES, 'INTEREST', 'TAX'];

/**
 * 비현금(투자) 자산에만 허용되는 전용 거래 유형 목록(2종)입니다.
 */
export const INVESTMENT_ONLY_TYPES = ['BUY', 'SELL'];

/**
 * 거래 유형이 금액 전용(수량·단가 비활성화, 총액 단독 입력) 유형인지 판별합니다.
 *
 * @param {string} type - 거래 유형
 * @returns {boolean} 금액 전용 거래 유형 여부
 */
export const isAmountOnlyType = (type) => AMOUNT_ONLY_TYPES.includes(type);

/**
 * 거래 유형 드롭다운 선택 옵션 목록입니다.
 */
export const TRANSACTION_TYPE_OPTIONS = [
  { value: 'BUY', label: '매수 (BUY)' },
  { value: 'SELL', label: '매도 (SELL)' },
  { value: 'DEPOSIT', label: '입금 (DEPOSIT)' },
  { value: 'WITHDRAW', label: '출금 (WITHDRAW)' },
  { value: 'TRANSFER', label: '이체 (TRANSFER)' },
  { value: 'EXCHANGE', label: '환전 (EXCHANGE)' },
  { value: 'INTEREST', label: '배당/이자 (INTEREST)' },
  { value: 'TAX', label: '세금 (TAX)' },
  { value: 'CASH_ADJUSTMENT', label: '현금 보정 (CASH_ADJUSTMENT)' },
];

/**
 * 두 엔티티 ID(문자열/숫자)가 동일한지 비교합니다.
 *
 * @param {string|number} id1 - 첫 번째 ID
 * @param {string|number} id2 - 두 번째 ID
 * @returns {boolean} ID 동일 여부
 */
export const isSameId = (id1, id2) => {
  if (id1 === undefined || id1 === null || id2 === undefined || id2 === null) return false;
  return String(id1) === String(id2);
};

/**
 * 목록에서 특정 ID를 제외한 첫 번째 대체 항목을 반환합니다.
 *
 * @param {Array} list - 검색할 목록
 * @param {string|number} excludeId - 제외할 ID
 * @returns {Object|null} 대체 항목 객체
 */
export const findAlternative = (list, excludeId) => {
  if (!Array.isArray(list) || list.length === 0) return null;
  return list.find((item) => !isSameId(item.id, excludeId)) || null;
};

/**
 * 현금(CASH) 카테고리 자산인지 판단합니다.
 *
 * @param {Object|null} asset - 자산 객체
 * @returns {boolean} 현금 자산 여부
 */
export const isCashAsset = (asset) => {
  if (!asset) return false;
  if (asset.category) {
    return asset.category === 'CASH';
  }
  return asset.ticker === 'USD' || asset.ticker === 'KRW';
};

/**
 * 거래 유형에 따라 선택 가능한 자산 목록을 필터링합니다.
 * 현금 전용 유형은 현금 자산만, 투자 전용 유형은 비현금 자산만, 공통 유형(INTEREST, TAX 등)은 전체 자산을 반환합니다.
 *
 * @param {string} type - 거래 유형
 * @param {Array} [assets=[]] - 전체 자산 목록
 * @returns {Array} 허용된 자산 목록
 */
export const getAllowedAssetsForType = (type, assets = []) => {
  if (!Array.isArray(assets)) return [];
  if (CASH_ONLY_TYPES.includes(type)) {
    return assets.filter(isCashAsset);
  }
  if (INVESTMENT_ONLY_TYPES.includes(type)) {
    return assets.filter((asset) => !isCashAsset(asset));
  }
  return assets;
};

const findPreferredCashAsset = (assets = []) =>
  assets.find((a) => isCashAsset(a) && a.ticker === 'KRW') ||
  assets.find(isCashAsset) ||
  null;

const findFirstNonCashAsset = (assets = []) =>
  assets.find((a) => !isCashAsset(a)) || null;

/**
 * 자산의 기본 통화를 결정합니다.
 *
 * @param {Object|null} asset - 자산 객체
 * @returns {string} 통화 코드 ('USD' 또는 'KRW')
 */
export const getAssetCurrency = (asset) => {
  if (!asset) return 'KRW';
  if (asset.ticker === 'USD' || asset.country === 'US') {
    return 'USD';
  }
  return 'KRW';
};

/**
 * 계좌 객체를 선택 옵션 표시용 텍스트로 변환합니다.
 *
 * @param {Object|null} acc - 계좌 객체
 * @returns {string} 포맷팅된 계좌 라벨
 */
export const formatAccountOptionText = (acc) => {
  if (!acc) return '';
  return `${acc.provider} / ${acc.name}${acc.alias ? ` / ${acc.alias}` : ''}`;
};

let draftIdCounter = 1;

/**
 * 신규 다중 입력 행의 고유 식별자(tempId)를 생성합니다.
 *
 * @returns {string} 고유 임시 ID 문자열
 */
const generateDraftId = () => `draft-${Date.now()}-${draftIdCounter++}`;

/**
 * 신규 다중 입력 시트의 기본 행 객체를 생성합니다.
 *
 * @param {Object} params - 초기화 파라미터
 * @param {Array} params.accounts - 전체 계좌 목록
 * @param {Array} params.assets - 전체 자산 목록
 * @param {Object|null} [params.baseRow=null] - 날짜와 계좌를 계승할 기준 행
 * @param {string|number} [params.defaultAccountId=''] - 기본 계좌 ID
 * @returns {Object} 초기화된 다중 입력 행 객체
 */
export const createInitialDraftRow = ({
  accounts = [],
  assets = [],
  baseRow = null,
  defaultAccountId = '',
} = {}) => {
  let accId = defaultAccountId;
  if (!accId && baseRow?.account_id) {
    accId = baseRow.account_id;
  }
  if (!accId && accounts.length > 0) {
    accId = accounts[0].id;
  }

  const date = baseRow?.transaction_date || new Date().toISOString().split('T')[0];

  const assetId = assets.length > 0 ? assets[0].id : '';
  const selectedAsset = assets.find((a) => isSameId(a.id, assetId)) || null;
  const currency = getAssetCurrency(selectedAsset);

  let type = 'BUY';
  let price = '0';
  if (isCashAsset(selectedAsset)) {
    type = 'DEPOSIT';
    price = '1';
  }

  let targetAccId = '';
  if (accounts.length > 1) {
    targetAccId = findAlternative(accounts, accId)?.id || '';
  }

  let targetAssetId = '';
  if (assets.length > 0) {
    const cashAssets = assets.filter(isCashAsset);
    const altTarget =
      findAlternative(cashAssets, assetId) ||
      (cashAssets.length > 0 ? cashAssets[0] : assets[1] || assets[0]);
    targetAssetId = altTarget ? altTarget.id : '';
  }

  return {
    tempId: generateDraftId(),
    transaction_date: date,
    account_id: accId,
    target_account_id: targetAccId,
    asset_id: assetId,
    target_asset_id: targetAssetId,
    type,
    quantity: '0',
    price,
    total_amount: '0',
    currency,
    memo: '',
  };
};

/**
 * 기존 거래 내역 객체를 인라인 편집 폼 상태로 변환합니다.
 * 이체(TRANSFER) 페어의 DEPOSIT 행인 경우 WITHDRAW 계좌를 출발 계좌로 반전 매핑합니다.
 *
 * @param {Object} tx - 수정 대상 거래 객체
 * @param {Object} params - 컨텍스트 데이터
 * @param {Array} [params.accounts=[]] - 전체 계좌 목록
 * @param {Array} [params.assets=[]] - 전체 자산 목록
 * @param {Array} [params.transactions=[]] - 전체 거래 내역 목록
 * @returns {Object} 초기화된 인라인 편집 폼 상태 객체
 */
export const createInlineEditRow = (
  tx,
  { accounts = [], assets = [], transactions = [] } = {}
) => {
  let editType = tx.type;
  let editAccountId = tx.account_id;
  let editTargetAccountId = '';
  const editAssetId = tx.asset_id;
  let editTargetAssetId = tx.target_asset_id || '';

  if (tx.transfer_pair_id) {
    const pairTx = transactions.find(
      (t) => isSameId(t.transfer_pair_id, tx.transfer_pair_id) && !isSameId(t.id, tx.id)
    );
    if (tx.type === 'DEPOSIT' && pairTx) {
      editAccountId = pairTx.account_id;
      editTargetAccountId = tx.account_id;
    } else {
      editAccountId = tx.account_id;
      editTargetAccountId = pairTx
        ? pairTx.account_id
        : findAlternative(accounts, tx.account_id)?.id || '';
    }
    editType = 'TRANSFER';
  } else if (tx.type === 'TRANSFER') {
    editAccountId = tx.account_id;
    editTargetAccountId =
      tx.target_account_id || findAlternative(accounts, tx.account_id)?.id || '';
    editType = 'TRANSFER';
  } else if (tx.type === 'EXCHANGE') {
    editType = 'EXCHANGE';
    const cashAssets = assets.filter(isCashAsset);
    editTargetAssetId =
      tx.target_asset_id || findAlternative(cashAssets, tx.asset_id)?.id || '';
  }

  return {
    account_id: editAccountId,
    target_account_id: editTargetAccountId,
    asset_id: editAssetId,
    target_asset_id: editTargetAssetId,
    transaction_date: tx.transaction_date,
    type: editType,
    quantity: (tx.quantity ?? 0).toString(),
    price: (tx.price ?? 0).toString(),
    total_amount: (tx.total_amount ?? 0).toString(),
    currency: tx.currency,
    exchange_rate: tx.exchange_rate !== undefined ? tx.exchange_rate : null,
    memo: tx.memo || '',
  };
};

/**
 * 통화에 따라 총액 반올림 자릿수를 적용합니다 (USD: 소수점 2자리, 그 외: 정수).
 *
 * @param {number} amount - 계산된 원시 금액
 * @param {string} currency - 통화 코드
 * @returns {number} 반올림된 금액
 */
const roundByCurrency = (amount, currency) => {
  if (currency !== 'USD') return Math.round(amount);
  const scaled = Number((amount * 100).toPrecision(12));
  return Math.round(scaled) / 100;
};

/**
 * 금액 전용 거래의 현금/비현금 여부에 따른 수량·단가 쌍을 반환합니다.
 * 현금 자산은 (total, 1), 비현금 자산(배당/세금)은 (0, 0)입니다.
 *
 * @param {boolean} isCash - 현금 자산 여부
 * @param {number|string} total - 총액 값
 * @returns {{ quantity: number|string, price: number|string }} 결정된 수량·단가
 */
const resolveAmountOnlyQuantityPrice = (isCash, total) =>
  isCash ? { quantity: total, price: 1 } : { quantity: 0, price: 0 };

const applyAmountOnlyRule = (row, asset, { normalizeTotal = true } = {}) => {
  const total = normalizeTotal ? parseCommas(row.total_amount).toString() : row.total_amount;
  const { quantity, price } = resolveAmountOnlyQuantityPrice(isCashAsset(asset), total);
  row.total_amount = total;
  row.quantity = String(quantity);
  row.price = String(price);
};

const applyQuantityTimesPriceRule = (row, asset) => {
  const q = parseCommas(row.quantity);
  const p = parseCommas(row.price);
  const currency = row.currency || getAssetCurrency(asset);
  row.total_amount = roundByCurrency(q * p, currency).toString();
};

/**
 * 거래 행의 단일 필드 변경에 따른 연쇄 상태 전이를 순수 함수로 계산합니다.
 * 다중 입력 시트와 인라인 행 편집이 동일한 규칙을 사용합니다.
 *
 * @param {Object} row - 현재 거래 행 상태
 * @param {string} name - 변경된 필드 이름
 * @param {string} value - 새 입력값
 * @param {Object} [context={}] - 컨텍스트 목록
 * @param {Array} [context.accounts=[]] - 전체 계좌 목록
 * @param {Array} [context.assets=[]] - 전체 자산 목록
 * @returns {Object} 연쇄 규칙이 반영된 다음 거래 행 상태
 */
export const applyTransactionFieldChange = (
  row,
  name,
  value,
  { accounts = [], assets = [] } = {}
) => {
  const next = { ...row, [name]: value };

  if (name === 'asset_id') {
    const selected = assets.find((a) => isSameId(a.id, value));
    if (selected) {
      next.currency = getAssetCurrency(selected);
      if (isCashAsset(selected)) {
        if (!CASH_TRANSACTION_TYPES.includes(next.type)) {
          next.type = 'DEPOSIT';
        }
      } else if (CASH_ONLY_TYPES.includes(next.type)) {
        next.type = 'BUY';
      }
      if (isAmountOnlyType(next.type)) {
        applyAmountOnlyRule(next, selected);
      }
    }

    if (next.type === 'EXCHANGE') {
      const cashAssets = assets.filter(isCashAsset);
      if (next.target_asset_id && isSameId(next.target_asset_id, value)) {
        next.target_asset_id = findAlternative(cashAssets, value)?.id || '';
      }
    }
  }

  if (name === 'type') {
    let selected = assets.find((a) => isSameId(a.id, next.asset_id)) || null;

    if (CASH_ONLY_TYPES.includes(value)) {
      if (!selected || !isCashAsset(selected)) {
        const fallbackCash = findPreferredCashAsset(assets);
        if (fallbackCash) {
          next.asset_id = fallbackCash.id;
          next.currency = getAssetCurrency(fallbackCash);
          selected = fallbackCash;
        }
      }

      if (value === 'TRANSFER') {
        if (!next.target_account_id || isSameId(next.target_account_id, next.account_id)) {
          next.target_account_id = findAlternative(accounts, next.account_id)?.id || '';
        }
      } else if (value === 'EXCHANGE') {
        const cashAssets = assets.filter(isCashAsset);
        if (!next.target_asset_id || isSameId(next.target_asset_id, next.asset_id)) {
          next.target_asset_id = findAlternative(cashAssets, next.asset_id)?.id || '';
        }
      }
    } else if (INVESTMENT_ONLY_TYPES.includes(value)) {
      if (!selected || isCashAsset(selected)) {
        const fallbackNonCash = findFirstNonCashAsset(assets);
        if (fallbackNonCash) {
          next.asset_id = fallbackNonCash.id;
          next.currency = getAssetCurrency(fallbackNonCash);
          selected = fallbackNonCash;
        }
      }
    }

    if (isAmountOnlyType(value)) {
      applyAmountOnlyRule(next, selected);
    } else {
      applyQuantityTimesPriceRule(next, selected);
    }
  }

  if (name === 'account_id' && next.type === 'TRANSFER') {
    if (isSameId(value, next.target_account_id)) {
      next.target_account_id = findAlternative(accounts, value)?.id || '';
    }
  }

  if ((name === 'quantity' || name === 'price') && !isAmountOnlyType(next.type)) {
    const selected = assets.find((a) => isSameId(a.id, next.asset_id)) || null;
    applyQuantityTimesPriceRule(next, selected);
  }

  if (name === 'total_amount' && isAmountOnlyType(next.type)) {
    const selected = assets.find((a) => isSameId(a.id, next.asset_id)) || null;
    applyAmountOnlyRule(next, selected, { normalizeTotal: false });
  }

  return next;
};

/**
 * 거래 일자가 최신 스냅샷 기준일 이전(또는 당일)인지 판별합니다.
 *
 * @param {string|null|undefined} targetDate - 대상 거래 일자 (YYYY-MM-DD)
 * @param {string|null|undefined} snapshotDate - 최신 스냅샷 일자 (YYYY-MM-DD)
 * @returns {boolean} 과거 스냅샷 영향 거래 여부
 */
export const isPastTransactionDate = (targetDate, snapshotDate) => {
  if (!targetDate || !snapshotDate) return false;
  return targetDate <= snapshotDate;
};

/**
 * 거래 행의 필수 값 및 이체/환전 대상 비중복 여부를 검증합니다.
 *
 * @param {Object} row - 검증할 거래 행 객체
 * @param {number|null} [rowIndex=null] - 다중 시트 행 인덱스 (지정 시 행 번호 접두어 포함)
 * @returns {{ isValid: boolean, errorMessage: string|null }} 검증 결과
 */
export const validateTransactionRow = (row, rowIndex = null) => {
  const prefix = typeof rowIndex === 'number' ? `${rowIndex + 1}번째 행의 ` : '';

  if (!row.account_id) {
    return { isValid: false, errorMessage: `${prefix}계좌를 선택해주세요.` };
  }
  if (!row.asset_id) {
    return { isValid: false, errorMessage: `${prefix}자산을 선택해주세요.` };
  }
  if (row.type === 'TRANSFER') {
    if (!row.target_account_id || isSameId(row.account_id, row.target_account_id)) {
      return { isValid: false, errorMessage: `${prefix}도착 계좌를 올바르게 선택해주세요.` };
    }
  }
  if (row.type === 'EXCHANGE') {
    if (!row.target_asset_id || isSameId(row.asset_id, row.target_asset_id)) {
      return { isValid: false, errorMessage: `${prefix}도착 통화를 올바르게 선택해주세요.` };
    }
  }

  return { isValid: true, errorMessage: null };
};

/**
 * 거래 행 상태를 백엔드 API DTO 페이로드로 직렬화합니다.
 * - 비현금 자산의 INTEREST/TAX: quantity=0, price=0, total_amount=입력 금액
 * - 현금 자산의 금액 전용 거래(6종): quantity=total_amount, price=1
 * - BUY/SELL/EXCHANGE: 입력된 quantity, price 유지
 *
 * @param {Object} row - 직렬화할 거래 행 상태
 * @param {Array} [assets=[]] - 현금/비현금 판별을 위한 자산 마스터 목록
 * @returns {Object} API 전송용 거래 DTO 객체
 */
export const serializeTransactionPayload = (row, assets = []) => {
  const isTransfer = row.type === 'TRANSFER';
  const isExchange = row.type === 'EXCHANGE';
  const totalAmount = parseCommas(row.total_amount);

  let quantity = parseCommas(row.quantity);
  let price = parseCommas(row.price);

  if (isAmountOnlyType(row.type)) {
    const selectedAsset = Array.isArray(assets)
      ? assets.find((a) => isSameId(a.id, row.asset_id))
      : null;
    const isCash = CASH_ONLY_TYPES.includes(row.type) || isCashAsset(selectedAsset);
    ({ quantity, price } = resolveAmountOnlyQuantityPrice(isCash, totalAmount));
  }

  return {
    account_id: parseInt(row.account_id, 10),
    target_account_id:
      isTransfer && row.target_account_id ? parseInt(row.target_account_id, 10) : null,
    asset_id: parseInt(row.asset_id, 10),
    target_asset_id:
      isExchange && row.target_asset_id ? parseInt(row.target_asset_id, 10) : null,
    transaction_date: row.transaction_date,
    type: row.type,
    quantity,
    price,
    total_amount: totalAmount,
    currency: row.currency,
    exchange_rate: isExchange ? parseCommas(row.price) || null : null,
    memo: row.memo?.trim() || null,
  };
};

const MOBILE_BADGE_MAP = {
  BUY: { label: '매수', style: 'bg-[#FFF0F1] text-[#F04452]' },
  SELL: { label: '매도', style: 'bg-[#E8F3FF] text-[#3182F6]' },
  DEPOSIT: { label: '입금', style: 'bg-[#E8F8F2] text-[#00A870]' },
  WITHDRAW: { label: '출금', style: 'bg-[#FFF8E6] text-[#D97706]' },
  TRANSFER: { label: '이체', style: 'bg-[#F3EEFF] text-[#7C3AED]' },
  EXCHANGE: { label: '환전', style: 'bg-[#E6F7F5] text-[#0D9488]' },
  INTEREST: { label: '배당/이자', style: 'bg-[#EEF2FF] text-[#4F46E5]' },
  TAX: { label: '세금', style: 'bg-[#F2F4F6] text-[#4E5968]' },
  CASH_ADJUSTMENT: { label: '보정', style: 'bg-[#F2F4F6] text-[#4E5968]' },
};

/**
 * 거래 유형에 따른 뱃지 라벨 및 스타일 클래스를 반환합니다.
 * 데스크톱 원장 표와 모바일 거래 목록이 단일 매핑을 공유합니다.
 *
 * @param {string} type - 거래 유형
 * @param {'desktop'|'mobile'} [variant='desktop'] - 렌더링 대상 변형
 * @returns {{ label: string, style: string }} 뱃지 라벨 및 스타일 객체
 */
export const getTransactionBadgeProps = (type, variant = 'desktop') => {
  if (variant === 'mobile') {
    return (
      MOBILE_BADGE_MAP[type] || {
        label: type || '기타',
        style: 'bg-[#F2F4F6] text-[#6B7684]',
      }
    );
  }

  if (type === 'EXCHANGE') {
    return { label: '환전', style: 'bg-emerald-100 text-emerald-800 border border-emerald-200' };
  }
  if (['BUY', 'DEPOSIT', 'INITIAL_BALANCE'].includes(type)) {
    return { label: type, style: 'bg-blue-50 text-blue-600' };
  }
  if (['SELL', 'WITHDRAW', 'TAX'].includes(type)) {
    return { label: type, style: 'bg-red-50 text-red-600' };
  }
  return { label: type, style: 'bg-emerald-50 text-emerald-600' };
};

const resolveEntity = (id, map, list) => {
  if (id === undefined || id === null) return null;
  if (map instanceof Map) {
    return map.get(String(id)) || null;
  }
  return Array.isArray(list) ? list.find((item) => isSameId(item.id, id)) || null : null;
};

/**
 * 거래 내역 1건의 화면 표시용 메타데이터(환전 화살표, 이체 상대 계좌, 안전 수치 등)를 계산합니다.
 * 데스크톱 원장 표와 모바일 거래 목록에서 공통으로 사용합니다.
 *
 * @param {Object} tx - 거래 내역 객체
 * @param {Object} [context={}] - 조회 컨텍스트
 * @param {Array} [context.accounts=[]] - 계좌 목록
 * @param {Array} [context.assets=[]] - 자산 목록
 * @param {Array} [context.transactions=[]] - 전체 거래 내역 (이체 페어 조회용)
 * @param {Map|null} [context.accountMap=null] - 사전 캐싱된 계좌 Map
 * @param {Map|null} [context.assetMap=null] - 사전 캐싱된 자산 Map
 * @returns {Object} 화면 표시용 메타데이터 객체
 */
export const getTransactionDisplayInfo = (
  tx,
  { accounts = [], assets = [], transactions = [], accountMap = null, assetMap = null } = {}
) => {
  const isExchangeTx = tx.type === 'EXCHANGE';
  const isTransferTx = !!tx.transfer_pair_id || tx.type === 'TRANSFER';

  const srcAsset = resolveEntity(tx.asset_id, assetMap, assets);
  const targetAsset = tx.target_asset_name
    ? { name: tx.target_asset_name, ticker: tx.target_asset_ticker }
    : resolveEntity(tx.target_asset_id, assetMap, assets);
  const account = resolveEntity(tx.account_id, accountMap, accounts);

  const tickerDisplay = isExchangeTx
    ? `${srcAsset?.ticker || tx.asset_id} ➔ ${targetAsset?.ticker || tx.target_asset_id || '?'}`
    : srcAsset?.ticker || tx.asset_id;

  const nameDisplay = isExchangeTx
    ? `${srcAsset?.name || ''} ➔ ${targetAsset?.name || ''}`
    : srcAsset?.name || '';

  let transferCounterpart = null;
  if (isTransferTx && tx.transfer_pair_id && Array.isArray(transactions)) {
    const pairTx = transactions.find(
      (t) => isSameId(t.transfer_pair_id, tx.transfer_pair_id) && !isSameId(t.id, tx.id)
    );
    if (pairTx) {
      const pairAccount = resolveEntity(pairTx.account_id, accountMap, accounts);
      if (pairAccount) {
        transferCounterpart = {
          arrow: tx.type === 'WITHDRAW' ? '➔' : '⬅',
          accountName: pairAccount.name,
        };
      }
    }
  }

  return {
    isExchangeTx,
    isTransferTx,
    srcAsset,
    targetAsset,
    account,
    tickerDisplay,
    nameDisplay,
    safeQuantity: tx.quantity ?? 0,
    safePrice: tx.price ?? 0,
    safeTotal: tx.total_amount ?? 0,
    transferCounterpart,
  };
};
