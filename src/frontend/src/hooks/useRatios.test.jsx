import { renderHook, act, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import { useRatios } from './useRatios';
import { installFakeFetch } from '../test/fakeHttp';
import { makeRatioTargets, makeRatioHierarchy } from '../test/fixtures';

describe('useRatios 훅 테스트', () => {
  let fakeHttp;

  const mockTargets = makeRatioTargets([{ category_name: '주식', target_percentage: 60 }]);
  const mockHierarchy = makeRatioHierarchy();

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('마운트 시 목표 비중 및 계층 구조를 조회하여 상태를 설정한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/ratios/targets': mockTargets,
      'GET /api/ratios/hierarchy': mockHierarchy,
    });

    const { result } = renderHook(() => useRatios());

    await waitFor(() => {
      expect(result.current.targets).toEqual(mockTargets);
      expect(result.current.hierarchy).toEqual(mockHierarchy);
    });

    expect(fakeHttp.requests.map((r) => r.pathname)).toEqual([
      '/api/ratios/targets',
      '/api/ratios/hierarchy',
    ]);
  });

  it('updateTargets 호출 시 목표 비중을 저장하고 목록을 재조회한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/ratios/targets': mockTargets,
      'GET /api/ratios/hierarchy': mockHierarchy,
      'POST /api/ratios/targets': { message: '성공' },
    });

    const { result } = renderHook(() => useRatios());

    await waitFor(() => {
      expect(result.current.targets).toEqual(mockTargets);
    });

    const newTargets = [{ category_name: '주식', target_percentage: 70 }];
    await act(async () => {
      await result.current.updateTargets(newTargets);
    });

    const postReq = fakeHttp.requests.find((r) => r.method === 'POST' && r.pathname === '/api/ratios/targets');
    expect(postReq.body).toEqual(newTargets);
    expect(fakeHttp.requests.filter((r) => r.method === 'GET' && r.pathname === '/api/ratios/targets')).toHaveLength(2);
  });

  it('calculateRebalancing 호출 시 리밸런싱 계산 결과를 설정한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/ratios/targets': mockTargets,
      'GET /api/ratios/hierarchy': mockHierarchy,
      'GET /api/ratios/rebalancing': { total_valuation: 1000000 },
    });

    const { result } = renderHook(() => useRatios());

    await waitFor(() => {
      expect(result.current.targets).toEqual(mockTargets);
    });

    await act(async () => {
      await result.current.calculateRebalancing(500000);
    });

    const rebalReq = fakeHttp.requests.find((r) => r.pathname === '/api/ratios/rebalancing');
    expect(rebalReq.searchParams.get('additional_cash')).toBe('500000');
    expect(result.current.rebalancing).toEqual({ total_valuation: 1000000 });
  });
});
