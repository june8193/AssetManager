import { useState, useEffect, useMemo, useCallback, useRef, forwardRef, useImperativeHandle } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from 'recharts';
import { AlertCircle, RefreshCw } from 'lucide-react';
import MobileMarketExtremeStatsCards from './MobileMarketExtremeStatsCards';
import { marketService } from '../../services/marketService';
import {
  MAJOR_INDICES,
  VIX_REFERENCE_LINES,
  getVixStatus,
  calculateMarketDateRange as calculateDateRange,
  buildMarketChartData,
  extractLatestVix,
  extractLatestDrawdown,
  resolveIndexPriceInfo,
} from '../../utils/marketDomain';
import { formatDrawdown, isNegativeDrawdown } from '../../utils/assetTrendDomain';

export { getVixStatus, calculateDateRange };

// 4대 대표 시장 지수 정의 (모바일 컬러 어댑터)
export const INDICES = MAJOR_INDICES.map((idx) => ({
  ...idx,
  color: idx.mobileColor,
}));

// 기간 필터 정의
export const PERIODS = [
  { value: '1Y', label: '1년' },
  { value: '3Y', label: '3년' },
  { value: '5Y', label: '5년' },
  { value: '10Y', label: '10년' },
  { value: 'ALL', label: '전체' },
];

// 단독 차트 서브탭 정의 (이모지 제거)
export const CHART_TABS = [
  {
    id: 'price',
    label: '지수 종가',
    title: (indexName) => `${indexName} 종가 추이`,
    unit: '단위: pt',
    bulletColor: (indexColor) => indexColor,
  },
  {
    id: 'mdd',
    label: '낙폭 (MDD)',
    title: (indexName) => `${indexName} 최대 낙폭 (MDD)`,
    unit: '단위: % (0% 고점 기준)',
    bulletColor: () => '#3182F6',
  },
  {
    id: 'vix',
    label: 'VIX 변동성',
    title: () => 'VIX 공포지수 변동성 (S&P 500)',
    unit: '단위: pt',
    bulletColor: () => '#6366F1',
  },
];

/**
 * 모바일 차트 하단 고정 높이 터치/호버 상세 바 (홈 화면 자산추이 차트와 통일)
 */
export function MobileSlimInspectorBar({ hoveredData, activeChartTab }) {
  return (
    <div
      data-testid="slim-inspector-bar"
      className={`min-h-[56px] px-3.5 py-2.5 rounded-xl flex items-center justify-between text-xs transition-colors ${
        hoveredData
          ? 'bg-[#E8F3FF]/60 border border-[#3182F6]/20'
          : 'bg-[#F9FAFB]'
      }`}
    >
      {hoveredData ? (
        <div data-testid="inspector-values" className="w-full space-y-1 tabular-nums">
          <div className="flex items-center justify-between gap-2">
            <span
              data-testid="inspector-date"
              className="text-xs font-semibold text-[#4E5968]"
            >
              {hoveredData.date}
            </span>

            <div
              data-testid="inspector-price-group"
              className={`flex items-center gap-1 px-1.5 py-0.5 rounded-md transition-all text-[11px] ${
                activeChartTab === 'price'
                  ? 'bg-white text-[#191F28] font-bold shadow-xs'
                  : 'text-[#6B7684] opacity-70'
              }`}
            >
              <span className="text-[10px] text-[#8B95A1]">지수</span>
              <span data-testid="inspector-price-value" className="font-semibold">
                {hoveredData.value !== undefined && hoveredData.value !== null
                  ? `${Number(hoveredData.value).toLocaleString(undefined, { maximumFractionDigits: 1 })} pt`
                  : '-'}
              </span>
            </div>
          </div>

          <div className="flex items-center justify-between gap-2 text-[11px]">
            <div
              data-testid="inspector-mdd-group"
              className={`flex items-center gap-1 px-1.5 py-0.5 rounded-md transition-all ${
                activeChartTab === 'mdd'
                  ? 'bg-[#E8F3FF] text-[#3182F6] font-bold'
                  : 'text-[#3182F6] opacity-70'
              }`}
            >
              <span className="text-[10px] opacity-80">MDD</span>
              <span data-testid="inspector-mdd-value" className="font-semibold">
                {hoveredData.mdd !== undefined && hoveredData.mdd !== null
                  ? `${Number(hoveredData.mdd).toFixed(2)}%`
                  : '-'}
              </span>
            </div>

            <div
              data-testid="inspector-vix-group"
              className={`flex items-center gap-1 px-1.5 py-0.5 rounded-md transition-all ${
                activeChartTab === 'vix'
                  ? 'bg-[#EEF2FF] text-[#4F46E5] font-bold'
                  : 'text-[#6366F1] opacity-70'
              }`}
            >
              <span className="text-[10px] opacity-80">VIX</span>
              <span data-testid="inspector-vix-value" className="font-semibold">
                {hoveredData.vix !== undefined && hoveredData.vix !== null
                  ? `${Number(hoveredData.vix).toFixed(2)} pt`
                  : '-'}
              </span>
            </div>
          </div>
        </div>
      ) : (
        <div
          data-testid="inspector-placeholder"
          className="flex items-center justify-between w-full text-xs text-[#8B95A1]"
        >
          <span>차트를 터치하여 날짜별 지표 탐색</span>
          <span className="text-[11px] text-[#B0B8C1]">지수 · MDD · VIX</span>
        </div>
      )}
    </div>
  );
}

