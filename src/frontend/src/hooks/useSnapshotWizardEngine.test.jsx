import { renderHook, act, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { useSnapshotWizardEngine } from './useSnapshotWizardEngine';
import { snapshotService } from '../services/snapshotService';

vi.mock('../services/snapshotService', () => ({
  snapshotService: {
    fetchWizardInitData: vi.fn(),
    fetchAccountWizardData: vi.fn(),
    getAccountCashBalance: vi.fn(),
    calculateBrokerage: vi.fn(),
    calculateBank: vi.fn(),
    saveUnified: vi.fn(),
  },
}));

describe('useSnapshotWizardEngine 훅 테스트 (은행 우선 순서)', () => {
  const mockAccounts = [
    { id: 1, name: '미래에셋증권', provider: '미래에셋', account_type: 'BROKERAGE', is_active: true, user_name: '홍길동' },
    { id: 2, name: 'KB국민은행', provider: 'KB국민', account_type: 'BANK', is_active: true, user_name: '홍길동' },
  ];

  beforeEach(() => {
    vi.clearAllMocks();

    vi.mocked(snapshotService.fetchWizardInitData).mockResolvedValue({
      accounts: mockAccounts,
      latestSnapshotDate: '2026-07-31',
      exchangeRates: [{ date: '2026-08-17', rate: 1350.0 }],
      exchangeRate: '1350.0',
    });

    vi.mocked(snapshotService.fetchAccountWizardData).mockResolvedValue([
      { id: 10, type: 'DEPOSIT', total_amount: 1000000, transaction_date: '2026-08-10' },
    ]);

    vi.mocked(snapshotService.getAccountCashBalance).mockResolvedValue({
      cash_krw: 500000,
      cash_usd: 100,
    });
  });

  it('마운트 시 초기 데이터를 로드하고 기본 상태를 구성한다', async () => {
    const { result } = renderHook(() => useSnapshotWizardEngine());

    expect(result.current.loadingAccounts).toBe(true);

    await waitFor(() => {
      expect(result.current.loadingAccounts).toBe(false);
    });

    expect(result.current.step).toBe(1);
    expect(result.current.accounts).toEqual(mockAccounts);
    expect(result.current.latestSnapshotDate).toBe('2026-07-31');
    expect(result.current.exchangeRate).toBe('1350.0');
    expect(result.current.brokerageAccounts).toHaveLength(1);
    expect(result.current.bankAccounts).toHaveLength(1);
  });

  it('계좌 선택 토글 및 은행/증권 전체 선택/해제가 동작한다', async () => {
    const { result } = renderHook(() => useSnapshotWizardEngine());

    await waitFor(() => {
      expect(result.current.loadingAccounts).toBe(false);
    });

    // 은행 계좌 토글
    act(() => {
      result.current.toggleAccountSelection(2);
    });
    expect(result.current.selectedAccountIds).toContain(2);

    act(() => {
      result.current.toggleAccountSelection(2);
    });
    expect(result.current.selectedAccountIds).not.toContain(2);

    // 은행 전체 선택
    act(() => {
      result.current.selectAllBank(true);
    });
    expect(result.current.selectedAccountIds).toContain(2);

    // 은행 전체 해제
    act(() => {
      result.current.selectAllBank(false);
    });
    expect(result.current.selectedAccountIds).not.toContain(2);

    // 증권 전체 선택
    act(() => {
      result.current.selectAllBrokerage(true);
    });
    expect(result.current.selectedAccountIds).toContain(1);
  });

  it('Step 1에서 은행 계좌 선택 후 Step 2(은행 상세 입력)로 전이한다', async () => {
    const { result } = renderHook(() => useSnapshotWizardEngine());

    await waitFor(() => {
      expect(result.current.loadingAccounts).toBe(false);
    });

    act(() => {
      result.current.toggleAccountSelection(2);
    });

    act(() => {
      result.current.goToNext();
    });

    await waitFor(() => {
      expect(result.current.step).toBe(2);
      expect(result.current.currentAccIdx).toBe(0);
      expect(result.current.accountsFormData[2]).toBeDefined();
    });
  });

  it('Step 1에서 은행 미선택 시 확인창을 통해 Step 3(증권 계좌 선택)으로 건너뛴다', async () => {
    const { result } = renderHook(() => useSnapshotWizardEngine());

    await waitFor(() => {
      expect(result.current.loadingAccounts).toBe(false);
    });

    // 은행 미선택 상태에서 다음 -> 확인 필요 결과 반환 후 confirmed: true로 건너뛰기
    let nextRes;
    act(() => {
      nextRes = result.current.goToNext();
    });

    expect(nextRes).toEqual({
      ok: false,
      needsConfirmation: true,
      message: expect.stringContaining('선택된 은행 계좌가 없습니다. 은행 단계를 건너뛰시겠습니까?'),
    });
    expect(result.current.step).toBe(1);

    act(() => {
      nextRes = result.current.goToNext({ confirmed: true });
    });
    expect(nextRes).toEqual({ ok: true });
    expect(result.current.step).toBe(3);
  });

  it('Step 2 은행 상세 입력: 거래 추가, 잔액 계산 및 확정 처리 후 Step 3으로 이동', async () => {
    vi.mocked(snapshotService.calculateBank).mockResolvedValueOnce({
      theoretical_krw: 2000000,
      total_deposit: 500000,
      total_withdraw: 0,
      total_interest: 2000,
      total_tax: 300,
      existing_transactions: [],
    });

    const { result } = renderHook(() => useSnapshotWizardEngine());

    await waitFor(() => {
      expect(result.current.loadingAccounts).toBe(false);
    });

    act(() => {
      result.current.toggleAccountSelection(2);
    });

    act(() => {
      result.current.goToNext();
    });

    expect(result.current.step).toBe(2);

    // 신규 거래 추가
    act(() => {
      result.current.addTx(2);
      result.current.updateTx(2, 0, 'total_amount', '500,000');
      result.current.updateTx(2, 0, 'type', 'DEPOSIT');
    });

    expect(result.current.accountsFormData[2].newTransactions).toHaveLength(1);

    // 은행 잔액 계산
    await act(async () => {
      await result.current.calculateBankDiff(2);
    });

    expect(snapshotService.calculateBank).toHaveBeenCalled();
    expect(result.current.accountsFormData[2].calcResult.theoretical_krw).toBe(2000000);

    // 계좌 확정
    act(() => {
      result.current.handleConfirmAccount(2);
    });

    expect(result.current.accountsFormData[2].isConfirmed).toBe(true);

    // 다음 스텝으로 이동 (선택 은행이 1개이므로 Step 3으로)
    act(() => {
      result.current.goToNext();
    });

    expect(result.current.step).toBe(3);
  });

  it('Step 3 증권 계좌 선택 및 Step 4 증권 상세 정산 후 Step 5 최종 저장 (은행 우선 전체 워크플로우)', async () => {
    vi.mocked(snapshotService.calculateBank).mockResolvedValueOnce({
      theoretical_krw: 2000000,
      total_deposit: 500000,
      total_withdraw: 0,
      total_interest: 2000,
      total_tax: 300,
      existing_transactions: [],
    });

    vi.mocked(snapshotService.calculateBrokerage).mockResolvedValueOnce({
      diff_krw: 0,
      diff_usd: 0,
      period_deposit: 1000000,
      period_profit: 50000,
      existing_transactions: [],
    });

    vi.mocked(snapshotService.saveUnified).mockResolvedValueOnce([{ id: 101 }]);

    const { result } = renderHook(() => useSnapshotWizardEngine());

    await waitFor(() => {
      expect(result.current.loadingAccounts).toBe(false);
    });

    // 1단계: 은행 계좌(2) 선택 -> 2단계(은행 상세)
    act(() => {
      result.current.toggleAccountSelection(2);
    });
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(2);

    // 2단계: 은행 계산 및 확정 -> 3단계(증권 선택)
    await act(async () => {
      await result.current.calculateBankDiff(2);
    });
    act(() => {
      result.current.handleConfirmAccount(2);
    });
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(3);

    // 3단계: 증권 계좌(1) 선택 -> 4단계(증권 상세)
    act(() => {
      result.current.toggleAccountSelection(1);
    });
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(4);

    // 4단계: 증권 계산 및 확정 -> 5단계(최종 확인)
    await act(async () => {
      await result.current.calculateAccountDiff(1);
    });
    expect(snapshotService.calculateBrokerage).toHaveBeenCalled();

    act(() => {
      result.current.handleConfirmAccount(1);
    });
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(5);

    // 5단계: 최종 저장
    let saveResult;
    await act(async () => {
      saveResult = await result.current.handleFinalSave();
    });

    expect(snapshotService.saveUnified).toHaveBeenCalled();
    expect(saveResult).toEqual({ ok: true, data: [{ id: 101 }] });
  });

  it('Step 4 증권 계좌 상세 진입 시 기초 원장 예수금(baseCash)을 로드하여 상태에 보관한다', async () => {
    vi.mocked(snapshotService.getAccountCashBalance).mockResolvedValueOnce({
      cash_krw: 750000,
      cash_usd: 250,
    });

    const { result } = renderHook(() => useSnapshotWizardEngine());

    await waitFor(() => {
      expect(result.current.loadingAccounts).toBe(false);
    });

    // 1단계: 은행 선택 없이 다음 -> 3단계(증권 선택)
    act(() => {
      result.current.goToNext({ confirmed: true });
    });
    expect(result.current.step).toBe(3);

    // 3단계: 증권 계좌(1) 선택 -> 4단계
    act(() => {
      result.current.toggleAccountSelection(1);
    });
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(4);

    await waitFor(() => {
      expect(snapshotService.getAccountCashBalance).toHaveBeenCalledWith(1, result.current.inputDate);
      expect(result.current.accountsFormData[1]?.baseCash).toEqual({
        cash_krw: 750000,
        cash_usd: 250,
      });
    });
  });

  it('이전 단계(goToPrev) 이동 및 건너뛰기 복귀가 올바르게 동작한다', async () => {
    const { result } = renderHook(() => useSnapshotWizardEngine());

    await waitFor(() => {
      expect(result.current.loadingAccounts).toBe(false);
    });

    // 1단계 -> 2단계(은행 선택 2)
    act(() => {
      result.current.toggleAccountSelection(2);
    });
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(2);

    // 2단계 -> 1단계
    act(() => {
      result.current.goToPrev();
    });
    expect(result.current.step).toBe(1);

    // 1단계에서 은행 건너뛰기 -> 3단계
    act(() => {
      result.current.toggleAccountSelection(2); // 은행 해제
    });
    act(() => {
      result.current.goToNext({ confirmed: true });
    });
    expect(result.current.step).toBe(3);

    // 3단계(은행 미선택 상태)에서 이전 -> 1단계로 복귀
    act(() => {
      result.current.goToPrev();
    });
    expect(result.current.step).toBe(1);

    // 3단계에서 증권 건너뛰기 -> 5단계
    act(() => {
      result.current.toggleAccountSelection(2); // 은행 선택
    });
    act(() => {
      result.current.goToNext(); // 2단계
    });
    act(() => {
      result.current.handleConfirmAccount(2);
    });
    act(() => {
      result.current.goToNext(); // 3단계
    });
    expect(result.current.step).toBe(3);

    // 증권 미선택 상태에서 다음 -> 확인 필요 반환 후 confirmed: true로 5단계 건너뛰기
    let skipRes;
    act(() => {
      skipRes = result.current.goToNext();
    });
    expect(skipRes).toEqual({
      ok: false,
      needsConfirmation: true,
      message: expect.stringContaining('선택된 증권 계좌가 없습니다'),
    });
    act(() => {
      result.current.goToNext({ confirmed: true });
    });
    expect(result.current.step).toBe(5);

    // 5단계(증권 미선택 상태)에서 이전 -> 3단계로 복귀
    act(() => {
      result.current.goToPrev();
    });
    expect(result.current.step).toBe(3);
  });

  it('출발 계좌(은행)에서 입력한 TRANSFER 거래가 도착 계좌(증권) 계산 페이로드에 자동 합산되고 selectedAccountIds는 유지된다', async () => {
    vi.mocked(snapshotService.calculateBank).mockResolvedValue({
      theoretical_krw: 2000000,
      total_deposit: 0,
      total_withdraw: 500000,
      existing_transactions: [],
    });
    vi.mocked(snapshotService.calculateBrokerage).mockResolvedValue({
      theoretical_krw: 500000,
      diff_krw: 0,
      diff_usd: 0,
      period_deposit: 500000,
      existing_transactions: [],
    });

    const { result } = renderHook(() => useSnapshotWizardEngine());
    await waitFor(() => expect(result.current.loadingAccounts).toBe(false));

    // 1단계: 은행(2번) 선택
    act(() => {
      result.current.toggleAccountSelection(2);
    });
    expect(result.current.selectedAccountIds).toEqual([2]);

    // 2단계 이동
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(2);

    // 은행 계좌에 TRANSFER 거래 추가 (target: 1번 증권 계좌)
    act(() => {
      result.current.addTx(2);
    });
    act(() => {
      result.current.updateTx(2, 0, 'type', 'TRANSFER');
      result.current.updateTx(2, 0, 'total_amount', '500,000');
      result.current.updateTx(2, 0, 'target_account_id', 1);
    });

    // 도착 계좌의 selectedAccountIds는 여전히 변경되지 않음
    expect(result.current.selectedAccountIds).toEqual([2]);

    // 은행 계좌 확정 및 3단계 이동
    act(() => {
      result.current.handleConfirmAccount(2);
    });
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(3);

    // 3단계: 증권(1번) 선택 후 4단계 이동
    act(() => {
      result.current.toggleAccountSelection(1);
    });
    expect(result.current.selectedAccountIds).toEqual([2, 1]);
    act(() => {
      result.current.goToNext();
    });
    expect(result.current.step).toBe(4);

    // 증권 계좌 정산 계산 실행
    await act(async () => {
      await result.current.calculateAccountDiff(1);
    });

    // calculateBrokerage에 전달된 페이로드 검증: 은행에서 보낸 500,000원의 DEPOSIT이 포함되어야 함
    expect(snapshotService.calculateBrokerage).toHaveBeenCalled();
    const calledPayload = vi.mocked(snapshotService.calculateBrokerage).mock.calls[0][0];
    expect(calledPayload.account_id).toBe(1);
    expect(calledPayload.new_transactions).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          type: 'DEPOSIT',
          total_amount: 500000,
          memo: expect.stringContaining('이체 연동'),
        }),
      ])
    );
  });

  it('TRANSFER 거래에서 도착 계좌가 미선택된 경우 계산 시 경고창을 띄우고 중단한다', async () => {
    const { result } = renderHook(() => useSnapshotWizardEngine());
    await waitFor(() => expect(result.current.loadingAccounts).toBe(false));

    act(() => {
      result.current.toggleAccountSelection(2);
    });
    act(() => {
      result.current.goToNext();
    });

    // TRANSFER 거래 추가하되 target_account_id 미선택
    act(() => {
      result.current.addTx(2);
      result.current.updateTx(2, 0, 'type', 'TRANSFER');
      result.current.updateTx(2, 0, 'total_amount', '300,000');
      result.current.updateTx(2, 0, 'target_account_id', null);
    });

    let calcRes;
    await act(async () => {
      calcRes = await result.current.calculateBankDiff(2);
    });

    expect(calcRes).toEqual({
      ok: false,
      message: expect.stringContaining('도착 계좌를 올바르게 선택해주세요'),
    });
    expect(snapshotService.calculateBank).not.toHaveBeenCalled();
  });
});

