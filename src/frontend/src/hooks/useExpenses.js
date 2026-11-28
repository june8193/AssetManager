import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { expenseService } from '../services/expenseService';
import {
  EXPENSE_PAGE_SIZE,
  buildRecentMonthOptions,
  resolvePresetRange,
  buildExpenseStatsParams,
  buildExpenseListParams,
} from '../utils/expenseDomain';

/**
 * 데스크톱과 모바일 지출 화면이 공유하는 기간 동기화·원장 조회·페이징·통계 동기화 훅입니다.
 *
 * 초기 진입 시 기준월이 비어 있으면 통계 API(`getStats`)에서 반환된 기준월을 먼저 확정한 뒤
 * 동일한 기준월 범위로 원장(`getExpenses`)을 조회하고, 상태 동기화로 인한 중복 재조회를 방지합니다.
 */
export function useExpenses() {
  const [selectedOwner, setSelectedOwner] = useState('전체');
  const [startMonth, setStartMonth] = useState('');
  const [endMonth, setEndMonth] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedPaymentMethod, setSelectedPaymentMethod] = useState('');
  const [selectedExcludedFilter, setSelectedExcludedFilter] = useState('all');
  const [searchKeyword, setSearchKeyword] = useState('');

  const [stats, setStats] = useState(null);
  const [expenses, setExpenses] = useState([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState(null);

  const monthOptions = useMemo(() => buildRecentMonthOptions(24), []);
  const skipNextFetchRef = useRef(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const statsParams = buildExpenseStatsParams({
        startMonth,
        endMonth,
        owner: selectedOwner,
      });

      const statsData = await expenseService.getStats(statsParams);
      setStats(statsData);

      const resolvedStart = startMonth || statsData?.start_month || '';
      const resolvedEnd = endMonth || statsData?.end_month || '';

      if ((!startMonth && resolvedStart) || (!endMonth && resolvedEnd)) {
        skipNextFetchRef.current = true;
        if (!startMonth && resolvedStart) setStartMonth(resolvedStart);
        if (!endMonth && resolvedEnd) setEndMonth(resolvedEnd);
      }

      const expenseParams = buildExpenseListParams({
        startMonth: resolvedStart,
        endMonth: resolvedEnd,
        owner: selectedOwner,
        categoryId: selectedCategory,
        paymentMethodId: selectedPaymentMethod,
        excludedFilter: selectedExcludedFilter,
        searchKeyword,
        limit: EXPENSE_PAGE_SIZE,
        offset: 0,
      });

      const expenseList = await expenseService.getExpenses(expenseParams);
      const items = expenseList || [];
      setExpenses(items);
      setHasMore(items.length >= EXPENSE_PAGE_SIZE);
      return { stats: statsData, expenses: items };
    } catch (err) {
      setError(err.message || '지출 데이터를 불러오는 중 오류가 발생했습니다.');
      throw err;
    } finally {
      setLoading(false);
    }
  }, [
    startMonth,
    endMonth,
    selectedOwner,
    selectedCategory,
    selectedPaymentMethod,
    selectedExcludedFilter,
    searchKeyword,
  ]);

  useEffect(() => {
    if (skipNextFetchRef.current) {
      skipNextFetchRef.current = false;
      return;
    }
    fetchData().catch(() => {});
  }, [fetchData]);

  const loadMore = useCallback(async () => {
    if (loadingMore || !hasMore) return;
    setLoadingMore(true);
    try {
      const expenseParams = buildExpenseListParams({
        startMonth: startMonth || stats?.start_month || '',
        endMonth: endMonth || stats?.end_month || '',
        owner: selectedOwner,
        categoryId: selectedCategory,
        paymentMethodId: selectedPaymentMethod,
        excludedFilter: selectedExcludedFilter,
        searchKeyword,
        limit: EXPENSE_PAGE_SIZE,
        offset: expenses.length,
      });

      const nextList = await expenseService.getExpenses(expenseParams);
      const nextItems = nextList || [];
      if (nextItems.length > 0) {
        setExpenses((prev) => [...prev, ...nextItems]);
        setHasMore(nextItems.length >= EXPENSE_PAGE_SIZE);
      } else {
        setHasMore(false);
      }
    } finally {
      setLoadingMore(false);
    }
  }, [
    loadingMore,
    hasMore,
    startMonth,
    endMonth,
    stats,
    selectedOwner,
    selectedCategory,
    selectedPaymentMethod,
    selectedExcludedFilter,
    searchKeyword,
    expenses.length,
  ]);

  const refreshStats = useCallback(async () => {
    const statsParams = buildExpenseStatsParams({
      startMonth: startMonth || stats?.start_month || '',
      endMonth: endMonth || stats?.end_month || '',
      owner: selectedOwner,
    });
    const newStats = await expenseService.getStats(statsParams);
    setStats(newStats);
    return newStats;
  }, [startMonth, endMonth, stats, selectedOwner]);

  const applyPreset = useCallback(
    (presetId) => {
      const baseEnd = endMonth || stats?.end_month || monthOptions[0];
      const range = resolvePresetRange(presetId, baseEnd);
      skipNextFetchRef.current = false;
      setStartMonth(range.startMonth);
      setEndMonth(range.endMonth);
      return range;
    },
    [endMonth, stats, monthOptions]
  );

  const applyPeriod = useCallback((nextStart, nextEnd) => {
    skipNextFetchRef.current = false;
    setStartMonth(nextStart);
    setEndMonth(nextEnd);
  }, []);

  return {
    // 필터 상태 및 세터
    selectedOwner,
    setSelectedOwner,
    startMonth,
    setStartMonth,
    endMonth,
    setEndMonth,
    selectedCategory,
    setSelectedCategory,
    selectedPaymentMethod,
    setSelectedPaymentMethod,
    selectedExcludedFilter,
    setSelectedExcludedFilter,
    searchKeyword,
    setSearchKeyword,
    monthOptions,
    // 데이터 및 로딩 상태
    stats,
    expenses,
    setExpenses,
    hasMore,
    loading,
    loadingMore,
    error,
    // 액션
    fetchData,
    loadMore,
    refreshStats,
    applyPreset,
    applyPeriod,
  };
}