function getChangeRateBadgeTone(rate) {
  if (rate > 0) return 'bg-[#FFF0F1] text-[#F04452]';
  if (rate < 0) return 'bg-[#E8F3FF] text-[#3182F6]';
  return 'bg-[#F2F4F6] text-[#8B95A1]';
}

function getDrawdownTextTone(drawdown) {
  if (drawdown === null) return 'text-[#8B95A1]';
  return isNegativeDrawdown(drawdown) ? 'text-[#3182F6]' : 'text-[#F04452]';
}

/**
 * 차트 위 상시 요약 바 (현재 지수 / 현재 DD | 현재 VIX)
 */
function MobileMarketChartSummaryBar({ priceInfo, latestDrawdown, latestVix, vixStatus }) {
  const hasPrice =
    priceInfo?.current_price !== undefined && priceInfo?.current_price !== null;
  const hasChangeRate =
    priceInfo?.change_rate !== undefined && priceInfo?.change_rate !== null;
  const numericRate = hasChangeRate ? Number(priceInfo.change_rate) : 0;

  return (
    <div
      data-testid="mobile-market-chart-summary-bar"
      className="px-3.5 py-3 rounded-xl bg-[#F9FAFB] space-y-2"
    >
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-[#E5E8EB]/80">
        <span className="text-xs font-medium text-[#6B7684]">현재 지수</span>
        <div className="flex items-center gap-2">
          <span
            data-testid="market-summary-price"
            className="text-sm font-bold text-[#191F28] tabular-nums"
          >
            {hasPrice
              ? `${Number(priceInfo.current_price).toLocaleString(undefined, {
                  minimumFractionDigits: 1,
                  maximumFractionDigits: 1,
                })} pt`
              : '-'}
          </span>
          {hasChangeRate && (
            <span
              data-testid="market-summary-change-rate"
              className={`text-[11px] font-semibold px-2 py-0.5 rounded-full tabular-nums ${getChangeRateBadgeTone(
                numericRate
              )}`}
            >
              {`${numericRate > 0 ? '+' : ''}${numericRate.toFixed(2)}%`}
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <div className="flex items-center justify-between gap-1">
          <span className="text-xs text-[#8B95A1]">현재 DD</span>
          <span
            data-testid="market-summary-current-dd"
            className={`text-xs font-bold tabular-nums ${getDrawdownTextTone(latestDrawdown)}`}
          >
            {latestDrawdown !== null ? formatDrawdown(latestDrawdown) : '-'}
          </span>
        </div>

        <div className="flex items-center justify-between gap-1 pl-2 border-l border-[#E5E8EB]">
          <span className="text-xs text-[#8B95A1]">현재 VIX</span>
          <div className="flex items-center gap-1">
            <span
              data-testid="market-summary-current-vix"
              className="text-xs font-bold text-[#6366F1] tabular-nums"
            >
              {latestVix !== null && latestVix !== undefined
                ? Number(latestVix).toFixed(2)
                : '-'}
            </span>
            {vixStatus && (
              <span
                data-testid="market-summary-vix-badge"
                className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${vixStatus.badgeClass}`}
              >
                {vixStatus.label}
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function ChartTooltipSync({ active, payload, onSync }) {
  useEffect(() => {
    if (active && payload && payload.length > 0 && payload[0]?.payload) {
      const nextPoint = payload[0].payload;
      onSync(nextPoint);
    } else if (!active) {
      onSync(null);
    }
  }, [active, payload, onSync]);
  return null;
}

/**
 * 모바일 시장 지수 분석 섹션 컴포넌트 (클린 라이트 톤)
 */
const MobileMarketIndexSection = forwardRef(function MobileMarketIndexSection(_, ref) {
  const [selectedTicker, setSelectedTicker] = useState('^GSPC');
  const [selectedPeriod, setSelectedPeriod] = useState('3Y');
  const [activeChartTab, setActiveChartTab] = useState('price'); // 'price' | 'mdd' | 'vix'
  const [hoveredData, setHoveredData] = useState(null);
  const [historicalData, setHistoricalData] = useState(null);
  const [indicesPrices, setIndicesPrices] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    setHoveredData(null);
  }, [activeChartTab, selectedTicker, selectedPeriod]);

  const activeIndexInfo = useMemo(() => {
    return INDICES.find((idx) => idx.ticker === selectedTicker) || INDICES[0];
  }, [selectedTicker]);

  const currentTabConfig = useMemo(() => {
    return CHART_TABS.find((tab) => tab.id === activeChartTab) || CHART_TABS[0];
  }, [activeChartTab]);

  const fetchIndicesPrices = useCallback(async ({ throwOnError = false } = {}) => {
    try {
      const [krResult, usResult] = await Promise.allSettled([
        marketService.getMarketIndices({ country: 'KR' }),
        marketService.getMarketIndices({ country: 'US' }),
      ]);

      if (throwOnError && krResult.status === 'rejected' && usResult.status === 'rejected') {
        throw krResult.reason || usResult.reason;
      }

      const priceMap = {};
      [krResult, usResult].forEach((result) => {
        if (result.status !== 'fulfilled') return;
        const list = Array.isArray(result.value) ? result.value : [];
        list.forEach((item) => {
          if (item && item.index_name) {
            priceMap[item.index_name] = {
              current_price: item.current_price,
              change_rate: item.change_rate,
            };
          }
        });
      });

      setIndicesPrices(priceMap);
    } catch (err) {
      if (throwOnError) throw err;
      console.warn('지수 시세 요약 패칭 실패:', err);
    }
  }, []);

  const fetchHistoricalData = useCallback(
    async (isCancelledCheck = () => false, { throwOnError = false } = {}) => {
      setLoading(true);
      setError(null);
      try {
        const { start_date, end_date } = calculateDateRange(selectedPeriod);
        const data = await marketService.getMarketAnalysisHistorical({
          ticker: selectedTicker,
          start_date,
          end_date,
        });
        if (!isCancelledCheck()) {
          setHistoricalData(data);
        }
        return data;
      } catch (err) {
        if (!isCancelledCheck()) {
          console.error(err);
          setError(err.message || '데이터 로딩 오류가 발생했습니다.');
        }
        if (throwOnError) throw err;
        return null;
      } finally {
        if (!isCancelledCheck()) {
          setLoading(false);
        }
      }
    },
    [selectedTicker, selectedPeriod]
  );

  useImperativeHandle(
    ref,
    () => ({
      refresh: () =>
        Promise.all([
          fetchIndicesPrices({ throwOnError: true }),
          fetchHistoricalData(() => false, { throwOnError: true }),
        ]),
    }),
    [fetchIndicesPrices, fetchHistoricalData]
  );

  useEffect(() => {
    fetchIndicesPrices();
  }, [fetchIndicesPrices]);

  useEffect(() => {
    let cancelled = false;
    fetchHistoricalData(() => cancelled);
    return () => {
      cancelled = true;
    };
  }, [fetchHistoricalData]);

  const chartData = useMemo(() => buildMarketChartData(historicalData), [historicalData]);

  const latestVix = useMemo(() => extractLatestVix(historicalData), [historicalData]);

  const latestDrawdown = useMemo(() => extractLatestDrawdown(historicalData), [historicalData]);

  const vixStatus = useMemo(() => getVixStatus(latestVix), [latestVix]);

  const activeIndexPriceInfo = useMemo(
    () => resolveIndexPriceInfo(indicesPrices, activeIndexInfo.name, chartData, true),
    [indicesPrices, activeIndexInfo.name, chartData]
  );

  const containerRef = useRef(null);
  const isInteractingRef = useRef(false);

  const handleInteractionEnd = useCallback(() => {
    isInteractingRef.current = false;
    setHoveredData(null);
  }, []);

  const handleTooltipSync = useCallback((nextPoint) => {
    if (!isInteractingRef.current) {
      setHoveredData(null);
      return;
    }
    setHoveredData(nextPoint);
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const onEnd = handleInteractionEnd;
    el.addEventListener('touchend', onEnd, { passive: true });
    el.addEventListener('touchcancel', onEnd, { passive: true });
    el.addEventListener('pointerup', onEnd, { passive: true });
    el.addEventListener('pointercancel', onEnd, { passive: true });

    return () => {
      el.removeEventListener('touchend', onEnd);
      el.removeEventListener('touchcancel', onEnd);
      el.removeEventListener('pointerup', onEnd);
      el.removeEventListener('pointercancel', onEnd);
    };
  }, [activeChartTab, handleInteractionEnd]);

  const getDataPointFromTouch = useCallback(
    (event) => {
      if (!chartData || chartData.length === 0) return null;
      const touch = event.touches?.[0] || event.changedTouches?.[0] || event;
      if (!touch || typeof touch.clientX !== 'number') return null;

      const container = containerRef.current;
      if (!container) return null;

      const rect = container.getBoundingClientRect();
      const chartLeft = rect.left + 5;
      const chartWidth = rect.width - 38 - 10;
      if (chartWidth <= 0) return null;

      const relX = touch.clientX - chartLeft;
      const ratio = Math.max(0, Math.min(1, relX / chartWidth));
      const index = Math.round(ratio * (chartData.length - 1));
      return chartData[index] || null;
    },
    [chartData]
  );

  const handleChartMove = useCallback(
    (state, event) => {
      isInteractingRef.current = true;
      if (state && state.activePayload && state.activePayload.length > 0 && state.activePayload[0]?.payload) {
        const nextPoint = state.activePayload[0].payload;
        setHoveredData((prev) => (prev?.date === nextPoint.date ? prev : nextPoint));
        return;
      }
      if (
        state &&
        state.activeTooltipIndex !== null &&
        state.activeTooltipIndex !== undefined &&
        chartData &&
        chartData[state.activeTooltipIndex]
      ) {
        const nextPoint = chartData[state.activeTooltipIndex];
        setHoveredData((prev) => (prev?.date === nextPoint.date ? prev : nextPoint));
        return;
      }
      if (event) {
        const point = getDataPointFromTouch(event);
        if (point) {
          setHoveredData((prev) => (prev?.date === point.date ? prev : point));
        }
      }
    },
    [chartData, getDataPointFromTouch]
  );

  const handleTouchStartDirect = useCallback(
    (e) => {
      isInteractingRef.current = true;
      const point = getDataPointFromTouch(e);
      if (point) {
        setHoveredData(point);
      }
    },
    [getDataPointFromTouch]
  );

  if (error && !loading) {
    return (
      <div
        data-testid="market-index-error"
        className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-6 text-center space-y-3 my-2"
      >
        <div className="w-10 h-10 rounded-full bg-[#FFF0F1] flex items-center justify-center text-[#F04452] mx-auto">
          <AlertCircle className="w-5 h-5" />
        </div>
        <h3 className="text-sm font-bold text-[#191F28]">데이터 로드 실패</h3>
        <p className="text-xs text-[#6B7684] leading-relaxed">{error}</p>
        <button
          type="button"
          onClick={() => fetchHistoricalData()}
          className="mt-2 py-2.5 px-4 bg-[#3182F6] hover:bg-[#1B64DA] text-white rounded-xl text-xs font-semibold transition-all"
        >
          다시 시도
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* 1. 4대 지수 가로 스크롤 칩 선택기 */}
      <div className="flex items-center gap-2 overflow-x-auto pb-0.5 no-scrollbar">
        {INDICES.map((idx) => {
          const isSelected = selectedTicker === idx.ticker;
          const priceInfo = resolveIndexPriceInfo(indicesPrices, idx.name, chartData, isSelected);

          const changeRate = priceInfo?.change_rate;
          const isUp = changeRate > 0;
          const isDown = changeRate < 0;

          return (
            <button
              key={idx.ticker}
              type="button"
              data-testid={`index-chip-${idx.ticker}`}
              aria-pressed={isSelected}
              aria-label={`${idx.name} 지수 선택, 현재가 ${priceInfo?.current_price ?? '정보 없음'}`}
              onClick={() => setSelectedTicker(idx.ticker)}
              className={`shrink-0 px-3.5 py-2.5 rounded-2xl text-left transition-all border min-w-[122px] bg-white ${
                isSelected
                  ? 'border-[#3182F6] ring-1 ring-[#3182F6]/20'
                  : 'border-[#E5E8EB]/60 hover:border-[#CBD5E1]'
              }`}
            >
              <div className="flex items-center justify-between gap-1 mb-0.5">
                <span className="text-[11px] font-semibold text-[#6B7684] truncate">{idx.name}</span>
                <span
                  className="w-2 h-2 rounded-full shrink-0"
                  style={{ backgroundColor: idx.color }}
                />
              </div>

              <div className="flex items-baseline justify-between gap-1.5 mt-1 tabular-nums">
                <span className="text-xs font-bold text-[#191F28]">
                  {priceInfo?.current_price !== undefined && priceInfo?.current_price !== null
                    ? Number(priceInfo.current_price).toLocaleString(undefined, {
                        maximumFractionDigits: 1,
                      })
                    : '-'}
                </span>

                <span
                  className={`text-[11px] font-semibold ${
                    isUp ? 'text-[#F04452]' : isDown ? 'text-[#3182F6]' : 'text-[#8B95A1]'
                  }`}
                >
                  {changeRate !== undefined && changeRate !== null
                    ? `${isUp ? '+' : ''}${Number(changeRate).toFixed(2)}%`
                    : '-'}
                </span>
              </div>
            </button>
          );
        })}
      </div>

      {/* 2. VIX 상태 요약 카드 & 기간 필터 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {/* VIX 상태 카드 */}
        <div
          data-testid="vix-summary-card"
          className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-3.5 flex items-center justify-between"
        >
          <div>
            <div className="flex items-center gap-1.5">
              <span className="text-xs font-bold text-[#191F28]">VIX 공포지수</span>
              {vixStatus && (
                <span
                  data-testid="vix-risk-badge"
                  className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${vixStatus.badgeClass}`}
                >
                  {vixStatus.label}
                </span>
              )}
            </div>
            <p className="text-[11px] text-[#8B95A1] font-medium mt-0.5">
              {vixStatus?.description || '변동성 데이터 산출 중'}
            </p>
          </div>

          <div className="text-right tabular-nums">
            <span
              data-testid="vix-latest-value"
              className="text-base font-bold text-[#191F28] tracking-tight"
            >
              {latestVix !== null && latestVix !== undefined ? Number(latestVix).toFixed(2) : '-'}
            </span>
            <span className="text-[11px] text-[#8B95A1] ml-0.5">pt</span>
          </div>
        </div>

        {/* 기간 필터 버튼 그룹 */}
        <div className="flex bg-[#E5E8EB]/70 p-1 rounded-xl items-center justify-between gap-0.5">
          {PERIODS.map((p) => {
            const isSelected = selectedPeriod === p.value;
            return (
              <button
                key={p.value}
                type="button"
                aria-pressed={isSelected}
                onClick={() => setSelectedPeriod(p.value)}
                className={`flex-1 py-1.5 text-xs rounded-lg transition-all text-center ${
                  isSelected
                    ? 'bg-white text-[#191F28] font-semibold shadow-xs'
                    : 'text-[#6B7684] hover:text-[#191F28] font-medium'
                }`}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* 3. 1화면 1차트 서브탭 스위처 및 대형 단독 뷰 */}
      <section
        data-testid="mobile-stacked-chart-card"
        className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-4 space-y-3 relative"
      >
        {loading && (
          <div className="absolute inset-0 bg-white/80 backdrop-blur-xs rounded-2xl z-20 flex items-center justify-center gap-2">
            <RefreshCw className="w-4 h-4 text-[#3182F6] animate-spin" />
            <span className="text-xs text-[#4E5968] font-medium">차트 갱신 중...</span>
          </div>
        )}

        {/* 서브탭 스위처: [지수 종가 | 낙폭 (MDD) | VIX 변동성] */}
        <div className="flex bg-[#F2F4F6] p-1 rounded-xl gap-1">
          {CHART_TABS.map((tab) => {
            const isSelected = activeChartTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                data-testid={`chart-tab-${tab.id}`}
                aria-pressed={isSelected}
                onClick={() => setActiveChartTab(tab.id)}
                className={`flex-1 py-1.5 text-xs rounded-lg transition-all flex items-center justify-center ${
                  isSelected
                    ? 'bg-white text-[#191F28] shadow-xs font-semibold'
                    : 'text-[#6B7684] hover:text-[#191F28] font-medium'
                }`}
              >
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* 차트 헤더 */}
        <div className="flex items-center justify-between pb-1.5 border-b border-[#F2F4F6]">
          <div className="flex items-center gap-2">
            <div
              className="w-2 h-2 rounded-full"
              style={{
                backgroundColor: currentTabConfig.bulletColor(activeIndexInfo.color),
              }}
            />
            <h2 className="text-xs font-bold text-[#191F28]">
              {currentTabConfig.title(activeIndexInfo.name)}
            </h2>
            <span className="text-[10px] text-[#8B95A1]">
              {currentTabConfig.unit}
            </span>
          </div>
          {activeChartTab === 'vix' && (
            <div data-testid="vix-legend-badges" className="flex items-center gap-1.5">
              {VIX_REFERENCE_LINES.map((line) => (
                <span
                  key={line.y}
                  data-testid={line.testId}
                  className={`text-[10px] font-semibold px-2 py-0.5 rounded-full flex items-center gap-1 ${line.mobileBadgeClass}`}
                >
                  {line.label}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* 차트 위: 상시 요약 바 (현재 지수 / 현재 DD | 현재 VIX) */}
        <MobileMarketChartSummaryBar
          priceInfo={activeIndexPriceInfo}
          latestDrawdown={latestDrawdown}
          latestVix={latestVix}
          vixStatus={vixStatus}
        />

        {/* [1단] 지수 종가 */}
        {activeChartTab === 'price' && (
          <div data-testid="chart-tier-price" className="space-y-1">
            <div
              ref={containerRef}
              data-testid="mobile-chart-canvas-container"
              className="h-[260px] w-full touch-none select-none"
              onTouchStart={handleTouchStartDirect}
              onPointerDown={handleTouchStartDirect}
              onMouseLeave={handleInteractionEnd}
              onTouchEnd={handleInteractionEnd}
              onTouchCancel={handleInteractionEnd}
            >
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={chartData}
                  syncId="mobileMarketChart"
                  onMouseMove={handleChartMove}
                  onTouchStart={handleChartMove}
                  onTouchMove={handleChartMove}
                  onTouchEnd={handleInteractionEnd}
                  onTouchCancel={handleInteractionEnd}
                  onMouseLeave={handleInteractionEnd}
                >
                  <defs>
                    <linearGradient id="mobilePriceGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={activeIndexInfo.color} stopOpacity={0.18} />
                      <stop offset="95%" stopColor={activeIndexInfo.color} stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#F2F4F6" vertical={false} />
                  <XAxis
                    dataKey="date"
                    stroke="#8B95A1"
                    fontSize={9}
                    tickLine={false}
                    axisLine={false}
                    dy={4}
                    tickFormatter={(str) => (str ? str.slice(2, 7) : '')}
                  />
                  <YAxis
                    orientation="right"
                    stroke="#8B95A1"
                    fontSize={9}
                    tickLine={false}
                    axisLine={false}
                    width={38}
                    domain={['dataMin - 10', 'dataMax + 10']}
                    tickFormatter={(val) => Math.round(val).toLocaleString()}
                  />
                  <Tooltip
                    cursor={{ stroke: '#CBD5E1', strokeWidth: 1, strokeDasharray: '3 3' }}
                    content={<ChartTooltipSync onSync={handleTooltipSync} />}
                  />
                  <Area
                    type="monotone"
                    dataKey="value"
                    stroke={activeIndexInfo.color}
                    strokeWidth={2}
                    fill="url(#mobilePriceGradient)"
                    dot={false}
                    activeDot={{ r: 4, strokeWidth: 0, fill: activeIndexInfo.color }}
                    className="pointer-events-none"
                    style={{ pointerEvents: 'none' }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {/* [2단] 최대 낙폭 (MDD %) */}
        {activeChartTab === 'mdd' && (
          <div data-testid="chart-tier-mdd" className="space-y-1">
            <div
              ref={containerRef}
              data-testid="mobile-chart-canvas-container"
              className="h-[260px] w-full touch-none select-none"
              onTouchStart={handleTouchStartDirect}
              onPointerDown={handleTouchStartDirect}
              onMouseLeave={handleInteractionEnd}
              onTouchEnd={handleInteractionEnd}
              onTouchCancel={handleInteractionEnd}
            >
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={chartData}
                  syncId="mobileMarketChart"
                  onMouseMove={handleChartMove}
                  onTouchStart={handleChartMove}
                  onTouchMove={handleChartMove}
                  onTouchEnd={handleInteractionEnd}
                  onTouchCancel={handleInteractionEnd}
                  onMouseLeave={handleInteractionEnd}
                >
                  <defs>
                    <linearGradient id="mobileMddGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#3182F6" stopOpacity={0.18} />
                      <stop offset="95%" stopColor="#3182F6" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#F2F4F6" vertical={false} />
                  <XAxis
                    dataKey="date"
                    stroke="#8B95A1"
                    fontSize={9}
                    tickLine={false}
                    axisLine={false}
                    dy={4}
                    tickFormatter={(str) => (str ? str.slice(2, 7) : '')}
                  />
                  <YAxis
                    orientation="right"
                    stroke="#8B95A1"
                    fontSize={9}
                    tickLine={false}
                    axisLine={false}
                    width={38}
                    domain={['dataMin - 2', 0]}
                    tickFormatter={(val) => `${Math.round(val)}%`}
                  />
                  <Tooltip
                    cursor={{ stroke: '#CBD5E1', strokeWidth: 1, strokeDasharray: '3 3' }}
                    content={<ChartTooltipSync onSync={handleTooltipSync} />}
                  />
                  <Area
                    type="monotone"
                    dataKey="mdd"
                    stroke="#3182F6"
                    strokeWidth={1.8}
                    fill="url(#mobileMddGradient)"
                    dot={false}
                    activeDot={{ r: 3, strokeWidth: 0, fill: '#3182F6' }}
                    className="pointer-events-none"
                    style={{ pointerEvents: 'none' }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {/* [3단] VIX 변동성 */}
        {activeChartTab === 'vix' && (
          <div data-testid="chart-tier-vix" className="space-y-1">
            <div
              ref={containerRef}
              data-testid="mobile-chart-canvas-container"
              className="h-[260px] w-full touch-none select-none"
              onTouchStart={handleTouchStartDirect}
              onPointerDown={handleTouchStartDirect}
              onMouseLeave={handleInteractionEnd}
              onTouchEnd={handleInteractionEnd}
              onTouchCancel={handleInteractionEnd}
            >
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={chartData}
                  syncId="mobileMarketChart"
                  onMouseMove={handleChartMove}
                  onTouchStart={handleChartMove}
                  onTouchMove={handleChartMove}
                  onTouchEnd={handleInteractionEnd}
                  onTouchCancel={handleInteractionEnd}
                  onMouseLeave={handleInteractionEnd}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#F2F4F6" vertical={false} />
                  <XAxis
                    dataKey="date"
                    stroke="#8B95A1"
                    fontSize={9}
                    tickLine={false}
                    axisLine={false}
                    dy={4}
                    tickFormatter={(str) => (str ? str.slice(2, 7) : '')}
                  />
                  <YAxis
                    orientation="right"
                    stroke="#8B95A1"
                    fontSize={9}
                    tickLine={false}
                    axisLine={false}
                    width={38}
                    domain={[0, (max) => Math.max(45, Math.ceil(max + 2))]}
                    tickFormatter={(val) => Math.round(val).toString()}
                  />
                  <Tooltip
                    cursor={{ stroke: '#CBD5E1', strokeWidth: 1, strokeDasharray: '3 3' }}
                    content={<ChartTooltipSync onSync={handleTooltipSync} />}
                  />
                  {VIX_REFERENCE_LINES.map((line) => (
                    <ReferenceLine
                      key={line.y}
                      y={line.y}
                      stroke={line.mobileStroke || line.stroke}
                      strokeDasharray="4 3"
                      strokeWidth={1.2}
                    />
                  ))}
                  <Line
                    type="monotone"
                    dataKey="vix"
                    stroke="#6366F1"
                    strokeWidth={1.8}
                    dot={false}
                    activeDot={{ r: 3, strokeWidth: 0, fill: '#6366F1' }}
                    className="pointer-events-none"
                    style={{ pointerEvents: 'none' }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {/* 차트 아래: 고정 높이 터치/호버 상세 바 */}
        <MobileSlimInspectorBar
          hoveredData={hoveredData}
          activeChartTab={activeChartTab}
        />
      </section>

      {/* 4. 기간 내 2대 극단값 분석 카드 */}
      <MobileMarketExtremeStatsCards chartData={chartData} />
    </div>
  );
});

export default MobileMarketIndexSection;
