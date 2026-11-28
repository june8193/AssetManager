import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act, waitFor } from '@testing-library/react';
import { useExpenses } from './useExpenses';
import { expenseService } from '../services/expenseService';

vi.mock('../services/expenseService', () => ({
  expenseService: {
    getStats: vi.fn(),
    getExpenses: vi.fn(),
    updateExpense: vi.fn(),
    deleteExpense: vi.fn(),
  },
}));

const mockStats = {
  start_month: '2026-08',
  end_month: '2026-08',
  period_total: 100000,
};

const mockExpenses = [
  { id: 1, merchant: '스타벅스', amount: 5000, category_id: 1, category_name: '식비', is_excluded: false },
];

describe('useExpenses', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    expenseService.getStats.mockResolvedValue(mockStats);
    expenseService.getExpenses.mockResolvedValue(mockExpenses);
  });

  it('초기 진입 시 통계 기준월을 먼저 확정한 뒤 동일한 기간으로 거래를 조회하고 중복 호출하지 않아야 한다', async () => {
    const { result } = renderHook(() => useExpenses());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(expenseService.getStats).toHaveBeenCalledTimes(1);
    expect(expenseService.getStats).toHaveBeenCalledWith({});
    expect(expenseService.getExpenses).toHaveBeenCalledTimes(1);
    expect(expenseService.getExpenses).toHaveBeenCalledWith({
      limit: 100,
      offset: 0,
      start_month: '2026-08',
      end_month: '2026-08',
    });
    expect(result.current.startMonth).toBe('2026-08');
    expect(result.current.endMonth).toBe('2026-08');
    expect(result.current.expenses).toEqual(mockExpenses);
  });

  it('프리셋 변경 시 기준 종료월 기준으로 기간을 역산해 통계와 거래를 재조회해야 한다', async () => {
    const { result } = renderHook(() => useExpenses());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    vi.clearAllMocks();

    await act(async () => {
      result.current.applyPreset('3m');
    });

    await waitFor(() => {
      expect(expenseService.getStats).toHaveBeenCalledTimes(1);
    });

    expect(expenseService.getStats).toHaveBeenCalledWith({
      start_month: '2026-06',
      end_month: '2026-08',
    });
    expect(expenseService.getExpenses).toHaveBeenCalledWith({
      limit: 100,
      offset: 0,
      start_month: '2026-06',
      end_month: '2026-08',
    });
  });

  it('loadMore 호출 시 현재 건수를 offset으로 추가 페이지를 누적 조회해야 한다', async () => {
    const firstPage = Array.from({ length: 100 }, (_, i) => ({ id: i + 1, merchant: `M${i}` }));
    const secondPage = [{ id: 101, merchant: 'M100' }];
    expenseService.getExpenses.mockResolvedValueOnce(firstPage).mockResolvedValueOnce(secondPage);

    const { result } = renderHook(() => useExpenses());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.hasMore).toBe(true);

    await act(async () => {
      await result.current.loadMore();
    });

    expect(expenseService.getExpenses).toHaveBeenLastCalledWith({
      limit: 100,
      offset: 100,
      start_month: '2026-08',
      end_month: '2026-08',
    });
    expect(result.current.expenses).toHaveLength(101);
    expect(result.current.hasMore).toBe(false);
  });
});
