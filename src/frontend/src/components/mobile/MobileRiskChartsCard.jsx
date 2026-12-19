import { useState, useMemo, useId } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Legend,
  ReferenceLine,
  LabelList,
} from 'recharts';
import { BarChart3, TrendingDown, ChevronUp, ChevronDown } from 'lucide-react';
import { buildVolatilityBarData, buildDrawdownChartData } from '../../utils/riskDomain';
import { RiskMetricSheetTrigger } from '../Risk/RiskMetricInfo';

const MAX_DEFAULT_BAR_ITEMS = 8;

const MDD_SERIES = [
  {
    key: 'current',
    label: '내 포트폴리오',
    stroke: '#3182F6',
    strokeWidth: 2.5,
    strokeDasharray: undefined,
    dotCls: 'bg-[#3182F6]',
    labelCls: 'text-[#3182F6] font-semibold',
    valueCls: 'font-bold text-[#191F28]',
  },
  {
    key: 'sp500',
    label: 'S&P 500',
    stroke: '#94A3B8',
    strokeWidth: 1.5,
    strokeDasharray: '4 4',
    dotCls: 'bg-[#94A3B8]',
    labelCls: 'text-[#64748B]',
    valueCls: 'font-semibold text-[#4E5968]',
  },
  {
    key: 'nasdaq',
    label: 'NASDAQ',
    stroke: '#F59E0B',
    strokeWidth: 1.5,
    strokeDasharray: '4 4',
    dotCls: 'bg-[#F59E0B]',
    labelCls: 'text-[#D97706]',
    valueCls: 'font-semibold text-[#4E5968]',
  },
  {
    key: 'kospi',
    label: 'KOSPI',
    stroke: '#EC4899',
    strokeWidth: 1.5,
    strokeDasharray: '4 4',
    dotCls: 'bg-[#EC4899]',
    labelCls: 'text-[#DB2777]',
    valueCls: 'font-semibold text-[#4E5968]',
  },
];

// 내 포트폴리오 라인이 벤치마크 점선 위에 그려지도록 역순 렌더링
const MDD_CHART_SERIES = [...MDD_SERIES].reverse();

/**
 * 모바일 리스크 시각화 2종 차트 카드(변동성 vs 기여도, 벤치마크 대비 MDD 방어력) 컴포넌트입니다.
 *
 * @param {object} props - 컴포넌트 속성
 * @param {Array} props.assets - 자산별 변동성 및 기여도 목록
 * @param {object} props.benchmarks - 벤치마크(sp500, nasdaq, kospi) 통계 객체
 * @param {object} props.drawdownComparison - 일별 낙폭 비교 시계열 데이터
 */
