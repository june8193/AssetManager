import { renderHook, act, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import { useDashboard, usePortfolioSummary } from './useDashboard';
import { installFakeFetch } from '../test/fakeHttp';
import {
  makeDashboardSummary,
  makeYearlyStats,
  makeMonthlyStats,
  makeDailyStats,
  makeDashboardSnapshots,
} from '../test/fixtures';

describe('useDashboard 훅 테스트', () => {
  let fakeHttp;

  const summary = makeDashboardSummary({
    total_valuation_krw: 11000000,
    pending_deposits_krw: 500000,
    accounts: [{ id: 1, name: '계좌1', total_valuation_krw: 11000000 }],
  });
  const yearly = makeYearlyStats([{ year: 2026, assets: 10000000, contribution: 9000000, increase: 1000000, profit: 1000000, roi: 11.11 }]);
  const monthly = makeMonthlyStats([{ month: '2026-08', assets: 10000000, contribution: 500000, increase: 500000, profit: 0, roi: 0 }]);
  const daily = makeDailyStats([{ date: '2026-08-17', assets: 10000000, contribution: 0, increase: 0, profit: 0, roi: 0 }]);
  const snapshots = makeDashboardSnapshots({
    history: [
      {
        date: '2020-01-01',
        total: 10000000,
        period_deposit: 10000000,
        index: 1000.0,
        index_change_pct: 0.0,
        index_cum_return_pct: 0.0,
        acc_1: 10000000,
      },
    ],
    accounts: [{ id: 1, name: '계좌1' }],
  });

  const setupRoutes = () => {
    fakeHttp = installFakeFetch({
      'GET /api/dashboard/summary': summary,
      'GET /api/dashboard/yearly': yearly,
      'GET /api/dashboard/monthly': monthly,
      'GET /api/dashboard/daily': daily,
      'GET /api/dashboard/snapshots': snapshots,
      'POST /api/dashboard/refresh': { status: 'success', message: '성공' },
    });
  };

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('마운트 시 대시보드 데이터를 병렬 조회하여 live 스냅샷 포인트를 병합한다', async () => {
    setupRoutes();
    const { result } = renderHook(() => useDashboard());

    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    const paths = fakeHttp.requests.map((r) => `${r.method} ${r.pathname}`);
    expect(paths).toContain('GET /api/dashboard/summary');
    expect(paths).toContain('GET /api/dashboard/yearly');
    expect(paths).toContain('GET /api/dashboard/monthly');
    expect(paths).toContain('GET /api/dashboard/daily');
    expect(paths).toContain('GET /api/dashboard/snapshots');

    expect(result.current.data.yearly).toEqual(yearly);
    expect(result.current.data.monthly).toEqual(monthly);
    expect(result.current.data.daily).toEqual(daily);
    expect(result.current.data.snapshots.history).toHaveLength(2);
    expect(result.current.data.snapshots.history[1]).toMatchObject({
      total: 11000000,
      period_deposit: 500000,
      index: 1047.62,
      index_change_pct: 4.76,
      index_cum_return_pct: 4.76,
      acc_1: 11000000,
      is_live: true,
    });
    expect(result.current.error).toBeNull();
  });

  it('refresh(true) 호출 시 /api/dashboard/refresh를 먼저 호출한 후 데이터를 다시 조회한다', async () => {
    setupRoutes();
    const { result } = renderHook(() => useDashboard());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    await act(async () => {
      const res = await result.current.refresh(true);
      expect(res).toEqual({ status: 'success', message: '성공' });
    });

    const refreshCalls = fakeHttp.requests.filter((r) => r.pathname === '/api/dashboard/refresh');
    const summaryCalls = fakeHttp.requests.filter((r) => r.pathname === '/api/dashboard/summary');
    expect(refreshCalls).toHaveLength(1);
    expect(summaryCalls).toHaveLength(2);
  });

  it('조회 실패 시 에러 상태를 설정한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/dashboard/summary': { status: 500, body: { detail: '서버 통신 장애' } },
      'GET /api/dashboard/yearly': yearly,
      'GET /api/dashboard/monthly': monthly,
      'GET /api/dashboard/daily': daily,
      'GET /api/dashboard/snapshots': snapshots,
    });

    const { result } = renderHook(() => useDashboard());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(result.current.error).toBe('서버 통신 장애');
  });

  it('usePortfolioSummary는 summary만 조회하고 yearly/monthly/daily/snapshots는 호출하지 않는다', async () => {
    setupRoutes();
    const { result } = renderHook(() => usePortfolioSummary());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(fakeHttp.requests.map((r) => r.pathname)).toEqual(['/api/dashboard/summary']);
    expect(result.current.data).toEqual(summary);

    await act(async () => {
      const res = await result.current.refresh(true);
      expect(res).toEqual({ status: 'success', message: '성공' });
    });

    expect(fakeHttp.requests.filter((r) => r.pathname === '/api/dashboard/refresh')).toHaveLength(1);
    expect(fakeHttp.requests.filter((r) => r.pathname === '/api/dashboard/summary')).toHaveLength(2);
    expect(fakeHttp.requests.filter((r) => r.pathname === '/api/dashboard/yearly')).toHaveLength(0);
  });
});
