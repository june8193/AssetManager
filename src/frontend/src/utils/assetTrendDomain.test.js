import { describe, it, expect } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import {
  BASE_INDEX,
  CHART_MODES,
  formatIndexPt,
  formatSignedPercent,
  isNegativeDrawdown,
  formatDrawdown,
  formatFullCurrency,
  formatDisplayDate,
  formatShortCurrency,
  getCurrentFilterName,
  buildChartDisplayData,
  getChartSummaryMetrics,
  resolveHoveredChartPoint,
  useAssetChartState,
} from './assetTrendDomain';

const sampleHistory = [
  { date: '2026-08-01', total: 100000000, acc_1: 60000000, index: 1000.0, index_cum_return_pct: 0.0 },
  { date: '2026-08-02', total: 120000000, acc_1: 72000000, index: 1200.0, index_cum_return_pct: 20.0 },
  { date: '2026-08-03', total: 108000000, acc_1: 64800000, index: 1080.0, index_cum_return_pct: 8.0 },
];

const sampleAccounts = [{ id: 1, name: 'KB증권' }];

describe('assetTrendDomain', () => {
  it('기본 상수와 포맷터가 올바른 문자열을 반환해야 한다', () => {
    expect(BASE_INDEX).toBe(1000);
    expect(CHART_MODES.map((m) => m.key)).toEqual(['asset', 'index']);
    expect(formatIndexPt(1284.5)).toBe('1,284.50 pt');
    expect(formatSignedPercent(12.345)).toBe('+12.35%');
    expect(formatSignedPercent(-3.1)).toBe('-3.10%');
    expect(isNegativeDrawdown(-0.01)).toBe(true);
    expect(isNegativeDrawdown(-0.001)).toBe(false);
    expect(formatDrawdown(-0.001)).toBe('0.00%');
    expect(formatDrawdown(-10.5)).toBe('-10.50%');
    expect(formatDisplayDate('2026-08-03')).toBe('2026.08.03');
    expect(formatFullCurrency(1234567)).toBe('1,234,567 원');
    expect(formatShortCurrency(150000000)).toBe('1.5 억');
    expect(getCurrentFilterName('total', sampleAccounts)).toBe('총 자산');
    expect(getCurrentFilterName('acc_1', sampleAccounts)).toBe('KB증권');
  });

  it('buildChartDisplayData와 getChartSummaryMetrics는 낙폭과 최신 요약을 정확히 계산해야 한다', () => {
    const assetData = buildChartDisplayData(sampleHistory, 'asset', 'total');
    expect(assetData).toHaveLength(3);
    expect(assetData[1].drawdown).toBe(0);
    expect(assetData[2].drawdown).toBeCloseTo(-10, 5);

    const summary = getChartSummaryMetrics(assetData);
    expect(summary.latestValue).toBe(108000000);
    expect(summary.currentDrawdown).toBeCloseTo(-10, 5);
    expect(summary.maxDrawdown).toBeCloseTo(-10, 5);

    const indexData = buildChartDisplayData(sampleHistory, 'index', 'total');
    const indexSummary = getChartSummaryMetrics(indexData);
    expect(indexSummary.latestIndex).toBe(1080);
    expect(indexSummary.latestCumReturn).toBe(8);
  });

  it('resolveHoveredChartPoint는 활성 인덱스 또는 페이로드에서 포인트를 추출해야 한다', () => {
    const chartData = buildChartDisplayData(sampleHistory, 'asset', 'total');
    expect(resolveHoveredChartPoint({ isTooltipActive: true, activeTooltipIndex: 1 }, chartData)).toEqual(chartData[1]);
    expect(resolveHoveredChartPoint({ isTooltipActive: false, activeTooltipIndex: 1 }, chartData)).toBeNull();
  });

  it('useAssetChartState는 모드·필터 변경 시 호버 포인트를 초기화하고 파생 데이터를 갱신해야 한다', () => {
    const { result } = renderHook(() =>
      useAssetChartState({ history: sampleHistory, accounts: sampleAccounts })
    );

    expect(result.current.chartMode).toBe('asset');
    expect(result.current.filter).toBe('total');
    expect(result.current.summary.latestValue).toBe(108000000);

    act(() => {
      result.current.handleChartMouseMove({ isTooltipActive: true, activeTooltipIndex: 1 });
    });
    expect(result.current.hoveredPoint?.date).toBe('2026-08-02');

    act(() => {
      result.current.handleFilterChange('acc_1');
    });
    expect(result.current.hoveredPoint).toBeNull();
    expect(result.current.currentFilterName).toBe('KB증권');
    expect(result.current.summary.latestValue).toBe(64800000);

    act(() => {
      result.current.handleModeChange('index');
    });
    expect(result.current.chartMode).toBe('index');
    expect(result.current.summary.latestIndex).toBe(1080);
  });
});
