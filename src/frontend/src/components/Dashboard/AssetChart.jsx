import React from 'react';
import { XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, AreaChart, Area, ReferenceLine } from 'recharts';
import { TrendingUp, Filter } from 'lucide-react';
import { useMasking } from '../../contexts/MaskingContext';
import {
  BASE_INDEX,
  CHART_MODES,
  formatIndexPt,
  formatSignedPercent,
  isNegativeDrawdown,
  formatDrawdown,
  formatFullCurrency,
  formatDisplayDate,
  formatIndexAxis,
  formatShortCurrency,
  formatShortDateTick,
  getCurrentFilterName,
  buildChartDisplayData,
  getChartSummaryMetrics,
  resolveHoveredChartPoint,
  renderNullTooltip,
  useAssetChartState,
} from '../../utils/assetTrendDomain';

/* eslint-disable react-refresh/only-export-components */
export {
  BASE_INDEX,
  CHART_MODES,
  formatIndexPt,
  formatSignedPercent,
  isNegativeDrawdown,
  formatDrawdown,
  formatFullCurrency,
  formatDisplayDate,
  formatIndexAxis,
  formatShortCurrency,
  formatShortDateTick,
  getCurrentFilterName,
  buildChartDisplayData,
  getChartSummaryMetrics,
  resolveHoveredChartPoint,
  renderNullTooltip,
  useAssetChartState,
};
/* eslint-enable react-refresh/only-export-components */

/**
 * 자산 추이 시각화를 위한 데스크탑 라인 차트 컴포넌트입니다.
 *
 * @param {Object} props
 * @param {Object} props.data - 시계열 자산 데이터
 * @param {Array} props.data.history - 일자별 자산 합계 및 계좌별 데이터 리스트
 * @param {Array} props.data.accounts - 계좌 정보 리스트 (필터링용)
 * @param {string} [props.className='mb-10'] - 외부 컨테이너 추가 클래스
 */
