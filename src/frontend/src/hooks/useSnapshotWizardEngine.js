/**
 * 5단계 스냅샷 생성 위저드를 위한 딥 상태 머신 엔진 훅
 * useReducer를 기반으로 단계 전이, 계좌 선택, 거래 내역 편집, 정산 계산 및 제출을 캡슐화합니다.
 * 순서: 1단계(기본/은행선택) -> 2단계(은행상세) -> 3단계(증권선택) -> 4단계(증권상세) -> 5단계(최종확인)
 */
import { useReducer, useEffect, useCallback, useMemo } from 'react';
import { snapshotService } from '../services/snapshotService';
import {
  applyBrokerageTxFieldChange,
  buildBrokerageCalculatePayload,
  buildBankCalculatePayload,
  buildSnapshotPayload,
  evaluateWizardIntegrity,
  getIncomingTransferDeposits,
  validateAccountTransferTargets,
  validateBrokerageTransactions,
  validateStep1,
  validateStep2,
  validateStep3,
  validateStep4,
  validateStep5,
} from '../utils/snapshotCalculator';
import { getAssetCurrency, isCashAsset } from '../utils/ledgerTransactionEngine';

// --- 액션 타입 상수 ---
export const WIZARD_ACTIONS = {
  INIT_START: 'INIT_START',
  INIT_SUCCESS: 'INIT_SUCCESS',
  INIT_ERROR: 'INIT_ERROR',
  SET_STEP: 'SET_STEP',
  SET_CURRENT_ACC_IDX: 'SET_CURRENT_ACC_IDX',
  SET_INPUT_DATE: 'SET_INPUT_DATE',
  SET_EXCHANGE_RATE: 'SET_EXCHANGE_RATE',
  TOGGLE_ACCOUNT_SELECTION: 'TOGGLE_ACCOUNT_SELECTION',
  SET_SELECTED_ACCOUNT_IDS: 'SET_SELECTED_ACCOUNT_IDS',
  INIT_STEP_FORM_DATA: 'INIT_STEP_FORM_DATA',
  UPDATE_ACCOUNT_FORM: 'UPDATE_ACCOUNT_FORM',
  ADD_TX: 'ADD_TX',
  REMOVE_TX: 'REMOVE_TX',
  UPDATE_TX: 'UPDATE_TX',
  SET_ACCOUNT_CALC_RESULT: 'SET_ACCOUNT_CALC_RESULT',
  CONFIRM_ACCOUNT: 'CONFIRM_ACCOUNT',
  SET_PROCESSING: 'SET_PROCESSING',
  SET_LOADING_EXISTING_TXS: 'SET_LOADING_EXISTING_TXS',
  SET_EXISTING_TXS: 'SET_EXISTING_TXS',
  SET_STEP5_WARNING_CONFIRMED: 'SET_STEP5_WARNING_CONFIRMED',
};

const createDefaultAccountForm = () => ({
  newTransactions: [],
  existingTransactions: [],
  baseCash: { cash_krw: 0, cash_usd: 0 },
  currentKrw: '0',
  currentUsd: '0',
  totalValuation: '0',
  calcResult: null,
  isConfirmed: false,
});

const collectTransferTargets = (...txs) => {
  const targets = new Set();
  txs.forEach((tx) => {
    if (tx?.type === 'TRANSFER' && tx?.target_account_id) {
      targets.add(Number(tx.target_account_id));
    }
  });
  return Array.from(targets);
};

const invalidateAccountsForm = (accountsFormData, targetIds, { clearCalcResult = true } = {}) => {
  const next = { ...accountsFormData };
  targetIds.forEach((rawId) => {
    if (rawId === null || rawId === undefined) return;
    const existing = next[rawId];
    if (!existing) return;
    next[rawId] = {
      ...existing,
      isConfirmed: false,
      ...(clearCalcResult ? { calcResult: null } : {}),
    };
  });
  return next;
};

