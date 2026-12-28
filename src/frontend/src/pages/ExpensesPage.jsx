import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Receipt,
  UploadCloud,
  CreditCard,
  Tag,
  TrendingUp,
  TrendingDown,
  Minus,
  Search,
  Filter,
  Trash2,
  AlertCircle,
  RotateCcw,
  CheckSquare,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  Legend,
  ReferenceLine,
} from 'recharts';
import { expenseService } from '../services/expenseService';
import useFormatters from '../hooks/useFormatters';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { useConfirm } from '../contexts/ConfirmContext';
import { useExpenses } from '../hooks/useExpenses';
import { EXPENSE_OWNER_OPTIONS } from '../utils/expenseDomain';
import ExpensePeriodSelector from '../components/ExpensePeriodSelector';
import ExpenseUploadModal from '../components/ExpenseUploadModal';
import PaymentMethodsModal from '../components/PaymentMethodsModal';
import ExpenseCategoriesModal from '../components/ExpenseCategoriesModal';
import ExpenseRulesModal from '../components/ExpenseRulesModal';
import PageShell from '../components/layout/PageShell';
import PageHeader from '../components/layout/PageHeader';

const OWNER_OPTIONS = EXPENSE_OWNER_OPTIONS;

/**
 * 지출 모니터링 대시보드 및 상세 거래 원장 관리 메인 페이지입니다.
 */
