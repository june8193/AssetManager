import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  Activity,
  RefreshCw,
  ShieldCheck,
  Flame,
  Shield,
  ArrowUpDown,
  AlertCircle,
} from 'lucide-react';
import { useFormatters } from '../hooks/useFormatters';
import RiskChartsSection from '../components/Risk/RiskChartsSection';
import AddTickerModal from '../components/Risk/AddTickerModal';
import { RiskMetricPopoverTrigger } from '../components/Risk/RiskMetricInfo';
import {
  RISK_PERIODS,
  RISK_SORT_OPTIONS,
  ACCEL_BUFFER_SORT_OPTIONS,
  formatAccelBufferChipMetrics,
  getVolatilityStatusBadge,
  computeGaugeMax,
  toGaugePercent,
  computeSp500Ratio,
  buildBenchmarkSpectrumItems,
  classifyAccelAssets,
  classifyBufferAssets,
  sortRiskAssets,
  computeSimulatedRisk,
  fetchRiskVolatility,
} from '../utils/riskDomain';

const GUIDE_BANNER_THEMES = {
  amber: {
    container: 'bg-amber-50/60 border-amber-200/80',
    title: 'text-amber-900',
    countBadge: 'bg-amber-100 text-amber-800',
    summary: 'text-amber-900/90',
    desc: 'text-amber-800/80',
    chipBorder: 'border-amber-200',
    value: 'text-amber-700',
    empty: 'text-amber-700',
  },
  emerald: {
    container: 'bg-emerald-50/60 border-emerald-200/80',
    title: 'text-emerald-900',
    countBadge: 'bg-emerald-100 text-emerald-800',
    summary: 'text-emerald-900/90',
    desc: 'text-emerald-800/80',
    chipBorder: 'border-emerald-200',
    value: 'text-emerald-700',
    empty: 'text-emerald-700',
  },
};

/**
 * 액셀 자산 및 완충 자산 가이드 배너용 공통 카드 컴포넌트입니다.
 */