const createDefaultNewTx = (acc, assets, inputDate) => {
  if (acc?.account_type === 'BROKERAGE' && Array.isArray(assets) && assets.length > 0) {
    const defaultCash =
      assets.find((a) => isCashAsset(a) && a.ticker === 'KRW') ||
      assets.find(isCashAsset) ||
      null;
    return {
      type: 'DEPOSIT',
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
  }
  return { type: 'DEPOSIT', amount: '', currency: 'KRW', date: inputDate, memo: '' };
};

// --- 초기 상태 ---
const initialState = {
  step: 1,
  totalSteps: 5,
  inputDate: new Date().toISOString().split('T')[0],
  exchangeRate: '',
  exchangeRates: [],
  accounts: [],
  assets: [],
  selectedAccountIds: [],
  loadingAccounts: false,
  latestSnapshotDate: null,
  currentAccIdx: 0,
  accountsFormData: {},
  existingTxs: {},
  loadingExistingTxs: false,
  processing: false,
  step5WarningConfirmed: false,
  error: null,
};

// --- 순수 리듀서 함수 ---
export function wizardReducer(state, action) {
  switch (action.type) {
    case WIZARD_ACTIONS.INIT_START:
      return { ...state, loadingAccounts: true, error: null };

    case WIZARD_ACTIONS.INIT_SUCCESS:
      return {
        ...state,
        loadingAccounts: false,
        accounts: action.payload.accounts || [],
        assets: action.payload.assets || [],
        latestSnapshotDate: action.payload.latestSnapshotDate || null,
        exchangeRates: action.payload.exchangeRates || [],
        exchangeRate: action.payload.exchangeRate || state.exchangeRate,
      };

    case WIZARD_ACTIONS.INIT_ERROR:
      return { ...state, loadingAccounts: false, error: action.payload };

    case WIZARD_ACTIONS.SET_STEP:
      return { ...state, step: action.payload };

    case WIZARD_ACTIONS.SET_CURRENT_ACC_IDX:
      return { ...state, currentAccIdx: action.payload };

    case WIZARD_ACTIONS.SET_INPUT_DATE: {
      const newDate = action.payload;
      let matchedRate = state.exchangeRate;
      if (state.exchangeRates && state.exchangeRates.length > 0) {
        const found = state.exchangeRates.find((r) => r.date === newDate);
        if (found) {
          matchedRate = found.rate.toString();
        }
      }
      return { ...state, inputDate: newDate, exchangeRate: matchedRate };
    }

    case WIZARD_ACTIONS.SET_EXCHANGE_RATE:
      return { ...state, exchangeRate: action.payload };

    case WIZARD_ACTIONS.TOGGLE_ACCOUNT_SELECTION: {
      const accId = action.payload;
      const exists = state.selectedAccountIds.includes(accId);
      const newIds = exists
        ? state.selectedAccountIds.filter((id) => id !== accId)
        : [...state.selectedAccountIds, accId];
      return { ...state, selectedAccountIds: newIds, step5WarningConfirmed: false };
    }

    case WIZARD_ACTIONS.SET_SELECTED_ACCOUNT_IDS:
      return { ...state, selectedAccountIds: action.payload, step5WarningConfirmed: false };

    case WIZARD_ACTIONS.INIT_STEP_FORM_DATA: {
      const targetAccounts = action.payload || [];
      const newFormData = { ...state.accountsFormData };
      targetAccounts.forEach((acc) => {
        if (!newFormData[acc.id]) {
          newFormData[acc.id] = createDefaultAccountForm();
        }
      });
      return {
        ...state,
        accountsFormData: newFormData,
        currentAccIdx: 0,
      };
    }

    case WIZARD_ACTIONS.UPDATE_ACCOUNT_FORM: {
      const { accId, updates } = action.payload;
      const current = state.accountsFormData[accId] || createDefaultAccountForm();
      const hasBrokerageBalanceChange = 'currentKrw' in updates || 'currentUsd' in updates;
      const hasBalanceChange = hasBrokerageBalanceChange || 'totalValuation' in updates;

      return {
        ...state,
        step5WarningConfirmed: hasBalanceChange ? false : state.step5WarningConfirmed,
        accountsFormData: {
          ...state.accountsFormData,
          [accId]: {
            ...current,
            ...updates,
            calcResult: hasBrokerageBalanceChange
              ? null
              : (updates.calcResult !== undefined ? updates.calcResult : current.calcResult),
            isConfirmed: hasBalanceChange
              ? false
              : (updates.isConfirmed !== undefined ? updates.isConfirmed : (current.isConfirmed ?? false)),
          },
        },
      };
    }

    case WIZARD_ACTIONS.ADD_TX: {
      const { accId } = action.payload;
      const current = state.accountsFormData[accId] || createDefaultAccountForm();
      const acc = state.accounts.find((a) => a.id === accId);
      const newTxs = [
        ...(current.newTransactions || []),
        createDefaultNewTx(acc, state.assets, state.inputDate),
      ];
      const nextFormData = invalidateAccountsForm(
        {
          ...state.accountsFormData,
          [accId]: {
            ...current,
            newTransactions: newTxs,
          },
        },
        [accId]
      );
      return {
        ...state,
        step5WarningConfirmed: false,
        accountsFormData: nextFormData,
      };
    }

    case WIZARD_ACTIONS.REMOVE_TX: {
      const { accId, idx } = action.payload;
      const current = state.accountsFormData[accId] || createDefaultAccountForm();
      const removedTx = (current.newTransactions || [])[idx];
      const newTxs = (current.newTransactions || []).filter((_, i) => i !== idx);
      const affectedTargets = collectTransferTargets(removedTx);
      const nextFormData = invalidateAccountsForm(
        {
          ...state.accountsFormData,
          [accId]: {
            ...current,
            newTransactions: newTxs,
          },
        },
        [accId, ...affectedTargets]
      );
      return {
        ...state,
        step5WarningConfirmed: false,
        accountsFormData: nextFormData,
      };
    }

    case WIZARD_ACTIONS.UPDATE_TX: {
      const { accId, idx, field, value } = action.payload;
      const current = state.accountsFormData[accId] || createDefaultAccountForm();
      const acc = state.accounts.find((a) => a.id === accId);
      const prevTx = (current.newTransactions || [])[idx];
      const nextTx = prevTx
        ? (acc?.account_type === 'BROKERAGE' && state.assets.length > 0
            ? applyBrokerageTxFieldChange(prevTx, field, value, {
                accId,
                accounts: state.accounts,
                assets: state.assets,
              })
            : { ...prevTx, [field]: value })
        : null;
      const newTxs = (current.newTransactions || []).map((tx, i) =>
        i === idx ? nextTx : tx
      );
      const affectedTargets = collectTransferTargets(prevTx, nextTx);
      const nextFormData = invalidateAccountsForm(
        {
          ...state.accountsFormData,
          [accId]: {
            ...current,
            newTransactions: newTxs,
          },
        },
        [accId, ...affectedTargets]
      );
      return {
        ...state,
        step5WarningConfirmed: false,
        accountsFormData: nextFormData,
      };
    }

    case WIZARD_ACTIONS.SET_ACCOUNT_CALC_RESULT: {
      const { accId, calcResult, existingTransactions } = action.payload;
      const current = state.accountsFormData[accId] || createDefaultAccountForm();
      return {
        ...state,
        step5WarningConfirmed: false,
        accountsFormData: {
          ...state.accountsFormData,
          [accId]: {
            ...current,
            calcResult,
            existingTransactions: existingTransactions || current.existingTransactions || [],
          },
        },
      };
    }

    case WIZARD_ACTIONS.CONFIRM_ACCOUNT: {
      const { accId, nextIdx } = action.payload;
      const current = state.accountsFormData[accId] || createDefaultAccountForm();
      return {
        ...state,
        accountsFormData: {
          ...state.accountsFormData,
          [accId]: { ...current, isConfirmed: true },
        },
        currentAccIdx: nextIdx !== undefined ? nextIdx : state.currentAccIdx,
      };
    }

    case WIZARD_ACTIONS.SET_PROCESSING:
      return { ...state, processing: action.payload };

    case WIZARD_ACTIONS.SET_LOADING_EXISTING_TXS:
      return { ...state, loadingExistingTxs: action.payload };

    case WIZARD_ACTIONS.SET_EXISTING_TXS: {
      const { accId, data } = action.payload;
      return {
        ...state,
        existingTxs: {
          ...state.existingTxs,
          [accId]: data,
        },
      };
    }

    case WIZARD_ACTIONS.SET_STEP5_WARNING_CONFIRMED:
      return { ...state, step5WarningConfirmed: Boolean(action.payload) };

    default:
      return state;
  }
}

/**
 * 스냅샷 위저드 엔진 커스텀 훅
 */
export function useSnapshotWizardEngine(service = snapshotService) {
  const [state, dispatch] = useReducer(wizardReducer, initialState);

  // 계좌 필터링
  const brokerageAccounts = useMemo(
    () => state.accounts.filter((acc) => acc.is_active && acc.account_type === 'BROKERAGE'),
    [state.accounts]
  );
  const bankAccounts = useMemo(
    () => state.accounts.filter((acc) => acc.is_active && acc.account_type === 'BANK'),
    [state.accounts]
  );

  const selectedBrokerageIds = useMemo(
    () => state.selectedAccountIds.filter((id) => brokerageAccounts.some((acc) => acc.id === id)),
    [state.selectedAccountIds, brokerageAccounts]
  );
  const selectedBankIds = useMemo(
    () => state.selectedAccountIds.filter((id) => bankAccounts.some((acc) => acc.id === id)),
    [state.selectedAccountIds, bankAccounts]
  );

  // 초기 데이터 로드
  useEffect(() => {
    let isMounted = true;
    const initData = async () => {
      dispatch({ type: WIZARD_ACTIONS.INIT_START });
      try {
        const data = await service.fetchWizardInitData(state.inputDate);
        if (isMounted) {
          dispatch({ type: WIZARD_ACTIONS.INIT_SUCCESS, payload: data });
        }
      } catch (err) {
        if (isMounted) {
          console.error('스냅샷 위저드 초기 데이터 로드 실패:', err);
          dispatch({ type: WIZARD_ACTIONS.INIT_ERROR, payload: err.message || '데이터 로드 실패' });
        }
      }
    };

    initData();
    return () => {
      isMounted = false;
    };
  }, [service]);

  // 2단계(은행 상세) / 4단계(증권 상세) 계좌 전환 시 기존 트랜잭션 및 기초 원장 예수금 로드
  useEffect(() => {
    const isBank = state.step === 2;
    const isBrokerage = state.step === 4;
    if (!isBank && !isBrokerage) return;

    const targetSelectedIds = isBank ? selectedBankIds : selectedBrokerageIds;
    const accId = targetSelectedIds[state.currentAccIdx];
    if (!accId) return;

    let isMounted = true;
    const fetchTxs = async () => {
      dispatch({ type: WIZARD_ACTIONS.SET_LOADING_EXISTING_TXS, payload: true });
      try {
        const startDate = state.latestSnapshotDate || '1970-01-01';
        const [data, cashBalance] = await Promise.all([
          service.fetchAccountWizardData(accId, startDate, state.inputDate),
          isBrokerage ? service.getAccountCashBalance(accId, state.inputDate) : Promise.resolve(null),
        ]);
        if (isMounted) {
          dispatch({
            type: WIZARD_ACTIONS.SET_EXISTING_TXS,
            payload: { accId, data: Array.isArray(data) ? data : [] },
          });
          if (cashBalance) {
            dispatch({
              type: WIZARD_ACTIONS.UPDATE_ACCOUNT_FORM,
              payload: {
                accId,
                updates: {
                  baseCash: {
                    cash_krw: cashBalance.cash_krw ?? 0,
                    cash_usd: cashBalance.cash_usd ?? 0,
                  },
                },
              },
            });
          }
        }
      } catch (err) {
        console.error('기존 거래 내역 및 예수금 로드 실패:', err);
      } finally {
        if (isMounted) {
          dispatch({ type: WIZARD_ACTIONS.SET_LOADING_EXISTING_TXS, payload: false });
        }
      }
    };

    fetchTxs();
    return () => {
      isMounted = false;
    };
  }, [state.step, state.currentAccIdx, state.inputDate, selectedBrokerageIds, selectedBankIds, state.latestSnapshotDate, service]);

  // 기본 정보 조작
  const setInputDate = useCallback((date) => {
    dispatch({ type: WIZARD_ACTIONS.SET_INPUT_DATE, payload: date });
  }, []);

  const setExchangeRate = useCallback((rate) => {
    dispatch({ type: WIZARD_ACTIONS.SET_EXCHANGE_RATE, payload: rate });
  }, []);

  const toggleAccountSelection = useCallback((id) => {
    dispatch({ type: WIZARD_ACTIONS.TOGGLE_ACCOUNT_SELECTION, payload: id });
  }, []);

  const selectAllBrokerage = useCallback((checked) => {
    const bIds = brokerageAccounts.map((a) => a.id);
    const newIds = checked
      ? [...new Set([...state.selectedAccountIds, ...bIds])]
      : state.selectedAccountIds.filter((id) => !bIds.includes(id));
    dispatch({ type: WIZARD_ACTIONS.SET_SELECTED_ACCOUNT_IDS, payload: newIds });
  }, [brokerageAccounts, state.selectedAccountIds]);

  const selectAllBank = useCallback((checked) => {
    const bankIds = bankAccounts.map((a) => a.id);
    const newIds = checked
      ? [...new Set([...state.selectedAccountIds, ...bankIds])]
      : state.selectedAccountIds.filter((id) => !bankIds.includes(id));
    dispatch({ type: WIZARD_ACTIONS.SET_SELECTED_ACCOUNT_IDS, payload: newIds });
  }, [bankAccounts, state.selectedAccountIds]);

  // 계좌 폼 데이터 조작
  const updateAccData = useCallback((accId, updates) => {
    dispatch({ type: WIZARD_ACTIONS.UPDATE_ACCOUNT_FORM, payload: { accId, updates } });
  }, []);

  const addTx = useCallback((accId) => {
    dispatch({ type: WIZARD_ACTIONS.ADD_TX, payload: { accId } });
  }, []);

  const removeTx = useCallback((accId, idx) => {
    dispatch({ type: WIZARD_ACTIONS.REMOVE_TX, payload: { accId, idx } });
  }, []);

  const updateTx = useCallback((accId, idx, field, value) => {
    dispatch({ type: WIZARD_ACTIONS.UPDATE_TX, payload: { accId, idx, field, value } });
  }, []);

  // 정산 계산 API 호출
  const calculateAccountDiff = useCallback(async (accId) => {
    const data = state.accountsFormData[accId] || {};
    const validation = validateBrokerageTransactions(data.newTransactions, state.assets, accId);
    if (!validation.isValid) {
      return { ok: false, message: validation.message };
    }

    try {
      dispatch({ type: WIZARD_ACTIONS.SET_PROCESSING, payload: true });
      const incomingTransfers = getIncomingTransferDeposits(accId, state.accountsFormData, state.accounts);
      const payload = buildBrokerageCalculatePayload({
        accountId: accId,
        snapshotDate: state.inputDate,
        newTransactions: data.newTransactions,
        incomingTransfers,
        assets: state.assets,
        currentKrw: data.currentKrw,
        currentUsd: data.currentUsd,
        exchangeRate: state.exchangeRate,
      });
      const result = await service.calculateBrokerage(payload);
      dispatch({
        type: WIZARD_ACTIONS.SET_ACCOUNT_CALC_RESULT,
        payload: {
          accId,
          calcResult: result,
          existingTransactions: result.existing_transactions || [],
        },
      });
      return { ok: true, data: result };
    } catch (err) {
      console.error('증권 계산 요청 오류:', err);
      return { ok: false, message: '계산 중 오류가 발생했습니다.', error: err };
    } finally {
      dispatch({ type: WIZARD_ACTIONS.SET_PROCESSING, payload: false });
    }
  }, [state.accountsFormData, state.accounts, state.assets, state.inputDate, state.exchangeRate, service]);

  const calculateBankDiff = useCallback(async (accId) => {
    const data = state.accountsFormData[accId] || {};
    const validation = validateAccountTransferTargets(data.newTransactions);
    if (!validation.isValid) {
      return { ok: false, message: validation.message };
    }

    try {
      dispatch({ type: WIZARD_ACTIONS.SET_PROCESSING, payload: true });
      const incomingTransfers = getIncomingTransferDeposits(accId, state.accountsFormData, state.accounts);
      const payload = buildBankCalculatePayload({
        accountId: accId,
        snapshotDate: state.inputDate,
        newTransactions: data.newTransactions,
        incomingTransfers,
      });
      const result = await service.calculateBank(payload);
      dispatch({
        type: WIZARD_ACTIONS.SET_ACCOUNT_CALC_RESULT,
        payload: {
          accId,
          calcResult: result,
          existingTransactions: result.existing_transactions || [],
        },
      });
      return { ok: true, data: result };
    } catch (err) {
      console.error('은행 계산 요청 오류:', err);
      return { ok: false, message: '계산 중 오류가 발생했습니다.', error: err };
    } finally {
      dispatch({ type: WIZARD_ACTIONS.SET_PROCESSING, payload: false });
    }
  }, [state.accountsFormData, state.accounts, state.inputDate, service]);

  // 계좌 확정
  const handleConfirmAccount = useCallback((accId) => {
    const data = state.accountsFormData[accId] || {};
    const isBank = state.step === 2;
    const validation = isBank
      ? validateAccountTransferTargets(data.newTransactions)
      : validateBrokerageTransactions(data.newTransactions, state.assets, accId);
    if (!validation.isValid) {
      return { ok: false, message: validation.message };
    }

    const targetIds = isBank ? selectedBankIds : selectedBrokerageIds;
    let nextIdx = state.currentAccIdx;
    if (state.currentAccIdx < targetIds.length - 1) {
      nextIdx = state.currentAccIdx + 1;
    }
    dispatch({ type: WIZARD_ACTIONS.CONFIRM_ACCOUNT, payload: { accId, nextIdx } });
    return { ok: true };
  }, [state.step, state.accountsFormData, state.assets, selectedBrokerageIds, selectedBankIds, state.currentAccIdx]);

  // 스텝 네비게이션
  const goToNext = useCallback(({ confirmed = false } = {}) => {
    // 1단계: 기본 정보 + 은행 계좌 선택
    if (state.step === 1) {
      const valid = validateStep1({ inputDate: state.inputDate, exchangeRate: state.exchangeRate });
      if (!valid.isValid) {
        return { ok: false, message: valid.message };
      }
      if (selectedBankIds.length === 0) {
        if (!confirmed) {
          return {
            ok: false,
            needsConfirmation: true,
            message: '선택된 은행 계좌가 없습니다. 은행 단계를 건너뛰시겠습니까?',
          };
        }
        dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 3 });
        return { ok: true };
      }
      const selectedBankAccs = bankAccounts.filter((a) => selectedBankIds.includes(a.id));
      dispatch({ type: WIZARD_ACTIONS.INIT_STEP_FORM_DATA, payload: selectedBankAccs });
      dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 2 });
      return { ok: true };
    }

    // 2단계: 은행 상세 입력
    if (state.step === 2) {
      const valid = validateStep2({
        currentAccIdx: state.currentAccIdx,
        selectedBankIds,
        accountsFormData: state.accountsFormData,
      });
      if (!valid.isValid) {
        return { ok: false, message: valid.message };
      }
      if (state.currentAccIdx < selectedBankIds.length - 1) {
        dispatch({ type: WIZARD_ACTIONS.SET_CURRENT_ACC_IDX, payload: state.currentAccIdx + 1 });
        return { ok: true };
      }
      dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 3 });
      return { ok: true };
    }

    // 3단계: 증권 계좌 선택
    if (state.step === 3) {
      const valid = validateStep3({ selectedBrokerageIds, selectedBankIds });
      if (!valid.isValid) {
        return { ok: false, message: valid.message };
      }
      if (selectedBrokerageIds.length === 0) {
        if (!confirmed) {
          return {
            ok: false,
            needsConfirmation: true,
            message: '선택된 증권 계좌가 없습니다. 바로 최종 확인으로 이동하시겠습니까?',
          };
        }
        dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 5 });
        return { ok: true };
      }
      const selectedBrokerageAccs = brokerageAccounts.filter((a) => selectedBrokerageIds.includes(a.id));
      dispatch({ type: WIZARD_ACTIONS.INIT_STEP_FORM_DATA, payload: selectedBrokerageAccs });
      dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 4 });
      return { ok: true };
    }

    // 4단계: 증권 상세 입력
    if (state.step === 4) {
      const valid = validateStep4({
        currentAccIdx: state.currentAccIdx,
        selectedBrokerageIds,
        accountsFormData: state.accountsFormData,
        assets: state.assets,
      });
      if (!valid.isValid) {
        return { ok: false, message: valid.message };
      }
      if (state.currentAccIdx < selectedBrokerageIds.length - 1) {
        dispatch({ type: WIZARD_ACTIONS.SET_CURRENT_ACC_IDX, payload: state.currentAccIdx + 1 });
        return { ok: true };
      }
      dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 5 });
      return { ok: true };
    }

    return { ok: true };
  }, [state.step, state.inputDate, state.exchangeRate, selectedBrokerageIds, selectedBankIds, brokerageAccounts, bankAccounts, state.currentAccIdx, state.accountsFormData, state.assets]);

  const goToPrev = useCallback(() => {
    if (state.step === 2 || state.step === 4) {
      if (state.currentAccIdx > 0) {
        dispatch({ type: WIZARD_ACTIONS.SET_CURRENT_ACC_IDX, payload: state.currentAccIdx - 1 });
        return;
      }
    }

    if (state.step === 3) {
      if (selectedBankIds.length === 0) {
        dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 1 });
        return;
      }
      dispatch({ type: WIZARD_ACTIONS.SET_CURRENT_ACC_IDX, payload: selectedBankIds.length - 1 });
      dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 2 });
      return;
    }

    if (state.step === 5) {
      if (selectedBrokerageIds.length === 0) {
        dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 3 });
        return;
      }
      dispatch({ type: WIZARD_ACTIONS.SET_CURRENT_ACC_IDX, payload: selectedBrokerageIds.length - 1 });
      dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: 4 });
      return;
    }

    if (state.step > 1) {
      dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: state.step - 1 });
    }
  }, [state.step, state.currentAccIdx, selectedBrokerageIds, selectedBankIds]);

  const setStep = useCallback((targetStep) => {
    dispatch({ type: WIZARD_ACTIONS.SET_STEP, payload: targetStep });
  }, []);

  const setCurrentAccIdx = useCallback((idx) => {
    dispatch({ type: WIZARD_ACTIONS.SET_CURRENT_ACC_IDX, payload: idx });
  }, []);

  const setStep5WarningConfirmed = useCallback((confirmed) => {
    dispatch({ type: WIZARD_ACTIONS.SET_STEP5_WARNING_CONFIRMED, payload: confirmed });
  }, []);

  const integritySummary = useMemo(
    () => evaluateWizardIntegrity(state.selectedAccountIds, state.accounts, state.accountsFormData),
    [state.selectedAccountIds, state.accounts, state.accountsFormData]
  );

  const canSave = useMemo(() => {
    const allConfirmed =
      state.selectedAccountIds.length > 0 &&
      state.selectedAccountIds.every((id) => state.accountsFormData[id]?.isConfirmed);
    return !state.processing && allConfirmed && (!integritySummary.hasStep5Warnings || state.step5WarningConfirmed);
  }, [state.processing, state.selectedAccountIds, state.accountsFormData, integritySummary.hasStep5Warnings, state.step5WarningConfirmed]);

  // 최종 저장
  const handleFinalSave = useCallback(async () => {
    const valid = validateStep5({
      selectedAccountIds: state.selectedAccountIds,
      accountsFormData: state.accountsFormData,
    });
    if (!valid.isValid) {
      return { ok: false, message: valid.message };
    }

    try {
      dispatch({ type: WIZARD_ACTIONS.SET_PROCESSING, payload: true });
      const payload = buildSnapshotPayload({
        snapshotDate: state.inputDate,
        exchangeRate: state.exchangeRate,
        brokerageAccountIds: selectedBrokerageIds,
        bankAccountIds: selectedBankIds,
        assets: state.assets,
        accountsFormData: state.accountsFormData,
      });

      const response = await service.saveUnified(payload);
      return { ok: true, data: response };
    } catch (err) {
      console.error('최종 저장 오류:', err);
      return { ok: false, message: `저장 중 오류 발생: ${err.message || '알 수 없는 오류'}`, error: err };
    } finally {
      dispatch({ type: WIZARD_ACTIONS.SET_PROCESSING, payload: false });
    }
  }, [state.selectedAccountIds, state.accountsFormData, state.inputDate, state.exchangeRate, state.assets, selectedBrokerageIds, selectedBankIds, service]);

  return {
    ...state,
    brokerageAccounts,
    bankAccounts,
    selectedBrokerageIds,
    selectedBankIds,
    hasStep5Warnings: integritySummary.hasStep5Warnings,
    step5Warnings: integritySummary.step5Warnings,
    canSave,
    setStep5WarningConfirmed,
    setInputDate,
    setExchangeRate,
    toggleAccountSelection,
    selectAllBrokerage,
    selectAllBank,
    updateAccData,
    addTx,
    removeTx,
    updateTx,
    calculateAccountDiff,
    calculateBankDiff,
    handleConfirmAccount,
    goToNext,
    goToPrev,
    setStep,
    setCurrentAccIdx,
    handleFinalSave,
  };
}
