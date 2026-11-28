import { renderHook, act, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import { useBenchmark } from './useBenchmark';
import { installFakeFetch } from '../test/fakeHttp';
import { makeBenchmarkResponse } from '../test/fixtures';

describe('useBenchmark 훅 테스트', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('마운트 시 벤치마크 데이터를 로드하고 미사용 관심종목 상태는 노출하지 않는다', async () => {
    const initialData = makeBenchmarkResponse({ portfolio: { ytd_return: 5.5 } });
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': initialData,
    });

    const { result } = renderHook(() => useBenchmark());

    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(fakeHttp.requests[0].searchParams.get('period')).toBe('YTD');
    expect(result.current.data).toEqual(initialData);
    expect(result.current).not.toHaveProperty('activeWatchlistDataset');
    expect(result.current).not.toHaveProperty('toggleWatchlistStock');
  });

  it('refresh 호출 시 실제 API 요청 완료 후 데이터를 반환하고, 실패 시 에러 상태와 함께 예외를 전파할 수 있다', async () => {
    const initialData = makeBenchmarkResponse({ portfolio: { ytd_return: 5.5 } });
    const refreshedData = makeBenchmarkResponse({ portfolio: { ytd_return: 7.2 } });

    fakeHttp = installFakeFetch({
      'GET /api/benchmark': initialData,
    });

    const { result } = renderHook(() => useBenchmark());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    fakeHttp.use('GET /api/benchmark', refreshedData);

    await act(async () => {
      const res = await result.current.refresh({ throwOnError: true });
      expect(res).toEqual(refreshedData);
    });
    expect(result.current.data).toEqual(refreshedData);

    fakeHttp.use('GET /api/benchmark', { status: 500, body: { detail: '네트워크 오류' } });

    await act(async () => {
      await expect(result.current.refresh({ throwOnError: true })).rejects.toThrow('네트워크 오류');
    });
    expect(result.current.error).toBe('네트워크 오류');
  });
});