function GuideBannerCard({
  title,
  description,
  items,
  totalWeight = 0,
  totalShare = 0,
  emptyText,
  variant = 'amber',
  iconNode,
  infoMetricKey = null,
  sortBy = 'share',
  testId,
}) {
  const theme = GUIDE_BANNER_THEMES[variant] || GUIDE_BANNER_THEMES.amber;
  return (
    <div data-testid={testId} className={`border rounded-2xl p-5 ${theme.container}`}>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div className={`flex items-center gap-2 text-sm font-bold ${theme.title}`}>
          {iconNode}
          <span>{title}</span>
          <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold tabular-nums ${theme.countBadge}`}>
            {items.length}개
          </span>
          {infoMetricKey && <RiskMetricPopoverTrigger metricKey={infoMetricKey} />}
        </div>
        <span className={`text-xs font-semibold tabular-nums ${theme.summary}`}>
          총 비중 {totalWeight.toFixed(1)}% · 기여도 {totalShare.toFixed(1)}%
        </span>
      </div>
      <p className={`text-xs mb-3 ${theme.desc}`}>{description}</p>
      <div className="flex flex-wrap gap-2">
        {items.length > 0 ? (
          items.map((item) => (
            <div
              key={item.ticker}
              data-chip-ticker={item.ticker}
              className={`px-3 py-1.5 rounded-xl bg-white border text-xs flex flex-wrap items-center gap-x-2 gap-y-0.5 shadow-xs ${theme.chipBorder}`}
            >
              <span className="font-semibold text-slate-800">{item.name}</span>
              <span className={`font-mono font-bold tabular-nums ${theme.value}`}>
                {formatAccelBufferChipMetrics(item.sim_weight, item.sim_volatility_share, sortBy)}
              </span>
            </div>
          ))
        ) : (
          <span className={`text-xs ${theme.empty}`}>{emptyText}</span>
        )}
      </div>
    </div>
  );
}

/**
 * 스펙트럼 게이지 상의 포트폴리오 위치 마커 컴포넌트입니다.
 */
function SpectrumGaugeMarker({ label, value, ratio, percent, colorClass, zIndexClass = 'z-20' }) {
  const edgeShift =
    percent < 12 ? 'translate-x-8' : percent > 88 ? '-translate-x-8' : '';
  return (
    <div
      className={`absolute -top-7 -translate-x-1/2 flex flex-col items-center ${zIndexClass}`}
      style={{ left: `${percent}%` }}
    >
      <span
        className={`px-2 py-0.5 rounded-md ${colorClass} text-white text-[11px] font-bold whitespace-nowrap shadow-sm ${edgeShift}`}
      >
        {label} {value.toFixed(2)}% ({ratio.toFixed(2)}배)
      </span>
      <div className={`w-0.5 h-4 ${colorClass} mt-0.5`} />
      <div className={`w-3.5 h-3.5 rounded-full ${colorClass} border-2 border-white shadow`} />
    </div>
  );
}

/**
 * 데스크톱 리스크 관리(포트폴리오 내재 변동성 진단) 페이지 컴포넌트입니다.
 */
export default function PerformanceAnalysisPage() {
  const { formatCurrency, isMasked } = useFormatters();
  const [selectedPeriod, setSelectedPeriod] = useState('1Y');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [sortKey, setSortKey] = useState('volatility_share');
  const [sortOrder, setSortOrder] = useState('desc');
  const [accelBufferSortBy, setAccelBufferSortBy] = useState('share');
  const [simValuations, setSimValuations] = useState({});
  const [extraCashKrw, setExtraCashKrw] = useState(0);
  const [extraTickers, setExtraTickers] = useState([]);
  const [isAddModalOpen, setIsAddModalOpen] = useState(false);

  const fetchVolatility = useCallback(
    async (period, extras = [], preserveSim = false) => {
      setLoading(true);
      setError(null);
      try {
        const json = await fetchRiskVolatility({ period, extraTickers: extras });
        setData(json);
        setSimValuations((prev) => {
          const nextVals = {};
          (json.assets || []).forEach((a) => {
            if (!a.is_cash) {
              nextVals[a.ticker] =
                preserveSim && prev[a.ticker] !== undefined ? prev[a.ticker] : a.valuation_krw;
            }
          });
          return nextVals;
        });
        if (!preserveSim) {
          setExtraCashKrw(0);
        }
      } catch (e) {
        console.error('내재 변동성 데이터 로드 실패:', e);
        setError('포트폴리오 내재 변동성 데이터를 불러오는 데 실패했습니다.');
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) {
        fetchVolatility(selectedPeriod, extraTickers, extraTickers.length > 0);
      }
    });
    return () => {
      active = false;
    };
  }, [selectedPeriod, extraTickers, fetchVolatility]);

  const handleSort = (key) => {
    if (sortKey === key) {
      setSortOrder((prev) => (prev === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortKey(key);
      setSortOrder('desc');
    }
  };

  const simResult = useMemo(
    () => computeSimulatedRisk({ data, simValuations, extraCashKrw }),
    [data, simValuations, extraCashKrw]
  );

  const handleSimValuationChange = (ticker, nextAmount) => {
    const safeVal = Math.max(0, Number.isFinite(nextAmount) ? nextAmount : 0);
    setSimValuations((prev) => ({
      ...prev,
      [ticker]: safeVal,
    }));
  };

  const handleSimValuationDelta = (ticker, deltaKrw) => {
    setSimValuations((prev) => {
      const current = prev[ticker] ?? 0;
      return {
        ...prev,
        [ticker]: Math.max(0, current + deltaKrw),
      };
    });
  };

  const handleResetSimulation = () => {
    if (!data?.assets) return;
    const initialVals = {};
    data.assets.forEach((a) => {
      if (!a.is_cash && !a.is_added) {
        initialVals[a.ticker] = a.valuation_krw;
      }
    });
    setSimValuations(initialVals);
    setExtraCashKrw(0);
    if (extraTickers.length > 0) {
      setExtraTickers([]);
    }
  };

  const handleSelectExtraTicker = (ticker) => {
    setExtraTickers((prev) => (prev.includes(ticker) ? prev : [...prev, ticker]));
  };

  const existingTickerSet = useMemo(() => {
    const set = new Set();
    (data?.assets || []).forEach((a) => {
      if (!a.is_cash) set.add(a.ticker);
    });
    return set;
  }, [data]);

  // 스펙트럼 게이지 최대 스케일 계산 (0% ~ max(벤치마크, 포트폴리오) * 1.15)
  const gaugeMax = useMemo(
    () => computeGaugeMax(data, [simResult?.annualizedVolatility]),
    [data, simResult]
  );

  const sp500Vol = data?.benchmarks?.sp500?.annualized_volatility;

  // 액셀 자산 (비현금 · 비중 > 0 · 자체 변동성 >= S&P 500 변동성, 선택 기준 내림차순 전체)
  const accelSummary = useMemo(
    () =>
      classifyAccelAssets(simResult?.assets, sp500Vol, {
        useSimulated: true,
        sortBy: accelBufferSortBy,
      }),
    [simResult, sp500Vol, accelBufferSortBy]
  );

  // 완충 자산 (현금 + S&P 500 변동성 미만 저변동성 보유 자산, 선택 기준 내림차순 전체)
  const bufferSummary = useMemo(
    () =>
      classifyBufferAssets(simResult?.assets, sp500Vol, {
        useSimulated: true,
        sortBy: accelBufferSortBy,
      }),
    [simResult, sp500Vol, accelBufferSortBy]
  );

  // 현금 행은 항상 최상단 고정, 비현금 종목만 선택 기준 정렬
  const sortedAssets = useMemo(
    () => sortRiskAssets(simResult?.assets, sortKey, sortOrder, { useSimulated: true }),
    [simResult, sortKey, sortOrder]
  );

  const portfolio = data?.portfolio;
  const benchmarks = data?.benchmarks;
  const benchmarkItems = useMemo(() => buildBenchmarkSpectrumItems(benchmarks), [benchmarks]);
  const baseSp500Ratio = computeSp500Ratio(portfolio?.annualized_volatility ?? 0, sp500Vol ?? 0);
  const simSp500Ratio = simResult
    ? computeSp500Ratio(simResult.annualizedVolatility, sp500Vol ?? 0)
    : 0;
  const activeAnnVol = simResult ? simResult.annualizedVolatility : portfolio?.annualized_volatility ?? 0;
  const activeDailyPct = simResult ? simResult.dailyVolatilityPct : portfolio?.daily_volatility_pct ?? 0;
  const activeDailyKrw = simResult ? simResult.dailyVolatilityKrw : portfolio?.daily_volatility_krw ?? 0;
  const activeSp500Ratio = simResult ? simResult.sp500Ratio : portfolio?.sp500_ratio ?? 0;
  const activeNasdaqRatio = simResult ? simResult.nasdaqRatio : portfolio?.nasdaq_ratio ?? 0;
  const activeKospiRatio = simResult ? simResult.kospiRatio : portfolio?.kospi_ratio ?? 0;
  const statusBadge = portfolio
    ? getVolatilityStatusBadge(activeSp500Ratio, 'desktop')
    : null;

  return (
    <div className="space-y-6 pb-12">
      {/* 상단 헤더 및 기간 선택 */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold text-blue-600 uppercase tracking-wider mb-1">
            <ShieldCheck className="w-4 h-4" />
            <span>Portfolio Implied Volatility</span>
          </div>
          <h1 className="text-2xl font-bold text-slate-800 tracking-tight">리스크 관리</h1>
          <p className="text-xs text-slate-500 mt-1">
            현재 보유 비중과 유효 종가 공분산 행렬 기반의{' '}
            <span className="font-semibold text-slate-700">포트폴리오 내재 변동성</span>을 3대
            시장 지수와 비교해 진단합니다.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl border border-slate-200/70">
            {RISK_PERIODS.map((p) => {
              const active = selectedPeriod === p.value;
              return (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => setSelectedPeriod(p.value)}
                  className={`px-3 py-1.5 text-xs rounded-lg transition-all ${
                    active
                      ? 'bg-white text-blue-700 shadow-sm font-bold'
                      : 'text-slate-600 hover:text-slate-900 font-medium'
                  }`}
                >
                  {p.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={() => fetchVolatility(selectedPeriod, extraTickers, extraTickers.length > 0)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-600 bg-white border border-slate-200 rounded-xl hover:bg-slate-50 hover:text-blue-600 transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>새로고침</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl flex items-center gap-2 text-sm">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {data && portfolio && benchmarks && simResult && (
        <>
          {/* 3열 요약 KPI 카드 */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* KPI 1: 연율화 내재 변동성 */}
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
              <div className="flex items-center justify-between text-xs text-slate-500 font-medium mb-2">
                <span className="inline-flex items-center gap-1.5">
                  <span>포트폴리오 내재 변동성</span>
                  <RiskMetricPopoverTrigger metricKey="portfolio_vol" />
                </span>
                <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 text-[11px]">
                  {simResult.isModified ? '시뮬레이션 예상' : '현재 보유 비중 기준'}
                </span>
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-extrabold text-slate-900 font-mono tracking-tight">
                  {activeAnnVol.toFixed(2)}%
                </span>
                {simResult.isModified && (
                  <span
                    data-testid="sim-delta-badge"
                    className={`px-2 py-0.5 rounded-full text-xs font-mono font-bold ${
                      simResult.deltaVolatilityPctp > 0
                        ? 'bg-rose-50 text-rose-600 border border-rose-200'
                        : simResult.deltaVolatilityPctp < 0
                        ? 'bg-emerald-50 text-emerald-600 border border-emerald-200'
                        : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {simResult.deltaVolatilityPctp > 0 ? '+' : ''}
                    {simResult.deltaVolatilityPctp.toFixed(2)}%p
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500 mt-2">
                연율화 표준편차 ({data.period} 기준 · {data.as_of_date})
              </p>
            </div>

            {/* KPI 2: 평소 하루 평균 출렁임 */}
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
              <div className="flex items-center justify-between text-xs text-slate-500 font-medium mb-2">
                <span className="inline-flex items-center gap-1.5">
                  <span>평소 하루 평균 출렁임</span>
                  <RiskMetricPopoverTrigger metricKey="daily_vol" />
                </span>
                <Activity className="w-4 h-4 text-blue-500" />
              </div>
              <div className="text-3xl font-extrabold text-slate-900 font-mono tracking-tight">
                ±{activeDailyPct.toFixed(2)}%
              </div>
              <p className="text-xs text-slate-600 mt-2 font-medium">
                원화 체감 폭: 약 ±{formatCurrency(activeDailyKrw)}
              </p>
            </div>

            {/* KPI 3: S&P 500 대비 배수 및 상태 배지 */}
            <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5">
              <div className="flex items-center justify-between text-xs text-slate-500 font-medium mb-2">
                <span className="inline-flex items-center gap-1.5">
                  <span>시장 대비 변동성 배수</span>
                  <RiskMetricPopoverTrigger metricKey="market_ratio" />
                </span>
                {statusBadge && (
                  <span
                    className={`px-2.5 py-0.5 rounded-full border text-[11px] font-semibold ${statusBadge.badgeClass}`}
                  >
                    {statusBadge.label}
                  </span>
                )}
              </div>
              <div className="text-2xl font-extrabold text-slate-900 tracking-tight">
                S&amp;P 500의 {activeSp500Ratio.toFixed(2)}배
              </div>
              <p className="text-xs text-slate-500 mt-2">
                NASDAQ {activeNasdaqRatio.toFixed(2)}배 · KOSPI{' '}
                {activeKospiRatio.toFixed(2)}배
              </p>
            </div>
          </div>

          {/* 벤치마크 위치 스펙트럼 게이지 */}
          <div
            data-testid="pc-volatility-spectrum"
            className="bg-white rounded-2xl border border-slate-200/80 shadow-sm p-6"
          >
            <div className="mb-5">
              <div className="flex items-center gap-1.5">
                <h2 className="text-sm font-bold text-slate-800">
                  3대 시장 지수 대비 변동성 위치 스펙트럼
                </h2>
                <RiskMetricPopoverTrigger metricKey="index_vol" />
              </div>
              <p className="text-xs text-slate-500 mt-0.5">
                현금(0%)부터 S&amp;P 500, NASDAQ, KOSPI 지수 변동성까지의 수평 스펙트럼에서 내
                포트폴리오 위치를 확인합니다.
              </p>
            </div>

            <div className="relative pt-10 pb-2 px-2">
              {/* 트랙 바 */}
              <div className="h-3 w-full rounded-full bg-gradient-to-r from-emerald-100 via-blue-100 to-amber-200 relative">
                {/* 내 포트폴리오 (기준) 마커 */}
                <SpectrumGaugeMarker
                  label="내 포트폴리오"
                  value={portfolio.annualized_volatility}
                  ratio={baseSp500Ratio}
                  percent={toGaugePercent(portfolio.annualized_volatility, gaugeMax)}
                  colorClass="bg-blue-600"
                  zIndexClass="z-20"
                />

                {/* 시뮬레이션 조정 후 마커 */}
                {simResult.isModified && (
                  <SpectrumGaugeMarker
                    label="조정 후"
                    value={simResult.annualizedVolatility}
                    ratio={simSp500Ratio}
                    percent={toGaugePercent(simResult.annualizedVolatility, gaugeMax)}
                    colorClass="bg-emerald-600"
                    zIndexClass="z-30"
                  />
                )}

                {/* 3대 벤치마크 컬러 점 마커 */}
                {benchmarkItems.map((bm) => (
                  <div
                    key={bm.key}
                    data-testid={`pc-spectrum-dot-${bm.key}`}
                    className={`absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-3 h-3 rounded-full ${bm.dotClass} ring-2 ring-white shadow-sm z-10`}
                    style={{ left: `${toGaugePercent(bm.volatility, gaugeMax, 1, 99)}%` }}
                  />
                ))}
              </div>

              {/* 양끝 하단 눈금 */}
              <div className="flex items-center justify-between text-[11px] font-mono text-slate-500 mt-2.5">
                <span>0% (현금)</span>
                <span>{gaugeMax}%</span>
              </div>
            </div>

            {/* 3열 지수 카드 */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-4">
              {benchmarkItems.map((bm) => (
                <div
                  key={bm.key}
                  data-testid={`pc-spectrum-card-${bm.key}`}
                  className={`rounded-xl border px-3.5 py-2.5 flex items-center justify-between ${bm.cardClass}`}
                >
                  <div className="flex items-center gap-2">
                    <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${bm.dotClass}`} />
                    <span className="text-xs font-bold text-slate-700">{bm.label}</span>
                  </div>
                  <div className="text-right tabular-nums">
                    <span className="text-sm font-bold font-mono text-slate-900">
                      {bm.volatility.toFixed(2)}%
                    </span>
                    <span className="ml-1.5 text-xs font-semibold text-slate-600">
                      ({bm.sp500Ratio.toFixed(2)}배)
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* 액셀 자산 & 완충 자산 가이드 배너 */}
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-600">
                액셀 · 완충 자산 정렬 기준
              </span>
              <div
                data-testid="risk-accel-buffer-sort-toggle"
                role="group"
                aria-label="액셀·완충 자산 정렬 기준"
                className="inline-flex items-center bg-slate-100 p-1 rounded-xl border border-slate-200/70"
              >
                {ACCEL_BUFFER_SORT_OPTIONS.map((opt) => {
                  const active = accelBufferSortBy === opt.key;
                  return (
                    <button
                      key={opt.key}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setAccelBufferSortBy(opt.key)}
                      className={`px-3 py-1 rounded-lg text-xs transition-all ${
                        active
                          ? 'bg-white text-slate-900 font-bold shadow-xs'
                          : 'text-slate-600 font-medium hover:text-slate-900'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <GuideBannerCard
                testId="risk-card-accel"
                title="액셀 자산"
                description="S&P 500 변동성 이상으로 흔들리며 포트폴리오 위험을 주도하는 자산입니다."
                items={accelSummary.assets}
                totalWeight={accelSummary.totalWeight}
                totalShare={accelSummary.totalShare}
                emptyText="표시할 액셀 자산이 없습니다."
                variant="amber"
                iconNode={<Flame className="w-4 h-4 text-amber-600" />}
                infoMetricKey="accel_buffer"
                sortBy={accelBufferSortBy}
              />
              <GuideBannerCard
                testId="risk-card-buffer"
                title="완충 자산"
                description="현금 및 S&P 500 대비 낮은 변동성으로 계좌 흔들림을 흡수하는 방어 자산입니다."
                items={bufferSummary.assets}
                totalWeight={bufferSummary.totalWeight}
                totalShare={bufferSummary.totalShare}
                emptyText="현재 완충 자산이 없습니다."
                variant="emerald"
                iconNode={<Shield className="w-4 h-4 text-emerald-600" />}
                sortBy={accelBufferSortBy}
              />
            </div>
          </div>

          {/* 중단 시각화 차트 섹션 (접기/펼치기 지원) */}
          <RiskChartsSection
            assets={simResult.assets.map((a) => ({
              ...a,
              weight: a.sim_weight,
              volatility_share: a.sim_volatility_share,
            }))}
            benchmarks={benchmarks}
            drawdownComparison={data.drawdown_comparison}
            simDrawdownSeries={simResult.simDrawdownSeries}
            isModified={simResult.isModified}
          />

          {/* 하단 실시간 매매 시뮬레이터 섹션 */}
          <div className="bg-white rounded-2xl border border-slate-200/80 shadow-sm overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-bold text-slate-800">
                  종목별 자체 변동성 및 흔들림 기여도 (실시간 매매 시뮬레이터)
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  종목 금액을 조절하면 매매 차액이 현금 잔고에 자동 정산되어 변동성 변화를 즉시 확인합니다.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {simResult.isCashShortage && (
                  <span
                    data-testid="cash-shortage-badge"
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-rose-50 border border-rose-200 text-rose-700 text-xs font-bold"
                  >
                    <AlertCircle className="w-3.5 h-3.5" />
                    <span>
                      현금 부족 ({formatCurrency(simResult.cashShortageAmount)})
                    </span>
                  </span>
                )}
                {simResult.isModified && (
                  <span className="px-2.5 py-1 rounded-full bg-blue-50 border border-blue-200 text-blue-700 text-xs font-semibold">
                    예상 변동성 {simResult.annualizedVolatility.toFixed(2)}% (
                    {simResult.deltaVolatilityPctp > 0 ? '+' : ''}
                    {simResult.deltaVolatilityPctp.toFixed(2)}%p)
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => setIsAddModalOpen(true)}
                  className="px-3 py-1.5 text-xs font-semibold rounded-xl border border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100 transition-colors"
                >
                  + 미보유/관심종목 편입 테스트
                </button>
                <button
                  type="button"
                  onClick={handleResetSimulation}
                  disabled={!simResult.isModified}
                  className="px-3 py-1.5 text-xs font-medium rounded-xl border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 transition-colors"
                >
                  시뮬레이션 초기화
                </button>
              </div>
            </div>

            {/* 여유자금 추가/인출 및 정렬 툴바 */}
            <div className="px-6 py-3 bg-slate-50/70 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <label
                  htmlFor="extra-cash-input"
                  className="text-xs font-semibold text-slate-600"
                >
                  여유자금 추가/인출
                </label>
                <input
                  id="extra-cash-input"
                  aria-label="여유자금 추가/인출"
                  type="number"
                  step={1000000}
                  value={extraCashKrw}
                  onChange={(e) => setExtraCashKrw(Number(e.target.value || 0))}
                  className="w-32 px-2.5 py-1 text-xs font-mono text-right bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-blue-500"
                />
                <button
                  type="button"
                  onClick={() => setExtraCashKrw((prev) => prev + 5000000)}
                  className="px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                >
                  +500만
                </button>
                <button
                  type="button"
                  onClick={() => setExtraCashKrw((prev) => prev + 10000000)}
                  className="px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 bg-white text-slate-700 hover:bg-slate-100"
                >
                  +1,000만
                </button>
                <button
                  type="button"
                  onClick={() => setExtraCashKrw(0)}
                  className="px-2.5 py-1 text-xs font-medium rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                >
                  0원
                </button>
              </div>

              <div className="flex items-center gap-1.5 text-xs">
                <span className="text-slate-500 mr-1">정렬:</span>
                {RISK_SORT_OPTIONS.map((opt) => (
                  <button
                    key={opt.key}
                    type="button"
                    onClick={() => handleSort(opt.key)}
                    className={`px-2.5 py-1 rounded-lg border transition-colors ${
                      sortKey === opt.key
                        ? 'bg-blue-50 border-blue-200 text-blue-700 font-semibold'
                        : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    {opt.desktopLabel}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-slate-50/80 text-[11px] font-semibold text-slate-500 uppercase tracking-wider border-b border-slate-200/80">
                    <th className="py-3 px-5">종목</th>
                    <th className="py-3 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => handleSort('valuation_krw')}
                        className="inline-flex items-center gap-1 hover:text-slate-800"
                      >
                        <span>보유 금액</span>
                        <ArrowUpDown className="w-3 h-3" />
                      </button>
                    </th>
                    <th className="py-3 px-4">매매 시뮬레이션 조절</th>
                    <th className="py-3 px-4 text-right">비중</th>
                    <th className="py-3 px-4 text-right">
                      <div className="inline-flex items-center justify-end gap-1">
                        <button
                          type="button"
                          onClick={() => handleSort('annualized_volatility')}
                          className="inline-flex items-center gap-1 hover:text-slate-800"
                        >
                          <span>자체 변동성</span>
                          <ArrowUpDown className="w-3 h-3" />
                        </button>
                        <RiskMetricPopoverTrigger metricKey="asset_vol" align="right" />
                      </div>
                    </th>
                    <th className="py-3 px-5 text-right">
                      <div className="inline-flex items-center justify-end gap-1">
                        <button
                          type="button"
                          onClick={() => handleSort('volatility_share')}
                          className="inline-flex items-center gap-1 hover:text-slate-800"
                        >
                          <span>흔들림 기여도</span>
                          <ArrowUpDown className="w-3 h-3" />
                        </button>
                        <RiskMetricPopoverTrigger metricKey="vol_share" align="right" />
                      </div>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-sm">
                  {sortedAssets.map((asset) => {
                    const sliderMax = Math.max(
                      10000000,
                      Math.round((asset.valuation_krw || 0) * 2),
                      Math.round(simResult.simTotalValuation || 0)
                    );
                    const formattedCashVal =
                      asset.is_cash && asset.sim_valuation_krw < 0 && !isMasked
                        ? `-${formatCurrency(Math.abs(asset.sim_valuation_krw))}`
                        : formatCurrency(asset.sim_valuation_krw);

                    return (
                      <tr
                        key={asset.ticker}
                        data-testid={`sim-row-${asset.ticker}`}
                        className={`transition-colors ${
                          asset.is_cash
                            ? 'bg-slate-50/70 font-medium'
                            : 'hover:bg-slate-50/70'
                        }`}
                      >
                        <td className="py-3.5 px-5">
                          <div className="font-semibold text-slate-800">{asset.name}</div>
                          <div className="text-[11px] text-slate-400 flex items-center gap-1.5 mt-0.5">
                            <span className="font-mono">{asset.ticker}</span>
                            <span>·</span>
                            <span>{asset.category_label}</span>
                          </div>
                        </td>
                        <td
                          className={`py-3.5 px-4 text-right font-mono ${
                            asset.is_cash && simResult.isCashShortage
                              ? 'text-rose-600 font-bold'
                              : 'text-slate-700'
                          }`}
                        >
                          {formattedCashVal}
                        </td>
                        <td className="py-3.5 px-4 min-w-[300px]">
                          {asset.is_cash ? (
                            <span className="text-xs text-slate-400">
                              매수/매도 차액 자동 정산 (최상단 고정)
                            </span>
                          ) : (
                            <div className="space-y-1.5">
                              <div className="flex items-center gap-2">
                                <input
                                  type="range"
                                  min={0}
                                  max={sliderMax}
                                  step={100000}
                                  value={asset.sim_valuation_krw}
                                  aria-label={`${asset.name} 시뮬레이션 슬라이더`}
                                  onChange={(e) =>
                                    handleSimValuationChange(asset.ticker, Number(e.target.value))
                                  }
                                  className="w-28 accent-blue-600 cursor-pointer"
                                />
                                <input
                                  type="number"
                                  min={0}
                                  step={100000}
                                  value={Math.round(asset.sim_valuation_krw)}
                                  aria-label={`${asset.name} 시뮬레이션 금액 입력`}
                                  onChange={(e) =>
                                    handleSimValuationChange(
                                      asset.ticker,
                                      Number(e.target.value || 0)
                                    )
                                  }
                                  className="w-28 px-2 py-1 text-xs font-mono text-right border border-slate-200 rounded-lg focus:outline-none focus:ring-1 focus:ring-blue-500"
                                />
                              </div>
                              <div className="flex flex-wrap items-center gap-1">
                                {[
                                  { label: '-500', delta: -5000000, action: 'sub-500' },
                                  { label: '-100', delta: -1000000, action: 'sub-100' },
                                  { label: '+100', delta: 1000000, action: 'add-100' },
                                  { label: '+500', delta: 5000000, action: 'add-500' },
                                ].map((btn) => (
                                  <button
                                    key={btn.action}
                                    type="button"
                                    data-action={btn.action}
                                    onClick={() =>
                                      handleSimValuationDelta(asset.ticker, btn.delta)
                                    }
                                    className="px-1.5 py-0.5 text-[11px] font-mono rounded border border-slate-200 bg-white text-slate-600 hover:bg-slate-100"
                                  >
                                    {btn.label}
                                  </button>
                                ))}
                                <button
                                  type="button"
                                  data-action="sell-all"
                                  onClick={() => handleSimValuationChange(asset.ticker, 0)}
                                  className="px-1.5 py-0.5 text-[11px] rounded border border-rose-200 bg-rose-50 text-rose-600 hover:bg-rose-100"
                                >
                                  전량매도
                                </button>
                              </div>
                            </div>
                          )}
                        </td>
                        <td className="py-3.5 px-4 text-right font-mono text-slate-600">
                          {asset.sim_weight.toFixed(1)}%
                        </td>
                        <td className="py-3.5 px-4 text-right font-mono text-slate-700">
                          {asset.annualized_volatility.toFixed(2)}%
                        </td>
                        <td className="py-3.5 px-5 text-right">
                          <div className="inline-flex items-center gap-2 justify-end">
                            <div className="w-20 h-1.5 bg-slate-100 rounded-full overflow-hidden hidden sm:block">
                              <div
                                className="h-full bg-blue-500 rounded-full"
                                style={{
                                  width: `${Math.max(
                                    0,
                                    Math.min(100, asset.sim_volatility_share)
                                  )}%`,
                                }}
                              />
                            </div>
                            <span className="font-mono font-bold text-slate-800 w-16 text-right">
                              {asset.sim_volatility_share.toFixed(2)}%
                            </span>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      <AddTickerModal
        isOpen={isAddModalOpen}
        onClose={() => setIsAddModalOpen(false)}
        onSelectTicker={handleSelectExtraTicker}
        existingTickers={existingTickerSet}
      />
    </div>
  );
}