describe('useSnapshotWizardEngine - Fake 어댑터 기반 원자적 무효화 및 정합성 가드', () => {
  const createFakeService = (overrides = {}) => ({
    fetchWizardInitData: vi.fn().mockResolvedValue({
      accounts: [
        { id: 1, name: '미래에셋증권', provider: '미래에셋', account_type: 'BROKERAGE', is_active: true, user_name: '홍길동' },
        { id: 2, name: 'KB국민은행', provider: 'KB국민', account_type: 'BANK', is_active: true, user_name: '홍길동' },
        { id: 3, name: '토스뱅크', provider: '토스', account_type: 'BANK', is_active: true, user_name: '홍길동' },
      ],
      latestSnapshotDate: '2026-07-31',
      exchangeRates: [{ date: '2026-08-17', rate: 1350.0 }],
      exchangeRate: '1350.0',
    }),
    fetchAccountWizardData: vi.fn().mockResolvedValue([]),
    getAccountCashBalance: vi.fn().mockResolvedValue({ cash_krw: 500000, cash_usd: 0 }),
    calculateBrokerage: vi.fn().mockResolvedValue({
      diff_krw: 0,
      diff_usd: 0,
      period_deposit: 0,
      period_profit: 0,
      integrity_warnings: [],
      existing_transactions: [],
    }),
    calculateBank: vi.fn().mockResolvedValue({
      theoretical_krw: 1000000,
      period_profit: 0,
      integrity_warnings: [],
      existing_transactions: [],
    }),
    saveUnified: vi.fn().mockResolvedValue([{ id: 999 }]),
    ...overrides,
  });

  it('계좌 B에서 확정된 계좌 A로 TRANSFER를 추가·수정·삭제하면 관련 계좌의 확정·계산 상태가 즉시 무효화된다', async () => {
    const fakeService = createFakeService();
    const { result } = renderHook(() => useSnapshotWizardEngine(fakeService));
    await waitFor(() => expect(result.current.loadingAccounts).toBe(false));

    // 계좌 1(A), 2(B), 3(C) 선택 및 모두 계산/확정 상태로 만듦
    act(() => {
      result.current.toggleAccountSelection(1);
      result.current.toggleAccountSelection(2);
      result.current.toggleAccountSelection(3);
    });
    await act(async () => {
      await result.current.calculateAccountDiff(1);
      await result.current.calculateBankDiff(2);
      await result.current.calculateBankDiff(3);
    });
    act(() => {
      result.current.handleConfirmAccount(1);
      result.current.handleConfirmAccount(2);
      result.current.handleConfirmAccount(3);
    });
    expect(result.current.accountsFormData[1].isConfirmed).toBe(true);
    expect(result.current.accountsFormData[2].isConfirmed).toBe(true);
    expect(result.current.accountsFormData[3].isConfirmed).toBe(true);

    // 계좌 2(B)에서 거래 추가 후 계좌 1(A)로의 TRANSFER 설정 -> 2와 1 모두 즉시 무효화!
    act(() => {
      result.current.addTx(2);
    });
    expect(result.current.accountsFormData[2].isConfirmed).toBe(false);
    expect(result.current.accountsFormData[2].calcResult).toBeNull();

    act(() => {
      result.current.updateTx(2, 0, 'type', 'TRANSFER');
      result.current.updateTx(2, 0, 'total_amount', '200,000');
      result.current.updateTx(2, 0, 'target_account_id', 1);
    });
    expect(result.current.accountsFormData[1].isConfirmed).toBe(false);
    expect(result.current.accountsFormData[1].calcResult).toBeNull();

    // 계좌 1(A)를 다시 계산·확정한 뒤, 계좌 2의 TRANSFER 도착 계좌를 3(C)으로 변경 -> 1과 3 모두 무효화!
    await act(async () => {
      await result.current.calculateAccountDiff(1);
    });
    act(() => {
      result.current.handleConfirmAccount(1);
    });
    expect(result.current.accountsFormData[1].isConfirmed).toBe(true);
    expect(result.current.accountsFormData[3].isConfirmed).toBe(true);

    act(() => {
      result.current.updateTx(2, 0, 'target_account_id', 3);
    });
    expect(result.current.accountsFormData[1].isConfirmed).toBe(false);
    expect(result.current.accountsFormData[1].calcResult).toBeNull();
    expect(result.current.accountsFormData[3].isConfirmed).toBe(false);
    expect(result.current.accountsFormData[3].calcResult).toBeNull();

    // 계좌 3(C)을 다시 확정 후, 계좌 2의 TRANSFER 거래 삭제 -> 계좌 3 즉시 무효화!
    await act(async () => {
      await result.current.calculateBankDiff(3);
    });
    act(() => {
      result.current.handleConfirmAccount(3);
    });
    expect(result.current.accountsFormData[3].isConfirmed).toBe(true);

    act(() => {
      result.current.removeTx(2, 0);
    });
    expect(result.current.accountsFormData[3].isConfirmed).toBe(false);
    expect(result.current.accountsFormData[3].calcResult).toBeNull();
  });

  it('잔액 변경 시 해당 계좌의 확정 상태가 즉시 무효화된다', async () => {
    const fakeService = createFakeService();
    const { result } = renderHook(() => useSnapshotWizardEngine(fakeService));
    await waitFor(() => expect(result.current.loadingAccounts).toBe(false));

    act(() => {
      result.current.toggleAccountSelection(1);
      result.current.toggleAccountSelection(2);
    });
    await act(async () => {
      await result.current.calculateAccountDiff(1);
      await result.current.calculateBankDiff(2);
    });
    act(() => {
      result.current.handleConfirmAccount(1);
      result.current.handleConfirmAccount(2);
    });

    // 증권 잔액 변경 -> isConfirmed: false, calcResult: null
    act(() => {
      result.current.updateAccData(1, { currentKrw: '999000' });
    });
    expect(result.current.accountsFormData[1].isConfirmed).toBe(false);
    expect(result.current.accountsFormData[1].calcResult).toBeNull();

    // 은행 잔액 변경 -> isConfirmed: false
    act(() => {
      result.current.updateAccData(2, { totalValuation: '1200000' });
    });
    expect(result.current.accountsFormData[2].isConfirmed).toBe(false);
  });

  it('정합성 경고 판정 및 5단계 저장 가드(canSave / step5WarningConfirmed)가 엔진 상태로 통합된다', async () => {
    const fakeService = createFakeService({
      calculateBrokerage: vi.fn().mockResolvedValue({
        diff_krw: 50000,
        diff_usd: 0,
        period_deposit: 0,
        period_profit: 50000,
        integrity_warnings: [],
        existing_transactions: [],
      }),
    });
    const { result } = renderHook(() => useSnapshotWizardEngine(fakeService));
    await waitFor(() => expect(result.current.loadingAccounts).toBe(false));

    act(() => {
      result.current.toggleAccountSelection(1);
    });
    await act(async () => {
      await result.current.calculateAccountDiff(1);
    });
    act(() => {
      result.current.handleConfirmAccount(1);
    });

    expect(result.current.hasStep5Warnings).toBe(true);
    expect(result.current.step5Warnings).toHaveLength(1);
    expect(result.current.step5WarningConfirmed).toBe(false);
    expect(result.current.canSave).toBe(false);

    act(() => {
      result.current.setStep5WarningConfirmed(true);
    });
    expect(result.current.canSave).toBe(true);

    // 거래 변경 시 step5WarningConfirmed가 자동 초기화됨
    act(() => {
      result.current.addTx(1);
    });
    expect(result.current.step5WarningConfirmed).toBe(false);
    expect(result.current.canSave).toBe(false);
  });

  it('초기 로드된 assets를 상태에 저장하고 증권계좌 신규 거래 추가·유형 전환·검증·정산/저장 페이로드에 반영한다', async () => {
    const mockAssets = [
      { id: 10, ticker: 'KRW', name: '원화 예수금', category: 'CASH', country: 'KR' },
      { id: 11, ticker: 'USD', name: '달러 예수금', category: 'CASH', country: 'US' },
      { id: 20, ticker: '005930', name: '삼성전자', category: 'EQUITY', country: 'KR' },
      { id: 21, ticker: 'AAPL', name: '애플', category: 'EQUITY', country: 'US' },
    ];
    const fakeService = createFakeService({
      fetchWizardInitData: vi.fn().mockResolvedValue({
        accounts: [
          { id: 1, name: '미래에셋증권', provider: '미래에셋', account_type: 'BROKERAGE', is_active: true, user_name: '홍길동' },
          { id: 2, name: 'KB국민은행', provider: 'KB국민', account_type: 'BANK', is_active: true, user_name: '홍길동' },
        ],
        assets: mockAssets,
        latestSnapshotDate: '2026-07-31',
        exchangeRates: [{ date: '2026-08-17', rate: 1350.0 }],
        exchangeRate: '1350.0',
      }),
    });

    const { result } = renderHook(() => useSnapshotWizardEngine(fakeService));
    await waitFor(() => expect(result.current.loadingAccounts).toBe(false));
    expect(result.current.assets).toEqual(mockAssets);

    // 4단계 진입
    act(() => {
      result.current.goToNext({ confirmed: true }); // 1 -> 3
    });
    act(() => {
      result.current.toggleAccountSelection(1);
    });
    act(() => {
      result.current.goToNext(); // 3 -> 4
    });

    // 신규 거래 추가 시 기본 현금 자산(KRW) 자동 지정
    act(() => {
      result.current.addTx(1);
    });
    expect(result.current.accountsFormData[1].newTransactions[0]).toMatchObject({
      type: 'DEPOSIT',
      asset_id: 10,
      currency: 'KRW',
    });

    // BUY 전환 시 비현금 종목(삼성전자) 자동 전환, 수량/총액 미입력 상태에서 정산 계산·확정 차단
    act(() => {
      result.current.updateTx(1, 0, 'type', 'BUY');
    });
    expect(result.current.accountsFormData[1].newTransactions[0].asset_id).toBe(20);

    let calcFail;
    await act(async () => {
      calcFail = await result.current.calculateAccountDiff(1);
    });
    expect(calcFail.ok).toBe(false);
    expect(fakeService.calculateBrokerage).not.toHaveBeenCalled();

    let confirmFail;
    act(() => {
      confirmFail = result.current.handleConfirmAccount(1);
    });
    expect(confirmFail.ok).toBe(false);

    // AAPL 선택 + 수량 2 × 단가 150.25 = 300.5 USD
    act(() => {
      result.current.updateTx(1, 0, 'asset_id', '21');
      result.current.updateTx(1, 0, 'quantity', '2');
      result.current.updateTx(1, 0, 'price', '150.25');
    });
    expect(result.current.accountsFormData[1].newTransactions[0]).toMatchObject({
      currency: 'USD',
      total_amount: '300.5',
    });

    // 2번째 거래: EXCHANGE (KRW -> USD)
    act(() => {
      result.current.addTx(1);
      result.current.updateTx(1, 1, 'type', 'EXCHANGE');
      result.current.updateTx(1, 1, 'quantity', '100');
      result.current.updateTx(1, 1, 'price', '1350');
    });

    // 정산 계산 및 저장 페이로드 검증
    await act(async () => {
      await result.current.calculateAccountDiff(1);
    });
    expect(fakeService.calculateBrokerage).toHaveBeenCalledWith(
      expect.objectContaining({
        new_transactions: [
          expect.objectContaining({
            type: 'BUY',
            asset_id: 21,
            quantity: 2,
            price: 150.25,
            total_amount: 300.5,
            currency: 'USD',
          }),
          expect.objectContaining({
            type: 'EXCHANGE',
            asset_id: 10,
            target_asset_id: 11,
            quantity: 100,
            price: 1350,
            exchange_rate: 1350,
            total_amount: 135000,
            currency: 'KRW',
          }),
        ],
      })
    );

    act(() => {
      result.current.handleConfirmAccount(1);
    });
    await act(async () => {
      await result.current.handleFinalSave();
    });
    expect(fakeService.saveUnified).toHaveBeenCalledWith(
      expect.objectContaining({
        brokerage_accounts: [
          expect.objectContaining({
            new_transactions: expect.arrayContaining([
              expect.objectContaining({ type: 'BUY', asset_id: 21, quantity: 2, price: 150.25, total_amount: 300.5 }),
              expect.objectContaining({ type: 'EXCHANGE', asset_id: 10, target_asset_id: 11, exchange_rate: 1350 }),
            ]),
          }),
        ],
      })
    );
  });
});
