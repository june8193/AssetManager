import { useState, useEffect, useCallback } from 'react';
import { dashboardService } from '../services';
import { buildLiveAssetSnapshots } from '../utils/chartSeriesBuilder';

const useAsyncDashboardSlice = (fetcher) => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(
    async (force = false) => {
      setLoading(true);
      try {
        let refreshResult = null;
        if (force) {
          try {
            refreshResult = await dashboardService.refresh();
          } catch {
            throw new Error('시세를 새로고침하는 중 오류가 발생했습니다.');
          }
        }

        const nextData = await fetcher();
        setData(nextData);
        setError(null);
        return refreshResult;
      } catch (err) {
        setError(err.message || '데이터를 가져오는데 실패했습니다.');
        throw err;
      } finally {
        setLoading(false);
      }
    },
    [fetcher]
  );

  useEffect(() => {
    load().catch(() => {});
  }, [load]);

  return { data, loading, error, refresh: load };
};

const fetchFullDashboardPayload = async () => {
  const [summary, yearly, monthly, daily, snapshots] = await Promise.all([
    dashboardService.getSummary(),
    dashboardService.getYearly(),
    dashboardService.getMonthly(),
    dashboardService.getDaily({ all: true }),
    dashboardService.getSnapshots({ all: true }),
  ]);

  const liveSnapshots = buildLiveAssetSnapshots(snapshots, summary);
  return { ...summary, yearly, monthly, daily, snapshots: liveSnapshots };
};

const fetchPortfolioSummaryPayload = async () => dashboardService.getSummary();

/**
 * 대시보드 전체 데이터(요약 + 성과 히스토리 + 스냅샷)를 조회하고 새로고침하는 커스텀 훅
 */
export const useDashboard = () => useAsyncDashboardSlice(fetchFullDashboardPayload);

/**
 * 보유자산 현황(계좌별 잔고·평가액) 슬라이스만 단독 조회하는 경량 훅
 * 불필요한 성과 히스토리(yearly/monthly/daily/snapshots) API를 호출하지 않습니다.
 */
export const usePortfolioSummary = () => useAsyncDashboardSlice(fetchPortfolioSummaryPayload);
