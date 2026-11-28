import { describe, it, expect, afterEach } from 'vitest';
import { renderHook, act, waitFor } from '@testing-library/react';
import { useExpenses } from './useExpenses';
import { installFakeFetch } from '../test/fakeHttp';
import { makeExpenseStats, makeExpenses } from '../test/fixtures';

describe('useExpenses', () => {
  let fakeHttp;

  const mockStats = makeExpenseStats({
    start_month: '2026-08',
    end_month: '2026-08',
    period_total: 100000,
  });
  const mockExpenses = makeExpenses();

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('초기 진입 시 통계 기준월을 먼저 확정한 뒤 동일한 기간으로 거래를 조회하고 중복 호출하지 않아야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/expenses/stats': mockStats,
      'GET /api/expenses': mockExpenses,
    });

    const { result } = renderHook(() => useExpenses());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    const statsReqs = fakeHttp.requests.filter((r) => r.pathname === '/api/expenses/stats');
    const expReqs = fakeHttp.requests.filter((r) => r.pathname === '/api/expenses');

    expect(statsReqs).toHaveLength(1);
    expect(expReqs).toHaveLength(1);
    expect(expReqs[0].searchParams.get('limit')).toBe('100');
    expect(expReqs[0].searchParams.get('offset')).toBe('0');
    expect(expReqs[0].searchParams.get('start_month')).toBe('2026-08');
    expect(expReqs[0].searchParams.get('end_month')).toBe('2026-08');
    expect(result.current.startMonth).toBe('2026-08');
    expect(result.current.endMonth).toBe('2026-08');
    expect(result.current.expenses).toEqual(mockExpenses);
  });

  it('프리셋 변경 시 기준 종료월 기준으로 기간을 역산해 통계와 거래를 재조회해야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/expenses/stats': mockStats,
      'GET /api/expenses': mockExpenses,
    });

    const { result } = renderHook(() => useExpenses());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    fakeHttp.reset();

    await act(async () => {
      result.current.applyPreset('3m');
    });

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses/stats')).toBe(true);
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses')).toBe(true);
    });

    const statsReq = fakeHttp.requests.find((r) => r.pathname === '/api/expenses/stats');
    const expReq = fakeHttp.requests.find((r) => r.pathname === '/api/expenses');
    expect(statsReq.searchParams.get('start_month')).toBe('2026-06');
    expect(statsReq.searchParams.get('end_month')).toBe('2026-08');
    expect(expReq.searchParams.get('start_month')).toBe('2026-06');
    expect(expReq.searchParams.get('end_month')).toBe('2026-08');
  });

  it('loadMore 호출 시 현재 건수를 offset으로 추가 페이지를 누적 조회해야 한다', async () => {
    const firstPage = Array.from({ length: 100 }, (_, i) => ({ id: i + 1, merchant: `M${i}` }));
    const secondPage = [{ id: 101, merchant: 'M100' }];

    fakeHttp = installFakeFetch({
      'GET /api/expenses/stats': mockStats,
      'GET /api/expenses': (req) => {
        const offset = req.searchParams.get('offset');
        return offset === '100' ? secondPage : firstPage;
      },
    });

    const { result } = renderHook(() => useExpenses());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.hasMore).toBe(true);

    await act(async () => {
      await result.current.loadMore();
    });

    const lastExpReq = fakeHttp.requests.filter((r) => r.pathname === '/api/expenses').at(-1);
    expect(lastExpReq.searchParams.get('offset')).toBe('100');
    expect(result.current.expenses).toHaveLength(101);
    expect(result.current.hasMore).toBe(false);
  });
});