export default function ExpensesPage() {
  const { formatCurrency, isMasked } = useFormatters();
  const { isViewer } = useAuth();
  const { toast } = useToast();
  const { confirm } = useConfirm();
  const {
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
    stats,
    expenses,
    setExpenses,
    hasMore,
    loading,
    loadingMore,
    error,
    fetchData,
    loadMore,
    refreshStats,
  } = useExpenses();

  // 마스터 데이터 상태
  const [categories, setCategories] = useState([]);
  const [paymentMethods, setPaymentMethods] = useState([]);

  // 모달 제어 상태
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [isPaymentMethodsOpen, setIsPaymentMethodsOpen] = useState(false);
  const [isCategoriesOpen, setIsCategoriesOpen] = useState(false);
  const [isRulesOpen, setIsRulesOpen] = useState(false);

  // 마스터 데이터(카테고리, 결제수단) 조회
  const fetchMasters = useCallback(async () => {
    try {
      const [catList, pmList] = await Promise.all([
        expenseService.getCategories(),
        expenseService.getPaymentMethods(),
      ]);
      setCategories(catList || []);
      setPaymentMethods(pmList || []);
    } catch (err) {
      console.error('마스터 정보 조회 실패:', err);
    }
  }, []);

  // 거래 내역 더보기 (100건 단위 페이징)
  const handleLoadMore = async () => {
    try {
      await loadMore();
    } catch (err) {
      toast.error(`거래 추가 로드 실패: ${err.message}`);
    }
  };

  // 최초 로드 시 마스터 조회
  useEffect(() => {
    fetchMasters();
  }, [fetchMasters]);

  // 인라인 카테고리 수정 핸들러
  const handleCategoryChange = async (expenseId, newCategoryId) => {
    try {
      const catId = newCategoryId ? Number(newCategoryId) : null;
      await expenseService.updateExpense(expenseId, { category_id: catId });

      // 로컬 상태 즉시 갱신
      const matchedCat = categories.find((c) => c.id === catId);
      setExpenses((prev) =>
        prev.map((item) =>
          item.id === expenseId
            ? { ...item, category_id: catId, category_name: matchedCat ? matchedCat.name : '미분류' }
            : item
        )
      );

      // 대시보드 통계 새로고침
      await refreshStats();
    } catch (err) {
      toast.error(`카테고리 변경 실패: ${err.message}`);
    }
  };

  // 인라인 통계 제외 여부 토글 핸들러
  const handleExcludedToggle = async (expenseId, currentExcluded) => {
    try {
      const nextExcluded = !currentExcluded;
      await expenseService.updateExpense(expenseId, { is_excluded: nextExcluded });

      setExpenses((prev) =>
        prev.map((item) =>
          item.id === expenseId ? { ...item, is_excluded: nextExcluded } : item
        )
      );

      // 대시보드 통계 새로고침
      await refreshStats();
    } catch (err) {
      toast.error(`통계 제외 설정 실패: ${err.message}`);
    }
  };

  // 다중 선택 상태 (거래 ID Array)
  const [selectedIds, setSelectedIds] = useState([]);

  useEffect(() => {
    setSelectedIds([]);
  }, [
    startMonth,
    endMonth,
    selectedOwner,
    selectedCategory,
    selectedPaymentMethod,
    selectedExcludedFilter,
    searchKeyword,
  ]);

  // 단일 거래 삭제 핸들러
  const handleDeleteExpense = async (expenseId) => {
    const confirmed = await confirm({
      title: '지출 내역 삭제',
      message: '해당 지출 내역을 삭제하시겠습니까?',
      confirmLabel: '삭제',
      destructive: true,
    });
    if (!confirmed) return;

    try {
      await expenseService.deleteExpense(expenseId);
      setExpenses((prev) => prev.filter((item) => item.id !== expenseId));
      setSelectedIds((prev) => prev.filter((id) => id !== expenseId));

      // 통계 새로고침
      await refreshStats();
    } catch (err) {
      toast.error(`거래 삭제 실패: ${err.message}`);
    }
  };

  // 개별 행 선택 토글
  const handleToggleSelectRow = (expenseId) => {
    setSelectedIds((prev) =>
      prev.includes(expenseId) ? prev.filter((id) => id !== expenseId) : [...prev, expenseId]
    );
  };

  // 현재 표시 목록 전체 선택/해제 토글
  const handleToggleSelectAll = () => {
    if (expenses.length === 0) return;
    const allIds = expenses.map((item) => item.id);
    const isAllSelected = allIds.every((id) => selectedIds.includes(id));
    if (isAllSelected) {
      setSelectedIds([]);
    } else {
      setSelectedIds(allIds);
    }
  };

  // 선택 항목 일괄 삭제 핸들러
  const handleBulkDelete = async () => {
    if (selectedIds.length === 0) return;
    const confirmed = await confirm({
      title: '지출 내역 일괄 삭제',
      message: `선택한 ${selectedIds.length}건의 지출 내역을 일괄 삭제하시겠습니까?`,
      confirmLabel: '삭제',
      destructive: true,
    });
    if (!confirmed) {
      return;
    }

    try {
      await expenseService.bulkDeleteExpenses(selectedIds);
      setSelectedIds([]);
      // 목록 및 통계 새로고침
      await fetchData();
    } catch (err) {
      toast.error(`일괄 삭제 실패: ${err.message}`);
    }
  };

  // 결제수단 표시명 헬퍼 (별칭 우선, 없으면 '소유주 기관명')
  const getPaymentMethodLabel = (pm) => pm.alias || `${pm.owner} ${pm.institution}`;

  // 상단 소유주 탭에 연동된 결제수단 목록
  const filteredPaymentMethods = useMemo(() => {
    if (!selectedOwner || selectedOwner === '전체') return paymentMethods;
    return paymentMethods.filter((pm) => pm.owner === selectedOwner);
  }, [paymentMethods, selectedOwner]);

  // 상단 결제수단 요약 카드 클릭 토글 핸들러
  const handlePaymentMethodCardClick = (pmId) => {
    if (!pmId) return;
    setSelectedPaymentMethod((prev) => (String(prev) === String(pmId) ? '' : String(pmId)));
  };

  // 상단 소유주 탭 변경 시 결제수단 필터 정합성 유지 핸들러
  const handleOwnerChange = (newOwner) => {
    setSelectedOwner(newOwner);
    if (selectedPaymentMethod && newOwner !== '전체') {
      const currentPm = paymentMethods.find((pm) => String(pm.id) === String(selectedPaymentMethod));
      if (currentPm && currentPm.owner !== newOwner) {
        setSelectedPaymentMethod('');
      }
    }
  };

  // 소유주 변경 시 선택된 결제수단 불일치 자동 초기화 (동기화 보장)
  useEffect(() => {
    if (selectedPaymentMethod && selectedOwner && selectedOwner !== '전체') {
      const currentPm = paymentMethods.find((pm) => String(pm.id) === String(selectedPaymentMethod));
      if (currentPm && currentPm.owner !== selectedOwner) {
        setSelectedPaymentMethod('');
      }
    }
  }, [selectedOwner, selectedPaymentMethod, paymentMethods]);

  // 현재 조건 전체 삭제 핸들러 (연월, 소유자, 결제수단 필터 조건 기준)
  const handleClearFiltered = async () => {
    const ym = startMonth || stats?.start_month || stats?.year_month;
    const matchedPm = paymentMethods.find((pm) => String(pm.id) === String(selectedPaymentMethod));
    const conditionDesc = [
      ym ? `${ym}월` : '',
      selectedOwner && selectedOwner !== '전체' ? selectedOwner : '',
      matchedPm ? getPaymentMethodLabel(matchedPm) : '',
    ]
      .filter(Boolean)
      .join(' / ');

    const confirmMsg = `${conditionDesc ? `[${conditionDesc}] ` : ''}해당 조건 거래 전체를 삭제하시겠습니까?\n이 작업은 되돌릴 수 없습니다.`;
    const confirmed = await confirm({
      title: '조건부 전체 삭제',
      message: confirmMsg,
      confirmLabel: '삭제',
      destructive: true,
    });
    if (!confirmed) {
      return;
    }

    try {
      const clearParams = {};
      if (ym) clearParams.year_month = ym;
      if (selectedOwner && selectedOwner !== '전체') clearParams.owner = selectedOwner;
      if (selectedPaymentMethod) clearParams.payment_method_id = Number(selectedPaymentMethod);

      await expenseService.clearExpenses(clearParams);
      setSelectedIds([]);
      // 목록 및 통계 새로고침
      await fetchData();
    } catch (err) {
      toast.error(`조건부 전체 삭제 실패: ${err.message}`);
    }
  };

  // 모달 작업 완료 시 콜백
  const handleUploadSuccess = () => {
    setIsUploadOpen(false);
    fetchData();
  };

  const handleMasterSuccess = () => {
    fetchMasters();
    fetchData();
  };

  const handleRulesSuccess = () => {
    fetchMasters();
    fetchData();
  };


  // 날짜 포맷팅 헬퍼
  const formatDateTime = (dtStr) => {
    if (!dtStr) return '-';
    try {
      const dt = new Date(dtStr);
      if (isNaN(dt.getTime())) return dtStr;
      const y = dt.getFullYear();
      const m = String(dt.getMonth() + 1).padStart(2, '0');
      const d = String(dt.getDate()).padStart(2, '0');
      const hh = String(dt.getHours()).padStart(2, '0');
      const mm = String(dt.getMinutes()).padStart(2, '0');
      return `${y}.${m}.${d} ${hh}:${mm}`;
    } catch {
      return dtStr;
    }
  };

  return (
    <PageShell>
      <PageHeader
        title="지출 관리"
        description="월별 지출 추이 및 카드/통장 거래 원장을 모니터링합니다."
        actions={
          <>
            {/* 소유주 탭 버튼 그룹 */}
            <div className="inline-flex rounded-lg border border-slate-200/80 bg-slate-100 p-1">
              {OWNER_OPTIONS.map((owner) => (
                <button
                  key={owner}
                  type="button"
                  onClick={() => handleOwnerChange(owner)}
                  className={`px-3 py-1.5 rounded-md text-xs font-semibold transition-colors ${
                    selectedOwner === owner
                      ? 'bg-white text-blue-700 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {owner}
                </button>
              ))}
            </div>

            {!isViewer && (
              <>
                <div className="h-5 w-px bg-slate-200 hidden sm:block" />
                <button
                  type="button"
                  onClick={() => setIsUploadOpen(true)}
                  className="flex items-center gap-1.5 px-3 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors"
                >
                  <UploadCloud size={15} />
                  <span>명세서 업로드</span>
                </button>
                <button
                  type="button"
                  onClick={() => setIsPaymentMethodsOpen(true)}
                  className="flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 text-slate-700 border border-slate-200/80 rounded-lg text-xs font-semibold shadow-xs transition-colors"
                >
                  <CreditCard size={15} />
                  <span>결제수단 관리</span>
                </button>
                <button
                  type="button"
                  onClick={() => setIsCategoriesOpen(true)}
                  className="flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 text-slate-700 border border-slate-200/80 rounded-lg text-xs font-semibold shadow-xs transition-colors"
                >
                  <Tag size={15} />
                  <span>카테고리 관리</span>
                </button>
                <button
                  type="button"
                  onClick={() => setIsRulesOpen(true)}
                  className="flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 text-slate-700 border border-slate-200/80 rounded-lg text-xs font-semibold shadow-xs transition-colors"
                >
                  <Filter size={15} />
                  <span>자동분류 규칙</span>
                </button>
              </>
            )}
          </>
        }
      />

      {/* 에러 알림 배너 */}
      {error && (
        <div className="p-4 bg-rose-50 border border-rose-200 rounded-xl text-rose-700 flex items-center gap-2.5 text-sm">
          <AlertCircle size={18} className="flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* 2. 공통 기간 선택기 툴바 및 상단 KPI 카드 섹션 */}
      <div className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <ExpensePeriodSelector
            startMonth={startMonth}
            endMonth={endMonth}
            onChange={({ startMonth: s, endMonth: e }) => {
              setStartMonth(s);
              setEndMonth(e);
            }}
            monthOptions={monthOptions}
          />
          {stats && (
            <span className="text-xs text-slate-400 self-end sm:self-center">
              {selectedOwner === '전체' ? '가구 전체' : `${selectedOwner} 단독`} 집계 기준
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* KPI 1: 당월/선택기간 총지출 */}
          <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col justify-between">
            <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
              <span>{stats?.period_months > 1 ? '총 지출' : '당월 총지출'}</span>
              <span className="px-2 py-0.5 bg-blue-50 text-blue-600 rounded-full text-[11px] font-semibold">
                {stats?.start_month === stats?.end_month
                  ? stats?.start_month || startMonth
                  : `${stats?.start_month} ~ ${stats?.end_month}`}
              </span>
            </div>
            <div className="mt-3">
              <div className="text-2xl font-bold tabular-nums text-slate-900 tracking-tight">
                {stats ? formatCurrency(stats.period_total ?? stats.current_total) : '-'}
              </div>
            </div>
            <div className="mt-2 text-xs tabular-nums text-slate-400">
              직전 동기간: {stats ? formatCurrency(stats.prev_period_total ?? stats.prev_total) : '-'}
            </div>
          </div>

          {/* KPI 2: 월평균 지출 (신규!) */}
          <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col justify-between">
            <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
              <span>월평균 지출</span>
              <span className="px-2 py-0.5 bg-indigo-50 text-indigo-600 rounded-full text-[11px] font-semibold tabular-nums">
                {stats ? `${stats.period_months || 1}개월 평균` : '월평균'}
              </span>
            </div>
            <div className="mt-3">
              <div className="text-2xl font-bold tabular-nums text-slate-900 tracking-tight">
                {stats ? formatCurrency(stats.monthly_average) : '-'}
              </div>
            </div>
            <div className="mt-2 text-xs text-slate-400">
              선택 기간 균등 환산 기준
            </div>
          </div>

          {/* KPI 3: 전기간 대비 증감 (MoM) */}
          <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col justify-between">
            <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
              <span>{stats?.period_months > 1 ? '전기간 대비' : '전월 대비 (MoM)'}</span>
              {stats && (
                <span
                  className={`inline-flex items-center gap-0.5 text-xs font-bold tabular-nums px-2 py-0.5 rounded-full ${
                    (stats.prev_period_change_rate ?? stats.mom_change_rate) > 0
                      ? 'bg-rose-50 text-rose-600'
                      : (stats.prev_period_change_rate ?? stats.mom_change_rate) < 0
                      ? 'bg-emerald-50 text-emerald-600'
                      : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {(stats.prev_period_change_rate ?? stats.mom_change_rate) > 0 ? (
                    <TrendingUp size={12} />
                  ) : (stats.prev_period_change_rate ?? stats.mom_change_rate) < 0 ? (
                    <TrendingDown size={12} />
                  ) : (
                    <Minus size={12} />
                  )}
                  {(stats.prev_period_change_rate ?? stats.mom_change_rate) > 0
                    ? `+${Number(stats.prev_period_change_rate ?? stats.mom_change_rate).toFixed(1)}%`
                    : `${Number(stats.prev_period_change_rate ?? stats.mom_change_rate).toFixed(1)}%`}
                </span>
              )}
            </div>
            <div className="mt-3">
              <div className="text-2xl font-bold tabular-nums text-slate-900 tracking-tight">
                {stats ? (
                  (stats.prev_period_change_amount ?? stats.mom_change_amount) > 0 ? (
                    <span className="text-rose-600">
                      +{formatCurrency(stats.prev_period_change_amount ?? stats.mom_change_amount)}
                    </span>
                  ) : (stats.prev_period_change_amount ?? stats.mom_change_amount) < 0 ? (
                    <span className="text-emerald-600">
                      {formatCurrency(stats.prev_period_change_amount ?? stats.mom_change_amount)}
                    </span>
                  ) : (
                    <span>0원</span>
                  )
                ) : (
                  '-'
                )}
              </div>
            </div>
            <div className="mt-2 text-xs text-slate-400">
              {(stats?.prev_period_change_amount ?? stats?.mom_change_amount) > 0
                ? '전기간 대비 지출 증가'
                : '전기간 대비 지출 절약'}
            </div>
          </div>

          {/* KPI 4: 통계 제외 총액 */}
          <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col justify-between">
            <div className="flex items-center justify-between text-slate-500 text-xs font-medium">
              <span>통계 제외 총액</span>
              <span className="px-2 py-0.5 bg-slate-100 text-slate-500 rounded-full text-[11px]">
                이중집계 방지
              </span>
            </div>
            <div className="mt-3">
              <div className="text-2xl font-bold tabular-nums text-slate-500 tracking-tight">
                {stats ? formatCurrency(stats.excluded_total) : '-'}
              </div>
            </div>
            <div className="mt-2 text-xs text-slate-400">
              카드대금·내부이체 등 합산 제외
            </div>
          </div>
        </div>
      </div>

      {/* 3. 시각화 차트 섹션: 월별 추이 바차트 & 카테고리 비중 도넛차트 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* 월별 지출 추이 바차트 (2컬럼 차지) */}
        <div className="lg:col-span-2 bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-base font-bold text-slate-800">
              월별 지출 추이 {stats?.period_months ? `(${stats.period_months}개월)` : ''}
            </h2>
            <span className="text-xs text-slate-400 font-mono">단위: 원</span>
          </div>

          <div className="h-64 w-full">
            {stats?.monthly_trends && stats.monthly_trends.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stats.monthly_trends} margin={{ top: 10, right: 10, left: 10, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#F1F5F9" />
                  <XAxis
                    dataKey="year_month"
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    tickLine={false}
                    axisLine={{ stroke: '#E2E8F0' }}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: '#64748B' }}
                    tickLine={false}
                    axisLine={{ stroke: '#E2E8F0' }}
                    tickFormatter={(val) => (isMasked ? '***' : `${Math.round(val / 10000)}만`)}
                  />
                  <Tooltip
                    formatter={(val) => [formatCurrency(val), '총지출']}
                    labelFormatter={(label) => `${label} 정산`}
                    contentStyle={{ borderRadius: '8px', border: '1px solid #E2E8F0', fontSize: '12px' }}
                  />
                  {stats.monthly_average > 0 && (
                    <ReferenceLine
                      y={stats.monthly_average}
                      stroke="#EF4444"
                      strokeDasharray="3 3"
                      label={{ value: '월평균', fill: '#EF4444', fontSize: 10, position: 'insideTopRight' }}
                    />
                  )}
                  <Bar dataKey="total_amount" radius={[4, 4, 0, 0]}>
                    {stats.monthly_trends.map((entry, index) => {
                      const isCurrent = entry.year_month === (stats.end_month || stats.year_month || endMonth);
                      return <Cell key={`bar-${index}`} fill={isCurrent ? '#2563EB' : '#94A3B8'} />;
                    })}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-slate-400 text-sm">
                표시할 지출 추이 데이터가 없습니다.
              </div>
            )}
          </div>
        </div>


        {/* 당월 카테고리별 비중 도넛차트 (1컬럼 차지) */}
        <div className="bg-white p-5 rounded-xl border border-slate-200/80 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-base font-bold text-slate-800">카테고리별 비중</h2>
            <span className="text-xs text-slate-400 font-mono">당월 기준</span>
          </div>

          <div className="h-48 w-full flex items-center justify-center">
            {stats?.category_breakdown && stats.category_breakdown.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={stats.category_breakdown}
                    dataKey="amount"
                    nameKey="category_name"
                    cx="50%"
                    cy="50%"
                    innerRadius={45}
                    outerRadius={75}
                    paddingAngle={2}
                  >
                    {stats.category_breakdown.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color || '#94A3B8'} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val, name, item) => [
                      `${formatCurrency(val)} (${item.payload.percentage}%)`,
                      name,
                    ]}
                    contentStyle={{ borderRadius: '8px', border: '1px solid #E2E8F0', fontSize: '12px' }}
                  />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-slate-400 text-sm text-center py-6">
                카테고리별 지출 내역이 없습니다.
              </div>
            )}
          </div>

          {/* 카테고리 범례 리스트 */}
          <div className="mt-3 max-h-36 overflow-y-auto space-y-1.5 pr-1 border-t border-slate-100 pt-2 text-xs">
            {stats?.category_breakdown?.map((cat) => (
              <div key={cat.category_name} className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 truncate">
                  <span
                    className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                    style={{ backgroundColor: cat.color || '#94A3B8' }}
                  />
                  <span className="text-slate-700 truncate">{cat.category_name}</span>
                </div>
                <div className="flex items-center gap-2 flex-shrink-0 font-medium tabular-nums">
                  <span className="text-slate-900">{formatCurrency(cat.amount)}</span>
                  <span className="text-slate-400 font-mono tabular-nums text-[11px] w-10 text-right">
                    {cat.percentage}%
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 4. 결제수단별 지출 요약 그리드 */}
      {stats?.payment_method_breakdown && stats.payment_method_breakdown.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-800">결제수단별 지출 요약</h2>
            <span className="text-xs text-slate-400">당월 유효 지출 기준</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {stats.payment_method_breakdown.map((pm, idx) => {
              const isClickable = Boolean(pm.payment_method_id);
              const isSelected = isClickable && String(selectedPaymentMethod) === String(pm.payment_method_id);

              return (
                <div
                  key={pm.payment_method_id || idx}
                  data-testid={pm.payment_method_id ? `payment-method-card-${pm.payment_method_id}` : undefined}
                  role={isClickable ? 'button' : undefined}
                  tabIndex={isClickable ? 0 : undefined}
                  aria-pressed={isClickable ? isSelected : undefined}
                  onClick={isClickable ? () => handlePaymentMethodCardClick(pm.payment_method_id) : undefined}
                  onKeyDown={
                    isClickable
                      ? (e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            handlePaymentMethodCardClick(pm.payment_method_id);
                          }
                        }
                      : undefined
                  }
                  className={`p-4 rounded-xl border shadow-sm flex flex-col justify-between transition-all duration-200 text-left ${
                    isClickable ? 'cursor-pointer' : ''
                  } ${
                    isSelected
                      ? 'bg-blue-50/40 border-blue-500 ring-2 ring-blue-500/20'
                      : 'bg-white border-slate-200/80 hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <div className="p-1.5 bg-slate-100 text-slate-600 rounded-lg">
                        <CreditCard size={16} />
                      </div>
                      <div>
                        <div className="font-semibold text-sm text-slate-800 truncate max-w-[140px]">
                          {pm.alias || `${pm.owner} ${pm.institution}`}
                        </div>
                        <div className="text-[11px] text-slate-400">{pm.institution}</div>
                      </div>
                    </div>
                    <span
                      className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                        pm.owner === '장준'
                          ? 'bg-blue-50 text-blue-600'
                          : 'bg-purple-50 text-purple-600'
                      }`}
                    >
                      {pm.owner}
                    </span>
                  </div>

                  <div className="mt-3">
                    <div className="flex items-baseline justify-between">
                      <span className="text-lg font-bold tabular-nums text-slate-900">
                        {formatCurrency(pm.amount)}
                      </span>
                      <span className="text-xs font-semibold text-blue-600 font-mono tabular-nums">
                        {pm.percentage}%
                      </span>
                    </div>
                    <div className="w-full bg-slate-100 h-1.5 rounded-full mt-2 overflow-hidden">
                      <div
                        className="bg-blue-600 h-full rounded-full transition-all duration-300"
                        style={{ width: `${Math.min(pm.percentage, 100)}%` }}
                      />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* 5. 상세 거래 원장 테이블 */}
      <div className="bg-white rounded-xl border border-slate-200/80 shadow-sm overflow-hidden space-y-4 p-5">
        {/* 필터 툴바 */}
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 className="text-base font-bold text-slate-800">거래 내역 원장</h2>
            <span className="px-2 py-0.5 bg-slate-100 text-slate-600 rounded-md text-xs font-medium tabular-nums">
              총 {expenses.length}건
            </span>
          </div>

          {/* 검색 및 필터 컨트롤 그룹 */}
          <div className="flex flex-wrap items-center gap-2.5 text-sm">
            {/* 검색창 */}
            <div className="relative min-w-[200px]">
              <Search
                size={16}
                className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none"
              />
              <input
                type="text"
                placeholder="가맹점명 또는 메모..."
                value={searchKeyword}
                onChange={(e) => setSearchKeyword(e.target.value)}
                className="w-full pl-8 pr-3 py-1.5 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:bg-white"
              />
            </div>

            {/* 카테고리 필터 */}
            <select
              value={selectedCategory}
              onChange={(e) => setSelectedCategory(e.target.value)}
              className="py-1.5 px-2.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-blue-500 text-xs font-medium"
            >
              <option value="">카테고리 전체</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>

            {/* 결제수단 필터 */}
            <select
              value={selectedPaymentMethod}
              onChange={(e) => setSelectedPaymentMethod(e.target.value)}
              className="py-1.5 px-2.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-blue-500 text-xs font-medium"
            >
              <option value="">결제수단 전체</option>
              {filteredPaymentMethods.map((pm) => (
                <option key={pm.id} value={pm.id}>
                  {getPaymentMethodLabel(pm)}
                </option>
              ))}
            </select>

            {/* 제외 항목 필터 */}
            <select
              value={selectedExcludedFilter}
              onChange={(e) => setSelectedExcludedFilter(e.target.value)}
              className="py-1.5 px-2.5 bg-slate-50 border border-slate-200 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-blue-500 text-xs font-medium"
            >
              <option value="all">제외항목: 전체</option>
              <option value="included">유효 지출만</option>
              <option value="excluded">통계 제외건만</option>
            </select>

            {/* 조건부 전체 삭제 버튼 */}
            {!isViewer && (
              <button
                type="button"
                onClick={handleClearFiltered}
                className="flex items-center gap-1.5 px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-600 border border-rose-200 rounded-lg text-xs font-medium transition-colors"
                title="현재 조회 조건의 거래 전체 삭제"
              >
                <Trash2 size={14} />
                <span>현재 조건 전체 삭제</span>
              </button>
            )}

            {/* 필터 초기화 버튼 */}
            {(searchKeyword || selectedCategory || selectedPaymentMethod || selectedExcludedFilter !== 'all') && (
              <button
                type="button"
                onClick={() => {
                  setSearchKeyword('');
                  setSelectedCategory('');
                  setSelectedPaymentMethod('');
                  setSelectedExcludedFilter('all');
                }}
                className="p-1.5 text-slate-400 hover:text-slate-600 rounded-lg hover:bg-slate-100 transition-colors"
                title="필터 초기화"
              >
                <RotateCcw size={16} />
              </button>
            )}
          </div>
        </div>

        {/* 선택 항목 일괄 작업 액션바 (선택 항목 1개 이상일 때 노출) */}
        {!isViewer && selectedIds.length > 0 && (
          <div className="flex items-center justify-between p-3 bg-blue-50/80 border border-blue-200/80 rounded-xl text-sm animate-fade-in">
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-blue-600" />
              <span className="font-semibold text-blue-900">
                {selectedIds.length}개 선택됨
              </span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setSelectedIds([])}
                className="px-3 py-1.5 text-xs text-slate-600 hover:text-slate-900 bg-white hover:bg-slate-50 border border-slate-200 rounded-lg font-medium transition-colors"
              >
                선택 해제
              </button>
              <button
                type="button"
                onClick={handleBulkDelete}
                className="flex items-center gap-1.5 px-3.5 py-1.5 bg-rose-600 hover:bg-rose-700 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors"
              >
                <Trash2 size={14} />
                <span>선택 항목 일괄 삭제</span>
              </button>
            </div>
          </div>
        )}

        {/* 테이블 영역 */}
        <div
          tabIndex={0}
          role="region"
          aria-label="지출 거래 내역 원장"
          className="max-h-[560px] overflow-auto border border-slate-200/80 rounded-lg"
        >
          <table className="w-full text-left border-separate border-spacing-0 text-sm">
            <thead className="sticky top-0 z-10 bg-slate-50">
              <tr className="text-xs font-semibold text-slate-600">
                {!isViewer && (
                  <th className="border-b border-slate-200 py-2.5 px-3 text-center w-10">
                    <input
                      type="checkbox"
                      data-testid="select-all-header"
                      checked={
                        expenses.length > 0 &&
                        expenses.every((item) => selectedIds.includes(item.id))
                      }
                      onChange={handleToggleSelectAll}
                      className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                      title={
                        expenses.length > 0 &&
                        expenses.every((item) => selectedIds.includes(item.id))
                          ? '전체 선택 해제'
                          : '전체 선택'
                      }
                    />
                  </th>
                )}
                <th className="border-b border-slate-200 py-2.5 px-3 whitespace-nowrap">거래일시</th>
                <th className="border-b border-slate-200 py-2.5 px-3 whitespace-nowrap">가맹점 / 내용</th>
                <th className="border-b border-slate-200 py-2.5 px-3 whitespace-nowrap">결제수단</th>
                <th className="border-b border-slate-200 py-2.5 px-3 whitespace-nowrap">소유주</th>
                <th className="border-b border-slate-200 py-2.5 px-3 text-right whitespace-nowrap">금액</th>
                <th className="border-b border-slate-200 py-2.5 px-3 whitespace-nowrap">카테고리</th>
                <th className="border-b border-slate-200 py-2.5 px-3 text-center whitespace-nowrap">통계 제외</th>
                {!isViewer && <th className="border-b border-slate-200 py-2.5 px-3 text-center whitespace-nowrap">관리</th>}
              </tr>
            </thead>
            <tbody>
              {expenses.length === 0 ? (
                <tr>
                  <td colSpan={isViewer ? 7 : 9} className="py-12 text-center text-slate-400">
                    <Receipt size={36} className="mx-auto text-slate-300 mb-2" />
                    <p className="text-sm">해당 조건에 일치하는 지출 내역이 없습니다.</p>
                  </td>
                </tr>
              ) : (
                expenses.map((tx) => (
                  <tr
                    key={tx.id}
                    className={`hover:bg-slate-50/80 transition-colors ${
                      selectedIds.includes(tx.id) ? 'bg-blue-50/40' : ''
                    } ${
                      tx.is_excluded ? 'bg-slate-50/50 text-slate-400' : 'text-slate-700'
                    }`}
                  >
                    {/* 개별 행 다중 선택 체크박스 */}
                    {!isViewer && (
                      <td className="border-b border-slate-100 py-2.5 px-3 text-center whitespace-nowrap">
                        <input
                          type="checkbox"
                          data-testid={`select-row-${tx.id}`}
                          checked={selectedIds.includes(tx.id)}
                          onChange={() => handleToggleSelectRow(tx.id)}
                          className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                          title="항목 선택"
                        />
                      </td>
                    )}

                    {/* 거래일시 */}
                    <td className="border-b border-slate-100 py-2.5 px-3 text-xs font-mono tabular-nums whitespace-nowrap">
                      {formatDateTime(tx.transaction_date)}
                    </td>

                    {/* 가맹점 / 메모 */}
                    <td className="border-b border-slate-100 py-2.5 px-3 max-w-xs truncate">
                      <div className="font-medium text-slate-800 truncate">{tx.merchant}</div>
                      {tx.memo && (
                        <div className="text-[11px] text-slate-400 truncate mt-0.5">{tx.memo}</div>
                      )}
                    </td>

                    {/* 결제수단 */}
                    <td className="border-b border-slate-100 py-2.5 px-3 text-xs whitespace-nowrap">
                      <span className="font-medium text-slate-700">
                        {tx.payment_method_alias || tx.institution}
                      </span>
                    </td>

                    {/* 소유주 */}
                    <td className="border-b border-slate-100 py-2.5 px-3 text-xs whitespace-nowrap">
                      <span
                        className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${
                          tx.owner === '장준'
                            ? 'bg-blue-50 text-blue-600'
                            : 'bg-purple-50 text-purple-600'
                        }`}
                      >
                        {tx.owner}
                      </span>
                    </td>

                    {/* 금액 */}
                    <td className="border-b border-slate-100 py-2.5 px-3 text-right font-bold tabular-nums text-slate-900 whitespace-nowrap">
                      <span className={tx.is_excluded ? 'line-through text-slate-400 font-normal' : ''}>
                        {formatCurrency(tx.amount)}
                      </span>
                    </td>

                    {/* 카테고리 */}
                    <td className="border-b border-slate-100 py-2.5 px-3 whitespace-nowrap">
                      <select
                        value={tx.category_id || ''}
                        onChange={(e) => handleCategoryChange(tx.id, e.target.value)}
                        disabled={isViewer || Boolean(tx.is_excluded)}
                        className="text-xs bg-white border border-slate-200 rounded px-2 py-1 text-slate-700 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-slate-100 disabled:text-slate-400 disabled:cursor-not-allowed"
                      >
                        <option value="">미분류</option>
                        {categories.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                    </td>

                    {/* 통계 제외 체크박스 */}
                    <td className="border-b border-slate-100 py-2.5 px-3 text-center whitespace-nowrap">
                      <input
                        type="checkbox"
                        checked={Boolean(tx.is_excluded)}
                        disabled={isViewer}
                        onChange={() => handleExcludedToggle(tx.id, tx.is_excluded)}
                        className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer disabled:cursor-not-allowed disabled:opacity-50"
                        title={tx.is_excluded ? '통계에 다시 포함' : '통계에서 제외'}
                      />
                    </td>

                    {/* 관리: 삭제 버튼 */}
                    {!isViewer && (
                      <td className="border-b border-slate-100 py-2.5 px-3 text-center whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => handleDeleteExpense(tx.id)}
                          className="p-1 text-slate-400 hover:text-rose-600 rounded transition-colors"
                          title="삭제"
                        >
                          <Trash2 size={16} />
                        </button>
                      </td>
                    )}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* 100건 단위 페이징 더보기 버튼 */}
        {hasMore && (
          <div className="flex justify-center pt-2">
            <button
              type="button"
              onClick={handleLoadMore}
              disabled={loadingMore}
              className="px-5 py-2.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 font-semibold text-xs rounded-xl shadow-xs transition-colors flex items-center gap-2 disabled:opacity-50"
            >
              {loadingMore ? '불러오는 중...' : '내역 더보기 (100건 추가)'}
            </button>
          </div>
        )}
      </div>

      {/* 6. 모달 컴포넌트 렌더링 */}
      <ExpenseUploadModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onSuccess={handleUploadSuccess}
        paymentMethods={paymentMethods}
        categories={categories}
        targetMonth={startMonth || stats?.start_month || ''}
      />

      <PaymentMethodsModal
        isOpen={isPaymentMethodsOpen}
        onClose={() => setIsPaymentMethodsOpen(false)}
        onSuccess={handleMasterSuccess}
      />

      <ExpenseCategoriesModal
        isOpen={isCategoriesOpen}
        onClose={() => setIsCategoriesOpen(false)}
        onSuccess={handleMasterSuccess}
      />

      <ExpenseRulesModal
        isOpen={isRulesOpen}
        onClose={() => setIsRulesOpen(false)}
        onSuccess={handleRulesSuccess}
        categories={categories}
      />
    </PageShell>
  );
}
