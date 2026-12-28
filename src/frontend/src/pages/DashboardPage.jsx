import React, { useState, useMemo } from 'react';
import { useDashboard } from '../hooks/useDashboard';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import {
  Wallet,
  PieChart,
  TrendingUp,
  TrendingDown,
  RefreshCw,
  AlertCircle,
  Calendar,
  Clock,
  ChevronDown,
  Landmark,
  ArrowLeftRight,
} from 'lucide-react';
import { useMasking } from '../contexts/MaskingContext';
import PageShell from '../components/layout/PageShell';
import PageHeader from '../components/layout/PageHeader';
import PerformanceTable from '../components/PerformanceTable';
import AssetChart from '../components/Dashboard/AssetChart';

/**
 * 대시보드 페이지 컴포넌트.
 *
 * PageShell · PageHeader 기반 클린 라이트 4열 KPI 스트립(총 평가 자산·총 투자 원금·
 * 누적 투자 수익/수익률·적용 환율)과 자산 비중, 자산 추이 차트, 계좌별 현황, 기간별 성과 테이블을 제공합니다.
 *
 * @returns {JSX.Element} 대시보드 화면 렌더링 결과
 */
const DashboardPage = () => {
  const { isViewer } = useAuth();
  const { toast } = useToast();
  const { data, loading, error, refresh } = useDashboard();
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [expandedAccounts, setExpandedAccounts] = useState(new Set());
  const [expandedCategories, setExpandedCategories] = useState(new Set());
  const [assetSortOptions, setAssetSortOptions] = useState({});
  const [selectedPeriod, setSelectedPeriod] = useState('yearly');
  const { maskValue } = useMasking();

  const handleRefresh = async () => {
    if (isRefreshing) return;
    setIsRefreshing(true);
    try {
      const result = await refresh(true);
      if (result) {
        if (result.status === 'success') {
          toast.success(result.message);
        } else if (result.status === 'skipped') {
          toast.info(result.message);
        }
      }
    } catch (err) {
      toast.error(err.message || '새로고침 중 오류가 발생했습니다.');
    } finally {
      setIsRefreshing(false);
    }
  };

  const handleSortChange = (accountId, sortType) => {
    setAssetSortOptions((prev) => ({ ...prev, [accountId]: sortType }));
  };

  const toggleAccount = (id) => {
    const newExpanded = new Set(expandedAccounts);
    if (newExpanded.has(id)) {
      newExpanded.delete(id);
    } else {
      newExpanded.add(id);
    }
    setExpandedAccounts(newExpanded);
  };

  const toggleCategory = (catName) => {
    const newExpanded = new Set(expandedCategories);
    if (newExpanded.has(catName)) {
      newExpanded.delete(catName);
    } else {
      newExpanded.add(catName);
    }
    setExpandedCategories(newExpanded);
  };

  // 계좌별로 정렬된 자산 목록을 메모이제이션하여 계산 (원본 배열 변이 방지)
  const sortedAccounts = useMemo(() => {
    if (!data?.accounts) return [];

    return data.accounts.map((acc) => {
      const sortType = assetSortOptions[acc.id] || 'valuation';
      const sortedAssets = (acc.assets || []).toSorted((a, b) => {
        if (sortType === 'category') {
          const catA = a.category || '미분류';
          const catB = b.category || '미분류';
          if (catA !== catB) return catA.localeCompare(catB);
          return b.valuation_krw - a.valuation_krw;
        }
        return b.valuation_krw - a.valuation_krw;
      });
      return { ...acc, sortedAssets };
    });
  }, [data, assetSortOptions]);

  if (loading) {
    return (
      <PageShell>
        <div className="flex flex-col items-center justify-center min-h-[60vh] gap-4">
          <RefreshCw className="animate-spin text-blue-600" size={36} />
          <p className="text-slate-500 text-sm font-medium">자산 데이터를 분석 중입니다...</p>
        </div>
      </PageShell>
    );
  }

  if (error) {
    return (
      <PageShell>
        <div className="mx-auto max-w-md py-12 text-center">
          <div className="bg-red-50 border border-red-200/80 p-8 rounded-2xl shadow-sm inline-flex flex-col items-center">
            <AlertCircle className="text-red-500 mb-3" size={40} />
            <h2 className="text-lg font-bold text-red-900 mb-2">오류가 발생했습니다</h2>
            <p className="text-sm text-red-700 mb-5">{error}</p>
            <button
              type="button"
              onClick={() => refresh().catch(() => {})}
              className="px-5 py-2 bg-red-600 text-white text-sm rounded-xl font-semibold hover:bg-red-700 transition-colors shadow-xs"
            >
              다시 시도
            </button>
          </div>
        </div>
      </PageShell>
    );
  }

  const {
    categories,
    total_valuation_krw,
    exchange_rate,
    yearly,
    monthly,
    daily,
    snapshots,
    total_contribution = 0,
    initial_base_asset = 0,
    total_profit = 0,
    cumulative_roi = 0,
    contribution_ratio = 100,
    profit_ratio = 0,
  } = data;

  const totalPrincipal = total_contribution + initial_base_asset;
  const isPositiveProfit = total_profit >= 0;
  const lastSnapshotDate =
    snapshots?.history?.length > 0 ? snapshots.history[snapshots.history.length - 1].date : null;

  return (
    <PageShell>
      <PageHeader
        title="자산 대시보드"
        description="실시간 시세와 자산 분배율을 확인합니다."
        actions={
          !isViewer && (
            <button
              type="button"
              onClick={handleRefresh}
              disabled={isRefreshing}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold transition-colors shadow-xs ${
                isRefreshing
                  ? 'bg-slate-100 text-slate-400 border border-slate-200/80 cursor-not-allowed shadow-none'
                  : 'bg-blue-600 text-white hover:bg-blue-700 active:scale-[0.99]'
              }`}
              title="실시간 시세 새로고침"
            >
              <RefreshCw size={15} className={isRefreshing ? 'animate-spin' : ''} />
              <span>{isRefreshing ? '시세 최신화 중...' : '실시간 시세 새로고침'}</span>
            </button>
          )
        }
      />

      {/* 1행: 클린 라이트 4열 컴팩트 KPI 카드 스트립 */}
      <section aria-label="포트폴리오 핵심 지표" className="space-y-3">
        <div
          data-testid="dashboard-kpi-strip"
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
        >
          {/* 카드 1: 총 평가 자산 */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-500">총 평가 자산</span>
              <span className="w-8 h-8 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center shrink-0">
                <Wallet size={16} aria-hidden="true" />
              </span>
            </div>
            <div className="flex items-baseline gap-1">
              <span className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
                {maskValue(Math.round(total_valuation_krw).toLocaleString())}
              </span>
              <span className="text-sm font-medium text-slate-500">원</span>
            </div>
          </div>

          {/* 카드 2: 총 투자 원금 */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-500">총 투자 원금</span>
              <span className="w-8 h-8 rounded-xl bg-slate-100 text-slate-600 flex items-center justify-center shrink-0">
                <Landmark size={16} aria-hidden="true" />
              </span>
            </div>
            <div>
              <div className="flex items-baseline gap-1">
                <span className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
                  {maskValue(Math.round(totalPrincipal).toLocaleString())}
                </span>
                <span className="text-sm font-medium text-slate-500">원</span>
              </div>
              <p className="mt-1 text-xs font-medium text-slate-500 tabular-nums">
                비중 {contribution_ratio.toFixed(1)}%
              </p>
            </div>
          </div>

          {/* 카드 3: 누적 투자 수익 / 수익률 */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-500">누적 투자 수익</span>
              <span
                className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 ${
                  isPositiveProfit
                    ? 'bg-emerald-50 text-emerald-600'
                    : 'bg-rose-50 text-rose-600'
                }`}
              >
                {isPositiveProfit ? (
                  <TrendingUp size={16} aria-hidden="true" />
                ) : (
                  <TrendingDown size={16} aria-hidden="true" />
                )}
              </span>
            </div>
            <div>
              <div className="flex items-baseline gap-1">
                <span
                  className={`text-2xl font-bold tracking-tight tabular-nums ${
                    isPositiveProfit ? 'text-emerald-600' : 'text-rose-600'
                  }`}
                >
                  {isPositiveProfit ? '+' : ''}
                  {maskValue(Math.round(total_profit).toLocaleString())}
                </span>
                <span className="text-sm font-medium text-slate-500">원</span>
              </div>
              <div className="mt-1 flex items-center gap-1.5">
                <span className="text-xs font-medium text-slate-500">누적 수익률</span>
                <span
                  className={`inline-flex items-center px-1.5 py-0.5 rounded-md text-xs font-semibold border tabular-nums ${
                    isPositiveProfit
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200/80'
                      : 'bg-rose-50 text-rose-700 border-rose-200/80'
                  }`}
                >
                  {isPositiveProfit ? '+' : ''}
                  {cumulative_roi.toFixed(2)}%
                </span>
              </div>
            </div>
          </div>

          {/* 카드 4: 적용 환율 (USD/KRW) */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-500">적용 환율 (USD/KRW)</span>
              <span className="w-8 h-8 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
                <ArrowLeftRight size={16} aria-hidden="true" />
              </span>
            </div>
            <div>
              <div className="flex items-baseline gap-1">
                <span className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
                  {exchange_rate.rate.toLocaleString()}
                </span>
                <span className="text-sm font-medium text-slate-500">원</span>
              </div>
              <div className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[11px] text-slate-400">
                <span className="inline-flex items-center gap-1 tabular-nums">
                  <Calendar size={11} aria-hidden="true" />
                  기준일: {exchange_rate.date}
                </span>
                <span className="inline-flex items-center gap-1 tabular-nums">
                  <Clock size={11} aria-hidden="true" />
                  입력일: {new Date(exchange_rate.created_at).toLocaleString()}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* 원금 / 수익 비율 프로그레스 바 */}
        <div className="bg-white rounded-xl border border-slate-200/80 shadow-xs px-4 py-2.5">
          <div className="flex items-center justify-between text-xs font-semibold mb-1.5 tabular-nums">
            <span className="text-blue-700">투자 원금 {contribution_ratio.toFixed(1)}%</span>
            <span className={isPositiveProfit ? 'text-emerald-700' : 'text-rose-700'}>
              투자 수익 {profit_ratio.toFixed(1)}%
            </span>
          </div>
          <div className="h-2 bg-slate-100 rounded-full overflow-hidden flex">
            <div
              className="bg-blue-500 h-full transition-all duration-700"
              style={{ width: `${Math.max(0, Math.min(100, contribution_ratio))}%` }}
            />
            <div
              className={`${isPositiveProfit ? 'bg-emerald-500' : 'bg-rose-500'} h-full transition-all duration-700`}
              style={{ width: `${Math.max(0, Math.min(100, profit_ratio))}%` }}
            />
          </div>
        </div>
      </section>

      {/* 2행: 자산 비중 (좌 1/3) + 자산 추이 차트 (우 2/3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-stretch">
        {/* Category Distribution */}
        <div className="lg:col-span-1">
          <div className="bg-white p-5 md:p-6 rounded-2xl border border-slate-200/80 shadow-xs h-full flex flex-col">
            <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2 mb-5">
              <PieChart className="text-indigo-600" size={20} aria-hidden="true" />
              자산 비중
            </h2>

            <div className="space-y-4 flex-1">
              {categories.map((cat, idx) => {
                const isExpanded = expandedCategories.has(cat.category);
                const percentage =
                  total_valuation_krw > 0 ? (cat.value_krw / total_valuation_krw) * 100 : 0;

                return (
                  <div key={cat.category} className="group/cat">
                    {/* Major Category Header */}
                    <button
                      type="button"
                      aria-expanded={isExpanded}
                      className="w-full flex justify-between items-center mb-1.5 cursor-pointer hover:opacity-75 transition-opacity text-left"
                      onClick={() => toggleCategory(cat.category)}
                    >
                      <span className="flex items-center gap-1.5">
                        <span className="text-sm font-semibold text-slate-700">{cat.category}</span>
                        <ChevronDown
                          size={14}
                          aria-hidden="true"
                          className={`text-slate-400 transition-transform duration-200 ${
                            isExpanded ? 'rotate-180' : ''
                          }`}
                        />
                      </span>
                      <span className="text-sm font-bold text-slate-900 tabular-nums">
                        {percentage.toFixed(1)}%
                      </span>
                    </button>

                    {/* Major Category Bar */}
                    <div className="h-2.5 w-full bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-700 ${
                          idx === 0
                            ? 'bg-blue-600'
                            : idx === 1
                              ? 'bg-indigo-500'
                              : idx === 2
                                ? 'bg-purple-500'
                                : 'bg-slate-400'
                        }`}
                        style={{ width: `${Math.max(0, Math.min(100, percentage))}%` }}
                      />
                    </div>

                    <div className="text-right mt-1">
                      <span className="text-[11px] font-medium text-slate-500 tabular-nums">
                        {maskValue(Math.round(cat.value_krw).toLocaleString())} 원
                      </span>
                    </div>

                    {/* Sub Categories (Collapsible) */}
                    {isExpanded && cat.sub_categories && cat.sub_categories.length > 0 && (
                      <div className="mt-2.5 pl-3.5 border-l-2 border-slate-200/80 space-y-3">
                        {cat.sub_categories.map((sub) => {
                          const subInMajorPerc =
                            cat.value_krw > 0 ? (sub.value_krw / cat.value_krw) * 100 : 0;
                          const subInTotalPerc =
                            total_valuation_krw > 0
                              ? (sub.value_krw / total_valuation_krw) * 100
                              : 0;

                          return (
                            <div key={sub.category}>
                              <div className="flex justify-between items-center mb-1">
                                <span className="text-xs font-medium text-slate-600">
                                  {sub.category}
                                </span>
                                <div className="text-[11px] font-semibold tabular-nums">
                                  <span className="text-slate-900">{subInMajorPerc.toFixed(1)}%</span>
                                  <span className="text-slate-400 ml-1 font-medium">
                                    ({subInTotalPerc.toFixed(1)}%)
                                  </span>
                                </div>
                              </div>
                              <div className="h-1.5 w-full bg-slate-100 rounded-full overflow-hidden">
                                <div
                                  className="h-full bg-slate-400 rounded-full transition-all duration-500"
                                  style={{ width: `${Math.max(0, Math.min(100, subInMajorPerc))}%` }}
                                />
                              </div>
                              <div className="text-right mt-0.5">
                                <span className="text-[10px] font-medium text-slate-400 tabular-nums">
                                  {maskValue(Math.round(sub.value_krw).toLocaleString())} 원
                                </span>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="mt-5 p-3.5 bg-slate-50 rounded-xl border border-slate-200/80">
              <p className="text-xs text-slate-500 leading-relaxed">
                자산 비중 항목을 클릭하면 중분류 내역을 확인할 수 있습니다. 각 자산의 현재가를 기준으로 자동 계산됩니다.
              </p>
            </div>
          </div>
        </div>

        {/* Asset Trend Chart */}
        <div className="lg:col-span-2">
          <AssetChart data={data.snapshots} className="h-full" />
        </div>
      </div>

      {/* 3행: 계좌별 현황 (풀폭) */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <Wallet className="text-blue-600" size={20} aria-hidden="true" />
            계좌별 현황
          </h2>
        </div>

        <div className="grid gap-3">
          {sortedAccounts.map((acc) => {
            const isExpanded = expandedAccounts.has(acc.id);
            const accountRatio =
              total_valuation_krw > 0 ? (acc.total_valuation_krw / total_valuation_krw) * 100 : 0;

            return (
              <div
                key={acc.id}
                className={`group bg-white rounded-2xl border transition-colors overflow-hidden ${
                  isExpanded
                    ? 'border-blue-300 shadow-sm'
                    : 'border-slate-200/80 shadow-xs hover:border-slate-300'
                }`}
              >
                {/* Account Header (Clickable) */}
                <button
                  type="button"
                  aria-expanded={isExpanded}
                  onClick={() => toggleAccount(acc.id)}
                  className="w-full p-4 md:p-5 flex items-center justify-between text-left cursor-pointer hover:bg-slate-50/80 transition-colors"
                >
                  <div className="flex items-center gap-3.5 min-w-0">
                    <div
                      className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 transition-colors ${
                        isExpanded
                          ? 'bg-blue-600 text-white'
                          : 'bg-slate-100 text-slate-500 group-hover:bg-blue-50 group-hover:text-blue-600'
                      }`}
                    >
                      <Wallet size={20} aria-hidden="true" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 mb-0.5 flex-wrap">
                        <span
                          className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${
                            isExpanded
                              ? 'bg-blue-100 text-blue-800 border-blue-200'
                              : 'bg-blue-50 text-blue-700 border-blue-100'
                          }`}
                        >
                          {acc.provider}
                        </span>
                        <h3
                          className={`text-sm md:text-base font-bold truncate transition-colors ${
                            isExpanded ? 'text-blue-900' : 'text-slate-900'
                          }`}
                        >
                          {acc.name}
                        </h3>
                      </div>
                      <p className="text-xs font-medium text-slate-500 truncate">
                        {acc.alias || '별칭 없음'}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-4 shrink-0 ml-4">
                    <div className="text-right">
                      <div
                        className={`text-base md:text-lg font-bold tabular-nums transition-colors ${
                          isExpanded ? 'text-blue-700' : 'text-slate-900'
                        }`}
                      >
                        {maskValue(Math.round(acc.total_valuation_krw).toLocaleString())}{' '}
                        <span className="text-xs font-medium text-slate-500">원</span>
                      </div>
                      <div className="text-[11px] font-medium text-slate-500 tabular-nums">
                        {accountRatio.toFixed(1)}% of total
                      </div>
                    </div>
                    <ChevronDown
                      size={20}
                      aria-hidden="true"
                      className={`transition-transform duration-200 ${
                        isExpanded ? 'rotate-180 text-blue-600' : 'text-slate-400'
                      }`}
                    />
                  </div>
                </button>

                {/* Account Details (Expanded) */}
                {isExpanded && (
                  <div className="px-4 pb-4 md:px-5 md:pb-5 bg-slate-50/70 border-t border-slate-200/80">
                    <div className="flex justify-end mt-3">
                      <select
                        className="text-xs font-medium border border-slate-200 rounded-lg text-slate-700 bg-white px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                        value={assetSortOptions[acc.id] || 'valuation'}
                        onChange={(e) => handleSortChange(acc.id, e.target.value)}
                      >
                        <option value="valuation">평가액 순 정렬</option>
                        <option value="category">카테고리별 정렬</option>
                      </select>
                    </div>
                    <div className="mt-2 overflow-x-auto rounded-xl border border-slate-200/80 bg-white">
                      <table className="w-full text-sm text-left">
                        <thead className="sticky top-0 bg-slate-50 text-slate-500 text-xs font-semibold border-b border-slate-200/80">
                          <tr>
                            <th className="px-4 py-2.5">종목명 (티커)</th>
                            <th className="px-4 py-2.5">카테고리</th>
                            <th className="px-4 py-2.5 text-right">수량</th>
                            <th className="px-4 py-2.5 text-right">현재가</th>
                            <th className="px-4 py-2.5 text-right text-blue-700">평가액 (KRW)</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {acc.sortedAssets.map((asset, idx) => (
                            <tr
                              key={`${acc.id}-${asset.ticker}-${idx}`}
                              className="hover:bg-blue-50/40 transition-colors"
                            >
                              <td className="px-4 py-2.5">
                                <div className="font-semibold text-slate-900">{asset.name}</div>
                                <div className="text-[11px] font-mono text-slate-400">
                                  {asset.ticker}
                                </div>
                              </td>
                              <td className="px-4 py-2.5">
                                <span className="text-xs px-2 py-0.5 bg-slate-100 text-slate-600 rounded-md font-medium">
                                  {asset.category || '미분류'}
                                </span>
                              </td>
                              <td className="px-4 py-2.5 text-right font-medium text-slate-700 tabular-nums">
                                {maskValue(asset.quantity.toLocaleString())}
                              </td>
                              <td className="px-4 py-2.5 text-right font-medium text-slate-700 tabular-nums">
                                {asset.price.toLocaleString()}{' '}
                                <span className="text-[10px] text-slate-400">
                                  {asset.country === 'US' ? 'USD' : 'KRW'}
                                </span>
                              </td>
                              <td className="px-4 py-2.5 text-right font-bold text-slate-900 tabular-nums">
                                {maskValue(Math.round(asset.valuation_krw).toLocaleString())}
                              </td>
                            </tr>
                          ))}
                          {(!acc.sortedAssets || acc.sortedAssets.length === 0) && (
                            <tr>
                              <td
                                colSpan="5"
                                className="px-4 py-8 text-center text-slate-400 text-sm bg-white"
                              >
                                보유 종목이 없습니다.
                              </td>
                            </tr>
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* 4행: 기간별 성과 탭 + 테이블 */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <div className="inline-flex p-1 bg-slate-100 rounded-xl border border-slate-200/80">
            {[
              { key: 'yearly', label: '연도별' },
              { key: 'monthly', label: '월별' },
              { key: 'daily', label: '일별' },
            ].map((tab) => {
              const isActive = selectedPeriod === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setSelectedPeriod(tab.key)}
                  aria-pressed={isActive}
                  className={`px-4 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                    isActive
                      ? 'bg-white text-blue-600 shadow-xs'
                      : 'text-slate-500 hover:text-slate-900'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        {selectedPeriod === 'yearly' && (
          <PerformanceTable
            type="status"
            period="yearly"
            data={yearly}
            lastSnapshotDate={lastSnapshotDate}
            className="mt-0"
          />
        )}

        {selectedPeriod === 'monthly' && (
          <PerformanceTable type="status" period="monthly" data={monthly} className="mt-0" />
        )}

        {selectedPeriod === 'daily' && (
          <PerformanceTable type="status" period="daily" data={daily} className="mt-0" />
        )}
      </section>
    </PageShell>
  );
};

export default DashboardPage;
