import { useState, useEffect, useCallback } from 'react';
import { marketService } from '../services';

/**
 * 벤치마크 지수 비교 데이터를 관리하는 뷰포트 독립 커스텀 훅
 *
 * 단일 `/api/benchmark` 엔드포인트 조회 및 실제 Promise 기반 새로고침 완료를 제공합니다.
 */
export const useBenchmark = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [period, setPeriod] = useState('YTD');

  const fetchBenchmark = useCallback(
    async (currentPeriod = period, { throwOnError = false } = {}) => {
      setLoading(true);
      try {
        const result = await marketService.getBenchmark({ period: currentPeriod });
        setData(result);
        setError(null);
        return result;
      } catch (err) {
        const message = err?.message || '벤치마크 데이터를 가져오는데 실패했습니다.';
        setError(message);
        if (throwOnError) {
          throw err instanceof Error ? err : new Error(message);
        }
        return null;
      } finally {
        setLoading(false);
      }
    },
    [period]
  );

  useEffect(() => {
    fetchBenchmark(period);
  }, [fetchBenchmark, period]);

  const refresh = useCallback(
    (options) => fetchBenchmark(period, options),
    [fetchBenchmark, period]
  );

  return {
    data,
    loading,
    error,
    period,
    setPeriod,
    refresh,
  };
};
