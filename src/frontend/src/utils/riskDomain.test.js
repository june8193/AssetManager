import { describe, it, expect, vi, beforeEach } from 'vitest';
import {
  RISK_PERIODS,
  RISK_SORT_OPTIONS,
  getVolatilityStatusBadge,
  computeGaugeMax,
  toGaugePercent,
  getAccelTop3,
  getBufferAssets,
  sortRiskAssets,
  buildVolatilityBarData,
  buildDrawdownChartData,
  computeSimulatedRisk,
  fetchRiskVolatility,
  RISK_METRIC_DESCRIPTIONS,
  formatRiskDescriptionForCopy,
  classifyAccelAssets,
  classifyBufferAssets,
  RISK_BENCHMARKS,
  computeSp500Ratio,
  buildBenchmarkSpectrumItems,
} from './riskDomain';

describe('riskDomain', () => {
  describe('상수 레지스트리', () => {
    it('기간 및 정렬 옵션 상수를 제공한다', () => {
      expect(RISK_PERIODS.map((p) => p.value)).toEqual(['1M', '3M', '1Y']);
      expect(RISK_SORT_OPTIONS.map((o) => o.key)).toEqual([
        'volatility_share',
        'annualized_volatility',
        'valuation_krw',
      ]);
    });
  });

  describe('getVolatilityStatusBadge', () => {
    it('S&P 500 대비 변동성 배수 임계값(0.85, 1.15)에 따라 동일한 상태 라벨을 반환한다', () => {
      expect(getVolatilityStatusBadge(0.7).label).toBe('안정적 (시장 하회)');
      expect(getVolatilityStatusBadge(0.85).label).toBe('시장 유사');
      expect(getVolatilityStatusBadge(1.15).label).toBe('시장 유사');
      expect(getVolatilityStatusBadge(1.16).label).toBe('공격적 (시장 상회)');
    });

    it('데스크톱과 모바일 테마에 맞는 배지 클래스를 반환한다', () => {
      expect(getVolatilityStatusBadge(0.5, 'desktop').badgeClass).toContain('emerald');
      expect(getVolatilityStatusBadge(0.5, 'mobile').badgeClass).toContain('#00A870');
      expect(getVolatilityStatusBadge(1.0, 'mobile').badgeClass).toContain('#3182F6');
      expect(getVolatilityStatusBadge(1.3, 'mobile').badgeClass).toContain('#D97706');
    });
  });

  describe('computeGaugeMax & toGaugePercent', () => {
    it('데이터가 없으면 기본 최대 스케일 30을 반환한다', () => {
      expect(computeGaugeMax(null)).toBe(30);
    });

    it('포트폴리오·벤치마크·추가 변동성 후보 중 최댓값의 1.15배를 올림하여 반환한다', () => {
      const data = {
        portfolio: { annualized_volatility: 14.82 },
        benchmarks: {
          sp500: { annualized_volatility: 13.61 },
          nasdaq: { annualized_volatility: 19.31 },
          kospi: { annualized_volatility: 26.4 },
        },
      };
      // 26.4 * 1.15 = 30.36 -> ceil = 31
      expect(computeGaugeMax(data)).toBe(31);
      // 시뮬레이션 변동성이 35일 때: 35 * 1.15 = 40.25 -> ceil = 41
      expect(computeGaugeMax(data, [35])).toBe(41);
    });

    it('게이지 퍼센트를 지정 범위 내로 클램핑한다', () => {
      expect(toGaugePercent(15, 0)).toBe(0);
      expect(toGaugePercent(15, 30)).toBe(50);
      expect(toGaugePercent(40, 30)).toBe(100);
      expect(toGaugePercent(1, 100, 6, 94)).toBe(6);
      expect(toGaugePercent(99, 100, 6, 94)).toBe(94);
    });
  });

  describe('getAccelTop3 & getBufferAssets & sortRiskAssets', () => {
    const sampleAssets = [
      {
        ticker: 'CASH',
        is_cash: true,
        valuation_krw: 20000000,
        sim_valuation_krw: 25000000,
        weight: 20,
        sim_weight: 25,
        annualized_volatility: 0,
        volatility_share: 0,
        sim_volatility_share: 0,
      },
      {
        ticker: 'NVDA',
        is_cash: false,
        valuation_krw: 30000000,
        sim_valuation_krw: 10000000,
        weight: 30,
        sim_weight: 10,
        annualized_volatility: 42.5,
        volatility_share: 59.5,
        sim_volatility_share: 22.0,
      },
      {
        ticker: '005930',
        is_cash: false,
        valuation_krw: 25000000,
        sim_valuation_krw: 40000000,
        weight: 25,
        sim_weight: 40,
        annualized_volatility: 24.1,
        volatility_share: 25.0,
        sim_volatility_share: 58.0,
      },
      {
        ticker: 'TLT',
        is_cash: false,
        valuation_krw: 15000000,
        sim_valuation_krw: 15000000,
        weight: 15,
        sim_weight: 15,
        annualized_volatility: 12.0,
        volatility_share: 10.5,
        sim_volatility_share: 14.0,
      },
      {
        ticker: 'SGOV',
        is_cash: false,
        valuation_krw: 10000000,
        sim_valuation_krw: 10000000,
        weight: 10,
        sim_weight: 10,
        annualized_volatility: 1.2,
        volatility_share: 5.0,
        sim_volatility_share: 6.0,
      },
    ];

    it('액셀 Top 3는 현금을 제외하고 변동성 기여도 상위 3개만 반환한다(시뮬레이션 모드 포함)', () => {
      expect(getAccelTop3(sampleAssets).map((a) => a.ticker)).toEqual(['NVDA', '005930', 'TLT']);
      expect(getAccelTop3(sampleAssets, { useSimulated: true }).map((a) => a.ticker)).toEqual([
        '005930',
        'NVDA',
        'TLT',
      ]);
    });

    it('완충 자산은 현금 및 S&P 500 변동성보다 낮은 보유(비중>0) 자산만 반환한다', () => {
      expect(getBufferAssets(sampleAssets, 13.61).map((a) => a.ticker)).toEqual([
        'CASH',
        'TLT',
        'SGOV',
      ]);
      const zeroWeightAsset = [
        ...sampleAssets,
        { ticker: 'BND', is_cash: false, weight: 0, sim_weight: 0, annualized_volatility: 5.0 },
      ];
      expect(
        getBufferAssets(zeroWeightAsset, 13.61, { useSimulated: true }).map((a) => a.ticker)
      ).toEqual(['CASH', 'TLT', 'SGOV']);
    });

    it('현금 행은 항상 최상단에 고정하고 비현금 종목만 정렬 기준·방향으로 정렬한다', () => {
      const descVol = sortRiskAssets(sampleAssets, 'annualized_volatility', 'desc');
      expect(descVol.map((a) => a.ticker)).toEqual(['CASH', 'NVDA', '005930', 'TLT', 'SGOV']);

      const ascVol = sortRiskAssets(sampleAssets, 'annualized_volatility', 'asc');
      expect(ascVol.map((a) => a.ticker)).toEqual(['CASH', 'SGOV', 'TLT', '005930', 'NVDA']);

      const simAmtDesc = sortRiskAssets(sampleAssets, 'valuation_krw', 'desc', {
        useSimulated: true,
      });
      expect(simAmtDesc.map((a) => a.ticker)).toEqual(['CASH', '005930', 'TLT', 'NVDA', 'SGOV']);
    });
  });

  describe('buildVolatilityBarData & buildDrawdownChartData', () => {
    it('비현금 보유/편입 종목만 필터링하고 이름 길이 제한 및 반올림·정렬 옵션을 적용한다', () => {
      const assets = [
        { ticker: 'CASH', name: '현금', is_cash: true, weight: 20, annualized_volatility: 0, volatility_share: 0 },
        { ticker: 'A', name: '아주긴종목이름테스트입니다', is_cash: false, weight: 30, annualized_volatility: 12.345, volatility_share: 20.111 },
        { ticker: 'B', name: '짧은종목', is_cash: false, weight: 50, annualized_volatility: 30.555, volatility_share: 79.889 },
        { ticker: 'C', name: '미편입', is_cash: false, weight: 0, is_added: false, annualized_volatility: 10, volatility_share: 0 },
        { ticker: 'D', name: '신규편입', is_cash: false, weight: 0, is_added: true, annualized_volatility: 25, volatility_share: 0 },
      ];

      const desktopBars = buildVolatilityBarData(assets, { maxNameLength: 10, sortByShareDesc: false });
      expect(desktopBars.map((b) => b.ticker)).toEqual(['A', 'B', 'D']);
      expect(desktopBars[0].name).toBe('아주긴종목이름테스트…');
      expect(desktopBars[0].annualized_volatility).toBe(12.35);

      const mobileBars = buildVolatilityBarData(assets, { maxNameLength: 9, sortByShareDesc: true });
      expect(mobileBars.map((b) => b.ticker)).toEqual(['B', 'A', 'D']);
      expect(mobileBars[1].name).toBe('아주긴종목이름테스…');
    });

    it('낙폭 시계열을 변환하고 시뮬레이션 수정 시 simulated 시리즈를 포함한다', () => {
      const drawdown = {
        dates: ['2026-11-20', '2026-11-21'],
        benchmarks: { sp500: [0, -0.5], nasdaq: [0, -0.8], kospi: [0, -1.1] },
        portfolio_current: [0, -0.6],
      };

      const baseSeries = buildDrawdownChartData(drawdown);
      expect(baseSeries).toEqual([
        { date: '2026-11-20', sp500: 0, nasdaq: 0, kospi: 0, current: 0 },
        { date: '2026-11-21', sp500: -0.5, nasdaq: -0.8, kospi: -1.1, current: -0.6 },
      ]);

      const simSeries = buildDrawdownChartData(drawdown, {
        isModified: true,
        simDrawdownSeries: [0, -0.3],
      });
      expect(simSeries[1].simulated).toBe(-0.3);
    });
  });

  describe('computeSimulatedRisk', () => {
    it('매매 시뮬레이션 시 현금 자동 정산 및 포트폴리오 변동성을 재계산한다', () => {
      const data = {
        portfolio: {
          annualized_volatility: 14.82,
          daily_volatility_pct: 0.93,
          daily_volatility_krw: 930000,
          sp500_ratio: 1.09,
          nasdaq_ratio: 0.77,
          kospi_ratio: 0.56,
        },
        benchmarks: {
          sp500: { annualized_volatility: 13.61 },
          nasdaq: { annualized_volatility: 19.31 },
          kospi: { annualized_volatility: 26.4 },
        },
        assets: [
          { ticker: 'CASH', is_cash: true, valuation_krw: 20000000, weight: 20, annualized_volatility: 0, component_volatility: 0, volatility_share: 0 },
          { ticker: 'NVDA', is_cash: false, valuation_krw: 80000000, weight: 80, annualized_volatility: 40, component_volatility: 14.82, volatility_share: 100 },
        ],
        covariance_matrix: [
          [0, 0],
          [0, 1600],
        ],
        drawdown_comparison: {
          dates: ['2026-11-20', '2026-11-21'],
          asset_daily_returns: { NVDA: [0, -0.02] },
        },
      };

      const res = computeSimulatedRisk({
        data,
        simValuations: { NVDA: 40000000 },
        extraCashKrw: 0,
      });

      expect(res.isModified).toBe(true);
      expect(res.simCash).toBe(60000000);
      expect(res.annualizedVolatility).toBeCloseTo(16, 1);
      expect(res.simDrawdownSeries).toEqual([0, -0.8]);
    });
  });

  describe('fetchRiskVolatility', () => {
    beforeEach(() => {
      vi.restoreAllMocks();
    });

    it('period와 extraTickers를 쿼리로 전달해 리스크 API를 조회한다', async () => {
      const mockResp = { period: '3M', portfolio: { annualized_volatility: 12.3 } };
      const fetchMock = vi.fn().mockResolvedValue({
        ok: true,
        json: () => Promise.resolve(mockResp),
      });
      global.fetch = fetchMock;

      const result = await fetchRiskVolatility({ period: '3M', extraTickers: ['AAPL', 'MSFT'] });
      expect(result).toEqual(mockResp);
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining('/api/v1/risk/volatility?period=3M&extra_tickers=AAPL%2CMSFT'),
        expect.any(Object)
      );
    });
  });

  describe('RISK_METRIC_DESCRIPTIONS & formatRiskDescriptionForCopy', () => {
    const EXPECTED_KEYS = [
      'portfolio_vol',
      'daily_vol',
      'market_ratio',
      'index_vol',
      'asset_vol',
      'vol_share',
      'mdd_defense',
      'accel_buffer',
    ];

    it('8개 리스크 지표의 title, concept, formula 메타데이터를 정의한다', () => {
      expect(Object.keys(RISK_METRIC_DESCRIPTIONS)).toEqual(EXPECTED_KEYS);
      EXPECTED_KEYS.forEach((key) => {
        const entry = RISK_METRIC_DESCRIPTIONS[key];
        expect(typeof entry.title).toBe('string');
        expect(entry.title.trim().length).toBeGreaterThan(0);
        expect(typeof entry.concept).toBe('string');
        expect(entry.concept.trim().length).toBeGreaterThan(0);
        expect(typeof entry.formula).toBe('string');
        expect(entry.formula.trim().length).toBeGreaterThan(0);
      });
    });

    it('개인 수치 없이 [항목명]/개념/계산 방법 형식의 복사 텍스트를 생성한다', () => {
      const text = formatRiskDescriptionForCopy('portfolio_vol');
      const entry = RISK_METRIC_DESCRIPTIONS.portfolio_vol;
      expect(text).toBe(`[${entry.title}]\n개념: ${entry.concept}\n계산 방법: ${entry.formula}`);
    });

    it('미정의 키나 유효하지 않은 입력에 대해 빈 문자열을 반환한다', () => {
      expect(formatRiskDescriptionForCopy('unknown_key')).toBe('');
      expect(formatRiskDescriptionForCopy('')).toBe('');
      expect(formatRiskDescriptionForCopy(null)).toBe('');
      expect(formatRiskDescriptionForCopy(undefined)).toBe('');
    });

    it('accel_buffer 설명은 공통 정렬 토글(기여도순·비중순) 기준을 안내하고 현금 최상단 고정을 명시하지 않는다', () => {
      const { formula } = RISK_METRIC_DESCRIPTIONS.accel_buffer;
      expect(formula).toContain('기여도순');
      expect(formula).toContain('비중순');
      expect(formula).not.toContain('현금 최상단');
    });
  });

  describe('classifyAccelAssets', () => {
    const accelSampleAssets = [
      {
        ticker: 'CASH',
        is_cash: true,
        weight: 10,
        sim_weight: 15,
        annualized_volatility: 0,
        volatility_share: 0,
        sim_volatility_share: 0,
      },
      {
        ticker: 'NVDA',
        is_cash: false,
        weight: 20,
        sim_weight: 10,
        annualized_volatility: 42.5,
        volatility_share: 45.0,
        sim_volatility_share: 20.0,
      },
      {
        ticker: 'TSLA',
        is_cash: false,
        weight: 15,
        sim_weight: 25,
        annualized_volatility: 38.0,
        volatility_share: 30.0,
        sim_volatility_share: 52.0,
      },
      {
        ticker: 'AAPL',
        is_cash: false,
        weight: 15,
        sim_weight: 15,
        annualized_volatility: 20.0,
        volatility_share: 12.0,
        sim_volatility_share: 15.0,
      },
      {
        ticker: 'SPY_EQ',
        is_cash: false,
        weight: 10,
        sim_weight: 10,
        annualized_volatility: 15.0, // S&P 500 변동성 == 15.0 경계값
        volatility_share: 8.0,
        sim_volatility_share: 9.0,
      },
      {
        ticker: 'ZERO_W',
        is_cash: false,
        weight: 0,
        sim_weight: 5,
        annualized_volatility: 30.0,
        volatility_share: 0,
        sim_volatility_share: 4.0,
      },
      {
        ticker: 'TLT',
        is_cash: false,
        weight: 30,
        sim_weight: 20,
        annualized_volatility: 14.99, // S&P 500 미만
        volatility_share: 5.0,
        sim_volatility_share: 0,
      },
    ];

    it('비현금·비중 양수·변동성 >= S&P 500 조건의 전체 종목을 Top 3 제한 없이 기여도 내림차순으로 반환한다', () => {
      const result = classifyAccelAssets(accelSampleAssets, 15.0);
      expect(result.assets.map((a) => a.ticker)).toEqual(['NVDA', 'TSLA', 'AAPL', 'SPY_EQ']);
      expect(result.totalWeight).toBeCloseTo(60, 5);
      expect(result.totalShare).toBeCloseTo(95, 5);
    });

    it('useSimulated 옵션 활성화 시 sim_weight와 sim_volatility_share 기준으로 분류·정렬·합산한다', () => {
      const result = classifyAccelAssets(accelSampleAssets, 15.0, { useSimulated: true });
      expect(result.assets.map((a) => a.ticker)).toEqual(['TSLA', 'NVDA', 'AAPL', 'SPY_EQ', 'ZERO_W']);
      expect(result.totalWeight).toBeCloseTo(65, 5);
      expect(result.totalShare).toBeCloseTo(100, 5);
    });

    it('빈 배열이나 null 입력 시 빈 목록과 0 합계를 반환한다', () => {
      expect(classifyAccelAssets([])).toEqual({ assets: [], totalWeight: 0, totalShare: 0 });
      expect(classifyAccelAssets(null)).toEqual({ assets: [], totalWeight: 0, totalShare: 0 });
    });

    it('sortBy="weight" 지정 시 비중 내림차순으로 정렬하고 useSimulated 시 sim_weight를 사용한다', () => {
      const weightTestAssets = [
        { ticker: 'A', is_cash: false, weight: 10, sim_weight: 40, annualized_volatility: 30, volatility_share: 50, sim_volatility_share: 20 },
        { ticker: 'B', is_cash: false, weight: 35, sim_weight: 15, annualized_volatility: 20, volatility_share: 15, sim_volatility_share: 55 },
        { ticker: 'C', is_cash: false, weight: 20, sim_weight: 25, annualized_volatility: 25, volatility_share: 35, sim_volatility_share: 25 },
      ];
      expect(
        classifyAccelAssets(weightTestAssets, 15.0, { sortBy: 'weight' }).assets.map((a) => a.ticker)
      ).toEqual(['B', 'C', 'A']);
      expect(
        classifyAccelAssets(weightTestAssets, 15.0, { useSimulated: true, sortBy: 'weight' }).assets.map(
          (a) => a.ticker
        )
      ).toEqual(['A', 'C', 'B']);
    });
  });

  describe('classifyBufferAssets & 액셀·완충 상호 배타성', () => {
    const bufferSampleAssets = [
      {
        ticker: 'SGOV',
        is_cash: false,
        weight: 10,
        sim_weight: 25,
        annualized_volatility: 1.2,
        volatility_share: 1.0,
        sim_volatility_share: 2.5,
      },
      {
        ticker: 'CASH',
        is_cash: true,
        weight: 5, // 비중이 다른 완충 자산보다 낮더라도 최상단 고정
        sim_weight: 3,
        annualized_volatility: 0,
        volatility_share: 0,
        sim_volatility_share: 0,
      },
      {
        ticker: 'TLT',
        is_cash: false,
        weight: 20,
        sim_weight: 15,
        annualized_volatility: 12.0,
        volatility_share: 9.0,
        sim_volatility_share: 7.0,
      },
      {
        ticker: 'SPY_EQ',
        is_cash: false,
        weight: 15,
        sim_weight: 15,
        annualized_volatility: 15.0, // S&P 500 == 15.0 경계값 -> 액셀에 속하며 완충 제외
        volatility_share: 12.0,
        sim_volatility_share: 12.0,
      },
      {
        ticker: 'ZERO_LOW',
        is_cash: false,
        weight: 0,
        sim_weight: 12,
        annualized_volatility: 8.0,
        volatility_share: 0,
        sim_volatility_share: 3.5,
      },
      {
        ticker: 'NVDA',
        is_cash: false,
        weight: 50,
        sim_weight: 30,
        annualized_volatility: 42.5,
        volatility_share: 78.0,
        sim_volatility_share: 75.0,
      },
    ];

    it('기본(sortBy="share") 정렬 시 현금 최상단 고정 없이 기여도 내림차순으로 정렬하며 합계를 반환한다', () => {
      const result = classifyBufferAssets(bufferSampleAssets, 15.0);
      expect(result.assets.map((a) => a.ticker)).toEqual(['TLT', 'SGOV', 'CASH']);
      expect(result.totalWeight).toBeCloseTo(35, 5);
      expect(result.totalShare).toBeCloseTo(10, 5);
    });

    it('sortBy="weight" 지정 시 현금도 비중 순서에 따라 내림차순 정렬된다', () => {
      const mixedCashAssets = [
        { ticker: 'SGOV', is_cash: false, weight: 10, sim_weight: 25, annualized_volatility: 1.2, volatility_share: 1.0, sim_volatility_share: 2.5 },
        { ticker: 'CASH', is_cash: true, weight: 15, sim_weight: 3, annualized_volatility: 0, volatility_share: 0, sim_volatility_share: 0 },
        { ticker: 'TLT', is_cash: false, weight: 20, sim_weight: 15, annualized_volatility: 12.0, volatility_share: 9.0, sim_volatility_share: 7.0 },
      ];
      expect(
        classifyBufferAssets(mixedCashAssets, 15.0, { sortBy: 'weight' }).assets.map((a) => a.ticker)
      ).toEqual(['TLT', 'CASH', 'SGOV']);
      expect(
        classifyBufferAssets(mixedCashAssets, 15.0, { sortBy: 'share' }).assets.map((a) => a.ticker)
      ).toEqual(['TLT', 'SGOV', 'CASH']);
    });

    it('useSimulated 옵션 활성화 시 sim_weight와 sim_volatility_share 기준으로 정렬·합산한다', () => {
      const shareResult = classifyBufferAssets(bufferSampleAssets, 15.0, { useSimulated: true });
      expect(shareResult.assets.map((a) => a.ticker)).toEqual(['TLT', 'ZERO_LOW', 'SGOV', 'CASH']);
      expect(shareResult.totalWeight).toBeCloseTo(55, 5);
      expect(shareResult.totalShare).toBeCloseTo(13, 5);

      const weightResult = classifyBufferAssets(bufferSampleAssets, 15.0, {
        useSimulated: true,
        sortBy: 'weight',
      });
      expect(weightResult.assets.map((a) => a.ticker)).toEqual(['SGOV', 'TLT', 'ZERO_LOW', 'CASH']);
    });

    it('액셀과 완충 분류는 보유 자산(비중>0 또는 현금)에 대해 상호 배타적이며 전체를 빠짐없이 분할한다', () => {
      const accel = classifyAccelAssets(bufferSampleAssets, 15.0);
      const buffer = classifyBufferAssets(bufferSampleAssets, 15.0);
      const accelTickers = accel.assets.map((a) => a.ticker);
      const bufferTickers = buffer.assets.map((a) => a.ticker);

      // 교집합 없음
      const overlap = accelTickers.filter((t) => bufferTickers.includes(t));
      expect(overlap).toEqual([]);
      // 비중 합계 100% (ZERO_LOW 제외)
      expect(accel.totalWeight + buffer.totalWeight).toBeCloseTo(100, 5);
      expect(accel.totalShare + buffer.totalShare).toBeCloseTo(100, 5);
    });

    it('빈 배열이나 null 입력 시 빈 목록과 0 합계를 반환한다', () => {
      expect(classifyBufferAssets([])).toEqual({ assets: [], totalWeight: 0, totalShare: 0 });
      expect(classifyBufferAssets(null)).toEqual({ assets: [], totalWeight: 0, totalShare: 0 });
    });
  });

  describe('RISK_BENCHMARKS & computeSp500Ratio & buildBenchmarkSpectrumItems', () => {
    it('3대 지수(S&P 500, NASDAQ, KOSPI)의 단일 색상 팔레트와 스타일 메타를 제공한다', () => {
      expect(RISK_BENCHMARKS.map((b) => ({ key: b.key, label: b.label, color: b.color }))).toEqual([
        { key: 'sp500', label: 'S&P 500', color: '#00A870' },
        { key: 'nasdaq', label: 'NASDAQ', color: '#D97706' },
        { key: 'kospi', label: 'KOSPI', color: '#EC4899' },
      ]);
      RISK_BENCHMARKS.forEach((b) => {
        expect(b.dotClass).toContain(b.color);
        expect(b.cardClass).toContain(b.color);
      });
    });

    it('S&P 500 대비 변동성 배수를 계산하고 S&P 500 변동성이 0이거나 누락된 경우 안전하게 0을 반환한다', () => {
      expect(computeSp500Ratio(13.61, 13.61)).toBeCloseTo(1.0, 5);
      expect(computeSp500Ratio(19.31, 13.61)).toBeCloseTo(19.31 / 13.61, 5);
      expect(computeSp500Ratio(15, 0)).toBe(0);
      expect(computeSp500Ratio(15, null)).toBe(0);
      expect(computeSp500Ratio(15, undefined)).toBe(0);
      expect(computeSp500Ratio(undefined, 13.61)).toBe(0);
    });

    it('벤치마크 응답 객체로부터 색상·변동성·S&P 500 배수가 포함된 3대 지수 스펙트럼 항목을 생성한다', () => {
      const items = buildBenchmarkSpectrumItems({
        sp500: { annualized_volatility: 13.61 },
        nasdaq: { annualized_volatility: 19.31 },
        kospi: { annualized_volatility: 26.4 },
      });

      expect(items).toHaveLength(3);
      expect(items[0]).toMatchObject({
        key: 'sp500',
        label: 'S&P 500',
        color: '#00A870',
        volatility: 13.61,
      });
      expect(items[0].sp500Ratio).toBeCloseTo(1.0, 5);
      expect(items[1]).toMatchObject({
        key: 'nasdaq',
        label: 'NASDAQ',
        color: '#D97706',
        volatility: 19.31,
      });
      expect(items[1].sp500Ratio).toBeCloseTo(19.31 / 13.61, 5);
      expect(items[2]).toMatchObject({
        key: 'kospi',
        label: 'KOSPI',
        color: '#EC4899',
        volatility: 26.4,
      });
      expect(items[2].sp500Ratio).toBeCloseTo(26.4 / 13.61, 5);
    });
  });
});