export default function MobileRiskChartsCard({
  assets = [],
  benchmarks = {},
  drawdownComparison = null,
  onOpenMetricInfo = null,
}) {
  const [activeTab, setActiveTab] = useState('bar');
  const [collapsed, setCollapsed] = useState(false);
  const [showAllBars, setShowAllBars] = useState(false);
  const scrubberId = useId();

  const sortedBarData = useMemo(
    () => buildVolatilityBarData(assets, { maxNameLength: 9, sortByShareDesc: true }),
    [assets]
  );

  const hasMoreThanLimit = sortedBarData.length > MAX_DEFAULT_BAR_ITEMS;
  const visibleBarData = useMemo(() => {
    if (!hasMoreThanLimit || showAllBars) return sortedBarData;
    return sortedBarData.slice(0, MAX_DEFAULT_BAR_ITEMS);
  }, [sortedBarData, hasMoreThanLimit, showAllBars]);

  const mddData = useMemo(
    () => buildDrawdownChartData(drawdownComparison),
    [drawdownComparison]
  );

  const [mddSelection, setMddSelection] = useState({ data: mddData, index: null });

  const activeMddIndex = useMemo(() => {
    if (mddData.length === 0) return -1;
    if (mddSelection.data === mddData && mddSelection.index !== null) {
      return Math.min(Math.max(0, mddSelection.index), mddData.length - 1);
    }
    return mddData.length - 1;
  }, [mddData, mddSelection]);

  const selectedMddPoint = activeMddIndex >= 0 ? mddData[activeMddIndex] : null;

  const handleSelectMddIndex = (nextIndex) => {
    if (mddData.length === 0) return;
    const clamped = Math.min(Math.max(0, Number(nextIndex)), mddData.length - 1);
    setMddSelection({ data: mddData, index: clamped });
  };

  const handleMddChartInteract = (chartState) => {
    if (!chartState || mddData.length === 0) return;
    if (typeof chartState.activeTooltipIndex === 'number' && chartState.activeTooltipIndex >= 0) {
      handleSelectMddIndex(chartState.activeTooltipIndex);
      return;
    }
    if (chartState.activeLabel) {
      const idx = mddData.findIndex((item) => item.date === chartState.activeLabel);
      if (idx >= 0) handleSelectMddIndex(idx);
    }
  };

  const sp500Vol = benchmarks?.sp500?.annualized_volatility ?? 0;
  const nasdaqVol = benchmarks?.nasdaq?.annualized_volatility ?? 0;
  const barChartHeight = Math.max(220, visibleBarData.length * 36 + 44);

  return (
    <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl overflow-hidden">
      {/* 상단 탭 및 접기/펼치기 헤더 */}
      <div className="px-4 py-3 border-b border-[#F2F4F6] flex items-center justify-between gap-2">
        <div
          role="tablist"
          aria-label="리스크 차트 유형"
          className="flex items-center gap-1 bg-[#F2F4F6] p-1 rounded-xl flex-1 min-w-0"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'bar'}
            onClick={() => {
              setActiveTab('bar');
              if (collapsed) setCollapsed(false);
            }}
            className={`flex-1 inline-flex items-center justify-center gap-1 py-1.5 px-2 text-[11px] rounded-lg transition-all whitespace-nowrap ${
              activeTab === 'bar'
                ? 'bg-white text-[#191F28] shadow-xs font-semibold'
                : 'text-[#6B7684] hover:text-[#191F28] font-medium'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5 shrink-0" />
            <span>변동성 vs 기여도</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'mdd'}
            onClick={() => {
              setActiveTab('mdd');
              if (collapsed) setCollapsed(false);
            }}
            className={`flex-1 inline-flex items-center justify-center gap-1 py-1.5 px-2 text-[11px] rounded-lg transition-all whitespace-nowrap ${
              activeTab === 'mdd'
                ? 'bg-white text-[#191F28] shadow-xs font-semibold'
                : 'text-[#6B7684] hover:text-[#191F28] font-medium'
            }`}
          >
            <TrendingDown className="w-3.5 h-3.5 shrink-0" />
            <span>MDD 방어력</span>
          </button>
        </div>

        <button
          type="button"
          onClick={() => setCollapsed((prev) => !prev)}
          aria-label={collapsed ? '차트 펼치기' : '차트 접기'}
          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-medium text-[#4E5968] bg-[#F2F4F6] rounded-xl hover:bg-[#E5E8EB] transition-colors shrink-0"
        >
          {collapsed ? (
            <>
              <ChevronDown className="w-3.5 h-3.5" />
              <span>펼치기</span>
            </>
          ) : (
            <>
              <ChevronUp className="w-3.5 h-3.5" />
              <span>접기</span>
            </>
          )}
        </button>
      </div>

      {!collapsed && (
        <div className="p-4" data-testid="mobile-risk-chart-panel">
          {activeTab === 'bar' ? (
            <div
              data-testid="mobile-volatility-bar-chart"
              data-visible-count={visibleBarData.length}
              className="space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#6B7684]">
                <span>자체 변동성(%) 및 흔들림 기여도(%)</span>
                <div className="flex items-center gap-2.5 text-[10px] font-medium tabular-nums">
                  {sp500Vol > 0 && (
                    <span className="text-[#00A870]">S&amp;P {sp500Vol.toFixed(1)}%</span>
                  )}
                  {nasdaqVol > 0 && (
                    <span className="text-[#D97706]">NDX {nasdaqVol.toFixed(1)}%</span>
                  )}
                </div>
              </div>

              {visibleBarData.length === 0 ? (
                <div className="py-8 text-center text-xs text-[#8B95A1]">
                  표시할 보유 종목 변동성 데이터가 없습니다.
                </div>
              ) : (
                <div style={{ height: `${barChartHeight}px` }} className="w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      layout="vertical"
                      data={visibleBarData}
                      margin={{ top: 4, right: 44, left: 4, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E5E8EB" horizontal={false} />
                      <XAxis
                        type="number"
                        tick={{ fontSize: 10, fill: '#8B95A1' }}
                        tickFormatter={(v) => `${v}%`}
                      />
                      <YAxis
                        type="category"
                        dataKey="name"
                        width={76}
                        tick={{ fontSize: 11, fill: '#191F28' }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      {sp500Vol > 0 && (
                        <ReferenceLine
                          x={sp500Vol}
                          stroke="#00A870"
                          strokeDasharray="4 4"
                        />
                      )}
                      {nasdaqVol > 0 && (
                        <ReferenceLine
                          x={nasdaqVol}
                          stroke="#D97706"
                          strokeDasharray="4 4"
                        />
                      )}
                      <Bar
                        dataKey="annualized_volatility"
                        name="자체 변동성 (%)"
                        fill="#6366F1"
                        barSize={8}
                        radius={[0, 4, 4, 0]}
                        isAnimationActive={false}
                      >
                        <LabelList
                          dataKey="annualized_volatility"
                          position="right"
                          formatter={(v) => `${Number(v).toFixed(1)}%`}
                          style={{ fontSize: 10, fill: '#4E5968', fontWeight: 600 }}
                        />
                      </Bar>
                      <Bar
                        dataKey="volatility_share"
                        name="흔들림 기여도 (%)"
                        fill="#3182F6"
                        barSize={8}
                        radius={[0, 4, 4, 0]}
                        isAnimationActive={false}
                      >
                        <LabelList
                          dataKey="volatility_share"
                          position="right"
                          formatter={(v) => `${Number(v).toFixed(1)}%`}
                          style={{ fontSize: 10, fill: '#3182F6', fontWeight: 600 }}
                        />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}

              {hasMoreThanLimit && (
                <button
                  type="button"
                  data-testid="risk-bar-toggle-all"
                  onClick={() => setShowAllBars((prev) => !prev)}
                  className="w-full py-2 px-3 rounded-xl bg-[#F2F4F6] hover:bg-[#E5E8EB] text-[11px] font-semibold text-[#4E5968] transition-colors"
                >
                  {showAllBars
                    ? '상위 8개만 보기'
                    : `전체 보기 (총 ${sortedBarData.length}개)`}
                </button>
              )}
            </div>
          ) : (
            <div data-testid="mobile-mdd-line-chart" className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[11px] text-[#6B7684]">
                  고점 대비 누적 낙폭(Drawdown %) 추이를 3대 시장 지수와 비교합니다.
                </p>
                <RiskMetricSheetTrigger metricKey="mdd_defense" onOpen={onOpenMetricInfo} />
              </div>

              {mddData.length === 0 ? (
                <div className="py-8 text-center text-xs text-[#8B95A1]">
                  낙폭 비교 시계열 데이터가 없습니다.
                </div>
              ) : (
                <>
                  {selectedMddPoint && (
                    <div
                      data-testid="mobile-mdd-summary-bar"
                      className="rounded-xl bg-[#F9FAFB] border border-[#E5E8EB]/80 px-3 py-2.5 space-y-2"
                    >
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="text-[#6B7684] font-medium">선택 시점</span>
                        <span className="font-semibold text-[#191F28] tabular-nums">
                          {selectedMddPoint.date}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 text-[11px] tabular-nums">
                        {MDD_SERIES.map((item) => (
                          <div key={item.key} className="flex items-center justify-between">
                            <span className={`inline-flex items-center gap-1.5 ${item.labelCls}`}>
                              <span className={`w-2 h-2 rounded-full ${item.dotCls}`} />
                              {item.label}
                            </span>
                            <span className={item.valueCls}>
                              {Number(selectedMddPoint[item.key] ?? 0).toFixed(2)}%
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={mddData}
                        margin={{ top: 8, right: 8, left: -12, bottom: 4 }}
                        onClick={handleMddChartInteract}
                        onTouchMove={handleMddChartInteract}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#E5E8EB" />
                        <XAxis
                          dataKey="date"
                          tick={{ fontSize: 10, fill: '#8B95A1' }}
                          minTickGap={28}
                        />
                        <YAxis
                          tick={{ fontSize: 10, fill: '#8B95A1' }}
                          tickFormatter={(v) => `${v}%`}
                          domain={['auto', 0]}
                        />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        {selectedMddPoint && (
                          <ReferenceLine
                            x={selectedMddPoint.date}
                            stroke="#3182F6"
                            strokeDasharray="3 3"
                          />
                        )}
                        {MDD_CHART_SERIES.map((series) => (
                          <Line
                            key={series.key}
                            type="monotone"
                            dataKey={series.key}
                            name={series.label}
                            stroke={series.stroke}
                            strokeWidth={series.strokeWidth}
                            dot={false}
                            strokeDasharray={series.strokeDasharray}
                            isAnimationActive={false}
                          />
                        ))}
                      </LineChart>
                    </ResponsiveContainer>
                  </div>

                  <div className="pt-1 space-y-1">
                    <div className="flex items-center justify-between text-[10px] text-[#8B95A1] tabular-nums">
                      <span>{mddData[0].date}</span>
                      <label htmlFor={scrubberId} className="font-medium text-[#6B7684]">
                        시점 탐색
                      </label>
                      <span>{mddData[mddData.length - 1].date}</span>
                    </div>
                    <input
                      id={scrubberId}
                      type="range"
                      min={0}
                      max={Math.max(0, mddData.length - 1)}
                      step={1}
                      value={activeMddIndex}
                      disabled={mddData.length <= 1}
                      aria-label="MDD 시점 탐색"
                      aria-valuetext={selectedMddPoint?.date || ''}
                      onChange={(e) => handleSelectMddIndex(e.target.value)}
                      className="w-full h-2 accent-[#3182F6] cursor-pointer disabled:opacity-50"
                    />
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