const AssetChart = ({ data, className = 'mb-10' }) => {
  const { maskValue } = useMasking();
  const { history, accounts } = data || {};
  const {
    chartMode,
    filter,
    hoveredPoint,
    chartData,
    summary,
    currentFilterName,
    handleModeChange,
    handleFilterChange,
    handleChartMouseMove,
    clearHoveredPoint,
  } = useAssetChartState({ history, accounts });

  const formatCurrency = (val) => formatShortCurrency(val, maskValue);

  if (!history || history.length === 0) {
    return (
      <div className={`bg-white p-8 rounded-2xl border border-slate-200/80 shadow-xs text-center flex flex-col items-center justify-center ${className}`}>
        <TrendingUp className="mx-auto text-slate-300 mb-3" size={40} aria-hidden="true" />
        <p className="text-sm text-slate-500 font-medium">표시할 자산 추이 데이터가 없습니다.</p>
      </div>
    );
  }

  return (
    <div className={`bg-white p-5 md:p-6 rounded-2xl border border-slate-200/80 shadow-xs flex flex-col ${className}`}>
      <div className="flex flex-col gap-3 mb-4">
        <div>
          <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <TrendingUp className="text-blue-600" size={20} aria-hidden="true" />
            자산 추이
          </h2>
          <p className="text-slate-500 text-xs font-medium mt-1">
            {chartMode === 'index'
              ? '기준일(1,000.00 pt) 대비 입출금을 제외한 순수 투자 성과 지수 추이'
              : `시간에 따른 자산 평가액 변화 (${currentFilterName})`}
          </p>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex p-1 bg-slate-100 rounded-xl border border-slate-200/80">
            {CHART_MODES.map((tab) => {
              const isActive = chartMode === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => handleModeChange(tab.key)}
                  aria-pressed={isActive}
                  className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all ${
                    isActive
                      ? 'bg-white text-blue-600 shadow-sm'
                      : 'text-slate-500 hover:text-slate-900'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          {chartMode === 'asset' && (
            <div className="flex items-center gap-2">
              <Filter className="text-slate-400" size={18} />
              <select
                value={filter}
                onChange={(e) => handleFilterChange(e.target.value)}
                className="bg-slate-50 border-none text-slate-700 text-sm font-bold rounded-xl px-4 py-2 focus:ring-2 focus:ring-blue-500 outline-none cursor-pointer"
              >
                <option value="total">총 자산 합계</option>
                {accounts?.map((acc) => (
                  <option key={acc.id} value={`acc_${acc.id}`}>{acc.name}</option>
                ))}
              </select>
            </div>
          )}
        </div>
      </div>

      {/* 차트 위: 상시 요약 바 (항상 표시) */}
      <div
        data-testid="asset-chart-summary-bar"
        className="grid grid-cols-1 sm:grid-cols-3 gap-3 p-3.5 mb-3 rounded-xl bg-slate-50 border border-slate-200/80"
      >
        <div className="flex flex-col">
          <span className="text-xs font-semibold text-slate-400">
            {chartMode === 'index' ? '현재 수익 지수' : '현재 평가액'}
          </span>
          {chartMode === 'index' ? (
            <div className="flex flex-wrap items-baseline gap-2 mt-0.5">
              <span className="text-lg font-extrabold text-blue-600 tabular-nums">
                {formatIndexPt(summary.latestIndex)}
              </span>
              <span
                className={`text-xs font-bold px-2 py-0.5 rounded-full tabular-nums ${
                  summary.latestCumReturn >= 0
                    ? 'bg-emerald-50 text-emerald-600 border border-emerald-200'
                    : 'bg-rose-50 text-rose-600 border border-rose-200'
                }`}
              >
                {formatSignedPercent(summary.latestCumReturn)}
              </span>
            </div>
          ) : (
            <span className="mt-0.5 text-lg font-extrabold text-slate-800 tabular-nums">
              {formatFullCurrency(summary.latestValue, maskValue)}
            </span>
          )}
        </div>

        <div className="flex flex-col sm:border-l sm:border-slate-200/80 sm:pl-3">
          <span className="text-xs font-semibold text-slate-400">현재 낙폭 (DD)</span>
          <span
            className={`mt-0.5 text-lg font-extrabold tabular-nums ${
              isNegativeDrawdown(summary.currentDrawdown) ? 'text-rose-600' : 'text-emerald-600'
            }`}
          >
            {formatDrawdown(summary.currentDrawdown)}
          </span>
        </div>

        <div className="flex flex-col sm:border-l sm:border-slate-200/80 sm:pl-3">
          <span className="text-xs font-semibold text-slate-400">역대 최대 낙폭 (MDD)</span>
          <span className="mt-0.5 text-lg font-extrabold text-rose-600 tabular-nums">
            {formatDrawdown(summary.maxDrawdown)}
          </span>
        </div>
      </div>

      {/* 차트 영역 (플로팅 툴팁 제거, 세로 가이드선 및 포인트 강조 유지) */}
      <div className="h-[280px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={chartData}
            margin={{ top: 10, right: 10, left: 0, bottom: 0 }}
            onMouseMove={handleChartMouseMove}
            onMouseLeave={clearHoveredPoint}
          >
            <defs>
              <linearGradient id="colorVal" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#2563eb" stopOpacity={0.1} />
                <stop offset="95%" stopColor="#2563eb" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
            <XAxis
              dataKey="timestamp"
              type="number"
              domain={['dataMin', 'dataMax']}
              axisLine={false}
              tickLine={false}
              tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 500 }}
              dy={10}
              tickFormatter={formatShortDateTick}
            />
            <YAxis
              axisLine={false}
              tickLine={false}
              tick={{ fill: '#94a3b8', fontSize: 11, fontWeight: 500 }}
              tickFormatter={chartMode === 'index' ? formatIndexAxis : formatCurrency}
              domain={chartMode === 'index' ? ['auto', 'auto'] : [0, 'auto']}
              width={chartMode === 'index' ? 70 : 60}
            />
            {chartMode === 'index' && (
              <ReferenceLine
                y={BASE_INDEX}
                stroke="#94a3b8"
                strokeDasharray="4 4"
                strokeWidth={1.5}
              />
            )}
            <Tooltip
              content={renderNullTooltip}
              cursor={{ stroke: '#cbd5e1', strokeDasharray: '3 3', strokeWidth: 1.5 }}
            />
            <Area
              type="monotone"
              dataKey="displayValue"
              stroke="#2563eb"
              strokeWidth={3}
              fillOpacity={1}
              fill="url(#colorVal)"
              activeDot={{ r: 5.5, fill: '#2563eb', stroke: '#ffffff', strokeWidth: 2.5 }}
              animationDuration={1500}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      {/* 차트 아래: 고정 높이 호버 상세 바 (직전 대비 등락률 제외) */}
      <div
        data-testid="asset-chart-hover-bar"
        className={`mt-3 min-h-[48px] px-4 py-2.5 rounded-xl border flex flex-wrap items-center gap-x-6 gap-y-2 transition-colors ${
          hoveredPoint
            ? 'bg-blue-50/60 border-blue-200/80 justify-between'
            : 'bg-slate-50 border-slate-200/80 justify-center'
        }`}
      >
        {!hoveredPoint ? (
          <span className="text-xs font-medium text-slate-400">
            차트에 마우스를 올리면 해당 시점의 상세 정보가 표시됩니다.
          </span>
        ) : chartMode === 'asset' ? (
          <>
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-blue-600" />
              <span className="text-xs font-bold text-slate-700 tabular-nums">
                {formatDisplayDate(hoveredPoint.date)}
              </span>
              <span className="text-xs text-slate-400 font-medium">({currentFilterName})</span>
            </div>
            <div className="flex flex-wrap items-center gap-6">
              <div className="flex items-center gap-2">
                <span className="text-xs text-slate-500 font-medium">평가액</span>
                <span className="text-sm font-extrabold text-slate-800 tabular-nums">
                  {formatFullCurrency(hoveredPoint.displayValue, maskValue)}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-slate-500 font-medium">고점 대비 낙폭</span>
                <span
                  className={`text-sm font-extrabold tabular-nums ${
                    isNegativeDrawdown(hoveredPoint.drawdown) ? 'text-rose-600' : 'text-emerald-600'
                  }`}
                >
                  {formatDrawdown(hoveredPoint.drawdown)}
                </span>
              </div>
            </div>
          </>
        ) : (
          <>
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-blue-600" />
              <span className="text-xs font-bold text-slate-700 tabular-nums">
                {formatDisplayDate(hoveredPoint.date)}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-5">
              <div className="flex items-center gap-1.5">
                <span className="text-xs text-slate-500 font-medium">내 자산 지수</span>
                <span className="text-sm font-extrabold text-blue-600 tabular-nums">
                  {formatIndexPt(hoveredPoint.index)}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-xs text-slate-500 font-medium">기준일(1,000pt) 대비</span>
                <span
                  className={`text-sm font-extrabold tabular-nums ${
                    Number(hoveredPoint.index_cum_return_pct ?? 0) >= 0 ? 'text-emerald-600' : 'text-rose-600'
                  }`}
                >
                  {formatSignedPercent(hoveredPoint.index_cum_return_pct)}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-xs text-slate-500 font-medium">고점 대비 낙폭</span>
                <span
                  className={`text-sm font-extrabold tabular-nums ${
                    isNegativeDrawdown(hoveredPoint.drawdown) ? 'text-rose-600' : 'text-emerald-600'
                  }`}
                >
                  {formatDrawdown(hoveredPoint.drawdown)}
                </span>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default AssetChart;
