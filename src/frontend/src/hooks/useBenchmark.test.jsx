import { renderHook, act, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { useBenchmark } from './useBenchmark';
import { marketService } from '../services';

vi.mock('../services', () => ({
  marketService: {
    getBenchmark: vi.fn(),
  },
}));

describe('useBenchmark 훅 테스트', () => {
  const mockBenchmarkData = {
    portfolio: { ytd_return: 5.5 },
    indices: {},
    chart: { labels: [], datasets: [] },
  };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(marketService.getBenchmark).mockResolvedValue(mockBenchmarkData);
  });

  it('마운트 시 marketService.getBenchmark를 호출하여 벤치마크 데이터를 로드하고 미사용 관심종목 상태는 노출하지 않는다', async () => {
    const { result } = renderHook(() => useBenchmark());

    expect(result.current.loading).toBe(true);

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    expect(marketService.getBenchmark).toHaveBeenCalledWith({ period: 'YTD' });
    expect(result.current.data).toEqual(mockBenchmarkData);
    expect(result.current).not.toHaveProperty('activeWatchlistDataset');
    expect(result.current).not.toHaveProperty('toggleWatchlistStock');
  });

  it('refresh 호출 시 실제 API 요청 완료 후 데이터를 반환하고, 실패 시 에러 상태와 함께 예외를 전파할 수 있다', async () => {
    const { result } = renderHook(() => useBenchmark());

    await waitFor(() => {
      expect(result.current.loading).toBe(false);
    });

    const refreshedData = { ...mockBenchmarkData, portfolio: { ytd_return: 7.2 } };
    vi.mocked(marketService.getBenchmark).mockResolvedValueOnce(refreshedData);

    await act(async () => {
      const res = await result.current.refresh({ throwOnError: true });
      expect(res).toEqual(refreshedData);
    });
    expect(result.current.data).toEqual(refreshedData);

    vi.mocked(marketService.getBenchmark).mockRejectedValueOnce(new Error('네트워크 오류'));

    await act(async () => {
      await expect(result.current.refresh({ throwOnError: true })).rejects.toThrow('네트워크 오류');
    });
    expect(result.current.error).toBe('네트워크 오류');
  });
});
