import { describe, it, expect } from 'vitest';
import {
  MAJOR_INDICES,
  VIX_REFERENCE_LINES,
  BENCHMARK_PERIODS,
  BENCHMARK_SERIES_META,
  findMajorIndex,
  resolveIndexValueByAliases,
  getVixStatus,
  calculateMarketDateRange,
  buildMarketChartData,
  extractLatestVix,
  extractLatestDrawdown,
  resolveIndexPriceInfo,
  calculateExtremeStats,
  calculateMddFromReturns,
  buildBenchmarkChartData,
  extractBenchmarkSummary,
} from './marketDomain';

describe('marketDomain — 시장 지수·VIX·기간·극단값 도메인 모듈', () => {
  describe('4대 지수 메타 및 별칭 레지스트리', () => {
    it('S&P 500, NASDAQ, KOSPI, KOSDAQ 4대 지수 메타데이터를 순서대로 정의한다', () => {
      expect(MAJOR_INDICES.map((idx) => idx.ticker)).toEqual([
        '^GSPC',
        '^IXIC',
        '^KS11',
        '^KQ11',
      ]);
      expect(MAJOR_INDICES.map((idx) => idx.name)).toEqual([
        'S&P 500',
        'NASDAQ',
        'KOSPI',
        'KOSDAQ',
      ]);
    });

    it('티커, 이름, 별칭(대소문자 무관)으로 지수 메타를 조회할 수 있다', () => {
      expect(findMajorIndex('^GSPC')?.key).toBe('sp500');
      expect(findMajorIndex('sp_500')?.ticker).toBe('^GSPC');
      expect(findMajorIndex('nasdaq_100')?.name).toBe('NASDAQ');
      expect(findMajorIndex('kospi')?.ticker).toBe('^KS11');
      expect(findMajorIndex('^KQ11')?.name).toBe('KOSDAQ');
      expect(findMajorIndex('UNKNOWN')).toBeNull();
    });

    it('별칭 목록을 순회하여 맵에서 지수 값을 추출한다', () => {
      const mddMap = { sp500: -5.4, '^IXIC': -8.2 };
      expect(resolveIndexValueByAliases(mddMap, MAJOR_INDICES[0].aliases)).toBe(-5.4);
      expect(resolveIndexValueByAliases(mddMap, MAJOR_INDICES[1].aliases)).toBe(-8.2);
      expect(resolveIndexValueByAliases(mddMap, MAJOR_INDICES[2].aliases)).toBeNull();
    });
  });

  describe('getVixStatus 및 VIX 기준선 (20 / 30 / 40)', () => {
    it('null, undefined, NaN 입력 시 null을 반환한다', () => {
      expect(getVixStatus(null)).toBeNull();
      expect(getVixStatus(undefined)).toBeNull();
      expect(getVixStatus(NaN)).toBeNull();
    });

    it('20/30/40 단일 임계값으로 4단계(안정/주의/경고/위기)를 판정한다', () => {
      expect(getVixStatus(19.99)).toMatchObject({ level: 'stable', label: '안정' });
      expect(getVixStatus(20)).toMatchObject({ level: 'caution', label: '주의' });
      expect(getVixStatus(25)).toMatchObject({ level: 'caution', label: '주의' });
      expect(getVixStatus(29.99)).toMatchObject({ level: 'caution', label: '주의' });
      expect(getVixStatus(30)).toMatchObject({ level: 'warning', label: '경고' });
      expect(getVixStatus(39.99)).toMatchObject({ level: 'warning', label: '경고' });
      expect(getVixStatus(40)).toMatchObject({ level: 'crisis', label: '위기' });
      expect(getVixStatus(65)).toMatchObject({ level: 'crisis', label: '위기' });
    });

    it('VIX 차트 기준선은 20(주의), 30(경고), 40(위기) 3단계를 제공한다', () => {
      expect(VIX_REFERENCE_LINES.map((line) => line.y)).toEqual([20, 30, 40]);
      expect(VIX_REFERENCE_LINES.map((line) => line.label)).toEqual([
        '주의 20',
        '경고 30',
        '위기 40',
      ]);
    });
  });

  describe('calculateMarketDateRange', () => {
    it('기간 코드에 따라 기준일로부터 정확한 시작일과 종료일을 계산한다', () => {
      const baseDate = new Date('2026-06-15T00:00:00Z');
      expect(calculateMarketDateRange('1Y', baseDate)).toEqual({
        start_date: '2025-06-15',
        end_date: '2026-06-15',
      });
      expect(calculateMarketDateRange('3Y', baseDate)).toEqual({
        start_date: '2023-06-15',
        end_date: '2026-06-15',
      });
      expect(calculateMarketDateRange('5Y', baseDate)).toEqual({
        start_date: '2021-06-15',
        end_date: '2026-06-15',
      });
      expect(calculateMarketDateRange('10Y', baseDate)).toEqual({
        start_date: '2016-06-15',
        end_date: '2026-06-15',
      });
      expect(calculateMarketDateRange('20Y', baseDate)).toEqual({
        start_date: '2006-06-15',
        end_date: '2026-06-15',
      });
      expect(calculateMarketDateRange('30Y', baseDate)).toEqual({
        start_date: '1996-06-15',
        end_date: '2026-06-15',
      });
      expect(calculateMarketDateRange('ALL', baseDate)).toEqual({
        start_date: '1989-01-01',
        end_date: '2026-06-15',
      });
    });
  });

  describe('buildMarketChartData / extractLatestVix / calculateExtremeStats', () => {
    it('시계열 응답을 차트 포인트 배열로 변환하고 최신 유효 VIX 및 극단값을 추출한다', () => {
      const historicalData = {
        labels: ['2026-06-01', '2026-06-02', '2026-06-03', '2026-06-04'],
        prices: [5100, 5000, 4900, 5200],
        mdd: [-1.0, -3.5, -5.8, 0.0],
        vix: [18.5, 32.4, 24.1, null],
      };

      const chartData = buildMarketChartData(historicalData);
      expect(chartData).toHaveLength(4);
      expect(chartData[1]).toEqual({
        date: '2026-06-02',
        value: 5000,
        mdd: -3.5,
        vix: 32.4,
      });

      expect(extractLatestVix(historicalData)).toBe(24.1);
      expect(extractLatestDrawdown(historicalData)).toBe(0.0);

      const extremes = calculateExtremeStats(chartData);
      expect(extremes?.maxVix).toEqual(chartData[1]);
      expect(extremes?.worstMdd).toEqual(chartData[2]);
    });

    it('extractLatestDrawdown은 mdd 시계열 끝부분의 null/undefined/NaN을 건너뛰고 최신 유효 낙폭을 반환한다', () => {
      expect(extractLatestDrawdown(null)).toBeNull();
      expect(extractLatestDrawdown({})).toBeNull();
      expect(extractLatestDrawdown({ mdd: [] })).toBeNull();
      expect(extractLatestDrawdown({ mdd: [null, undefined, NaN] })).toBeNull();
      expect(extractLatestDrawdown({ mdd: [-4.2, -1.5, null, undefined] })).toBe(-1.5);
      expect(extractLatestDrawdown({ mdd: [-3.0, 0] })).toBe(0);
    });

    it('resolveIndexPriceInfo는 시세 맵 우선 조회 후 선택된 지수에 한해 차트 시계열 폴백을 계산한다', () => {
      const pricesMap = { 'S&P 500': { current_price: 5200, change_rate: 1.25 } };
      const series = [{ value: 100 }, { value: 105 }];

      expect(resolveIndexPriceInfo(pricesMap, 'S&P 500', series, true)).toEqual({
        current_price: 5200,
        change_rate: 1.25,
      });
      expect(resolveIndexPriceInfo({}, 'NASDAQ', series, false)).toBeNull();
      expect(resolveIndexPriceInfo({}, 'NASDAQ', series, true)).toEqual({
        current_price: 105,
        change_rate: 5,
      });
      expect(resolveIndexPriceInfo({}, 'NASDAQ', [], true)).toBeNull();
    });

    it('유효한 극단값이 없으면 null을 반환한다', () => {
      expect(calculateExtremeStats(null)).toBeNull();
      expect(calculateExtremeStats([])).toBeNull();
      expect(calculateExtremeStats([{ date: '2026-06-01', value: 100, mdd: null, vix: NaN }])).toBeNull();
    });
  });

  describe('벤치마크 비교 및 MDD 도메인 연산', () => {
    it('벤치마크 기간 및 시리즈 메타데이터를 일관되게 제공한다', () => {
      expect(BENCHMARK_PERIODS.map((p) => p.value)).toEqual(['YTD', '1M', '3M', '1Y']);
      expect(BENCHMARK_SERIES_META.map((s) => s.key)).toEqual([
        '내 포트폴리오',
        'S&P 500',
        'NASDAQ',
        'KOSPI',
        'KOSDAQ',
      ]);
    });

    it('정규화 누적 수익률 시계열(0% 기준)로부터 최대 낙폭(MDD)을 정확히 계산한다', () => {
      expect(calculateMddFromReturns([])).toBe(0.0);
      expect(calculateMddFromReturns(null)).toBe(0.0);
      // 0% -> +5% (105) -> -0.25% (99.75) => (99.75 - 105) / 105 = -5.00%
      expect(calculateMddFromReturns([0.0, 5.0, -0.25])).toBe(-5.0);
      // 상승만 있는 경우 MDD 0%
      expect(calculateMddFromReturns([0.0, 2.0, 5.0])).toBe(0.0);
    });

    it('벤치마크 차트 데이터 변환 및 요약 지표(수익률, 포트폴리오 MDD, 4대 지수 MDD)를 추출한다', () => {
      const benchmarkData = {
        portfolio: { ytd_return: 12.45 },
        indices: {
          '^GSPC': { name: 'S&P 500', mdd: -5.4 },
          '^IXIC': { name: 'NASDAQ', mdd: -8.2 },
        },
        chart: {
          labels: ['2026-06-01', '2026-06-02', '2026-06-03'],
          datasets: [
            { label: '내 포트폴리오', data: [0.0, 5.0, -0.25] },
            { label: 'S&P 500', data: [0.0, 1.0, 2.0] },
            { label: 'KOSPI', data: [0.0, 10.0, 4.5] }, // indices에 mdd가 없으므로 시계열에서 계산: (104.5-110)/110 = -5.0%
          ],
        },
      };

      const rows = buildBenchmarkChartData(benchmarkData);
      expect(rows).toHaveLength(3);
      expect(rows[2]).toEqual({
        date: '2026-06-03',
        '내 포트폴리오': -0.25,
        'S&P 500': 2.0,
        KOSPI: 4.5,
      });

      const summary = extractBenchmarkSummary(benchmarkData);
      expect(summary.portfolioReturn).toBe(12.45);
      expect(summary.portfolioMdd).toBe(-5.0);
      expect(summary.indicesMdd).toEqual({
        'S&P 500': -5.4,
        NASDAQ: -8.2,
        KOSPI: -5.0,
        KOSDAQ: null,
      });
    });
  });
});
