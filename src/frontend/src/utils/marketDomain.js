/**
 * 시장 지수·VIX·벤치마크 공유 도메인 모듈
 *
 * 데스크톱과 모바일 뷰포트에서 공통으로 사용하는 4대 지수 메타/별칭 레지스트리,
 * VIX 4단계 리스크 판정 및 차트 기준선, 기간 날짜 변환, 극단값 추출,
 * 벤치마크 시계열 변환 및 MDD 계산 로직을 단일 진실 원천으로 캡슐화합니다.
 */

/**
 * 4대 대표 시장 지수 통합 레지스트리
 */
export const MAJOR_INDICES = [
  {
    key: 'sp500',
    ticker: '^GSPC',
    name: 'S&P 500',
    region: 'US',
    color: '#3b82f6',
    mobileColor: '#3182F6',
    benchmarkColor: '#00A870',
    desktopBenchmarkBg: 'bg-[#34d399]',
    desktopBenchmarkStroke: '#34d399',
    bgGradient: 'from-blue-500/10 to-transparent',
    testIdMdd: 'index-mdd-sp500',
    aliases: ['S&P 500', 'sp500', '^GSPC', 'S&P500', 'sp_500'],
  },
  {
    key: 'nasdaq',
    ticker: '^IXIC',
    name: 'NASDAQ',
    region: 'US',
    color: '#8b5cf6',
    mobileColor: '#6366F1',
    benchmarkColor: '#6366F1',
    desktopBenchmarkBg: 'bg-[#a78bfa]',
    desktopBenchmarkStroke: '#a78bfa',
    bgGradient: 'from-purple-500/10 to-transparent',
    testIdMdd: 'index-mdd-nasdaq',
    aliases: ['NASDAQ', 'nasdaq', '^IXIC', '^NDX', 'nasdaq_100'],
  },
  {
    key: 'kospi',
    ticker: '^KS11',
    name: 'KOSPI',
    region: 'KR',
    color: '#10b981',
    mobileColor: '#00A870',
    benchmarkColor: '#F04452',
    desktopBenchmarkBg: 'bg-[#fb7185]',
    desktopBenchmarkStroke: '#fb7185',
    bgGradient: 'from-emerald-500/10 to-transparent',
    testIdMdd: 'index-mdd-kospi',
    aliases: ['KOSPI', 'kospi', '^KS11'],
  },
  {
    key: 'kosdaq',
    ticker: '^KQ11',
    name: 'KOSDAQ',
    region: 'KR',
    color: '#f59e0b',
    mobileColor: '#F59E0B',
    benchmarkColor: '#F59E0B',
    desktopBenchmarkBg: 'bg-[#f472b6]',
    desktopBenchmarkStroke: '#f472b6',
    bgGradient: 'from-amber-500/10 to-transparent',
    testIdMdd: 'index-mdd-kosdaq',
    aliases: ['KOSDAQ', 'kosdaq', '^KQ11'],
  },
];

/**
 * VIX 4단계 리스크 판정 단일 임계값 (20 / 30 / 40)
 */
export const VIX_THRESHOLDS = {
  CAUTION: 20,
  WARNING: 30,
  CRISIS: 40,
};

/**
 * VIX 차트 공통 기준선 정의 (데스크톱/모바일 공유)
 */
export const VIX_REFERENCE_LINES = [
  {
    y: VIX_THRESHOLDS.CAUTION,
    level: 'caution',
    label: '주의 20',
    stroke: '#F59E0B',
    mobileBadgeClass: 'text-[#D97706] bg-[#FFF8E6]',
    testId: 'vix-legend-badge-caution',
  },
  {
    y: VIX_THRESHOLDS.WARNING,
    level: 'warning',
    label: '경고 30',
    stroke: '#EF4444',
    mobileStroke: '#F04452',
    mobileBadgeClass: 'text-[#F04452] bg-[#FFF0F1]',
    testId: 'vix-legend-badge-warning',
  },
  {
    y: VIX_THRESHOLDS.CRISIS,
    level: 'crisis',
    label: '위기 40',
    stroke: '#991B1B',
    mobileBadgeClass: 'text-[#991B1B] bg-red-100',
    testId: 'vix-legend-badge-crisis',
  },
];

const PERIOD_YEAR_OFFSETS = {
  '1Y': 1,
  '3Y': 3,
  '5Y': 5,
  '10Y': 10,
  '20Y': 20,
  '30Y': 30,
};

/**
 * 티커, 이름 또는 별칭으로 4대 지수 메타데이터를 조회합니다.
 *
 * @param {string|null|undefined} query - 지수 티커, 이름 또는 별칭
 * @returns {object|null} 일치하는 지수 메타 객체 또는 null
 */
export function findMajorIndex(query) {
  if (!query || typeof query !== 'string') return null;
  const normalized = query.trim().toLowerCase();
  return (
    MAJOR_INDICES.find(
      (idx) =>
        idx.key === normalized ||
        idx.ticker.toLowerCase() === normalized ||
        idx.name.toLowerCase() === normalized ||
        idx.aliases.some((alias) => alias.toLowerCase() === normalized)
    ) || null
  );
}

/**
 * 지수 별칭 목록을 순회하여 레코드 맵에서 일치하는 첫 번째 유효 값을 추출합니다.
 *
 * @param {Record<string, any>|null|undefined} valueMap - 키-값 맵
 * @param {string[]} aliases - 탐색할 별칭 목록
 * @returns {any} 일치하는 값 또는 null
 */
export function resolveIndexValueByAliases(valueMap, aliases) {
  if (!valueMap || !Array.isArray(aliases)) return null;
  for (const alias of aliases) {
    if (valueMap[alias] !== undefined && valueMap[alias] !== null) {
      return valueMap[alias];
    }
  }
  return null;
}

/**
 * VIX 지수 수치에 따라 단일 4단계 시장 리스크 상태(안정/주의/경고/위기) 정보를 반환합니다.
 * 기준: < 20 안정, 20~30 주의, 30~40 경고, >= 40 위기
 *
 * @param {number|null|undefined} vix - VIX 지수 수치
 * @returns {{
 *   level: string,
 *   label: string,
 *   color: string,
 *   bg: string,
 *   text: string,
 *   border: string,
 *   badgeClass: string,
 *   description: string,
 * } | null} 상태 메타 객체 또는 null
 */
export function getVixStatus(vix) {
  if (vix === null || vix === undefined || isNaN(vix)) return null;
  const numericVix = Number(vix);

  if (numericVix < VIX_THRESHOLDS.CAUTION) {
    return {
      level: 'stable',
      label: '안정',
      color: '#10B981',
      bg: 'bg-emerald-50',
      text: 'text-emerald-700',
      border: 'border-emerald-200',
      badgeClass: 'bg-[#E8F8F2] text-[#00A870]',
      description: '시장 심리 안정 국면',
    };
  }
  if (numericVix < VIX_THRESHOLDS.WARNING) {
    return {
      level: 'caution',
      label: '주의',
      color: '#F59E0B',
      bg: 'bg-amber-50',
      text: 'text-amber-700',
      border: 'border-amber-200',
      badgeClass: 'bg-[#FFF8E6] text-[#D97706]',
      description: '단기 변동성 확대 주의',
    };
  }
  if (numericVix < VIX_THRESHOLDS.CRISIS) {
    return {
      level: 'warning',
      label: '경고',
      color: '#EF4444',
      bg: 'bg-rose-50',
      text: 'text-rose-700',
      border: 'border-rose-200',
      badgeClass: 'bg-[#FFF4ED] text-[#EA580C]',
      description: '시장 불안 및 경고 국면',
    };
  }
  return {
    level: 'crisis',
    label: '위기',
    color: '#991B1B',
    bg: 'bg-red-100',
    text: 'text-[#991B1B]',
    border: 'border-red-300',
    badgeClass: 'bg-[#FFF0F1] text-[#F04452]',
    description: '극단적 공포/위기 국면',
  };
}

/**
 * 선택된 기간 코드('1Y', '3Y', '5Y', '10Y', '20Y', '30Y', 'ALL')를 시작일/종료일 문자열로 변환합니다.
 *
 * @param {string} period - 기간 코드
 * @param {Date} [baseDate=new Date()] - 기준 날짜 (테스트 결정론 보장용)
 * @returns {{ start_date: string, end_date: string }} YYYY-MM-DD 형식 날짜 범위
 */
export function calculateMarketDateRange(period, baseDate = new Date()) {
  const endDate = new Date(baseDate.getTime());
  const endStr = endDate.toISOString().split('T')[0];

  if (period === 'ALL') {
    return { start_date: '1989-01-01', end_date: endStr };
  }

  const yearOffset = PERIOD_YEAR_OFFSETS[period];
  if (yearOffset) {
    const startDate = new Date(baseDate.getTime());
    startDate.setFullYear(startDate.getFullYear() - yearOffset);
    return { start_date: startDate.toISOString().split('T')[0], end_date: endStr };
  }

  return { start_date: '2020-01-01', end_date: endStr };
}

/**
 * 시장 지수 API 응답을 통합 차트 시계열 배열로 변환합니다.
 *
 * @param {{ labels?: string[], prices?: number[], mdd?: number[], vix?: number[] }|null|undefined} historicalData - 시계열 응답
 * @returns {Array<{ date: string, value: number|null, mdd: number|null, vix: number|null }>} 차트 데이터 배열
 */
export function buildMarketChartData(historicalData) {
  if (!historicalData || !Array.isArray(historicalData.labels)) return [];
  return historicalData.labels.map((label, idx) => ({
    date: label,
    value: historicalData.prices ? historicalData.prices[idx] : null,
    mdd: historicalData.mdd ? historicalData.mdd[idx] : null,
    vix: historicalData.vix ? historicalData.vix[idx] : null,
  }));
}

/**
 * 시계열 숫자 배열 끝에서부터 가장 최근의 유효한 숫자 값을 추출합니다.
 *
 * @param {Array<number|null|undefined>|null|undefined} series - 숫자 시계열 배열
 * @returns {number|null} 최근 유효 숫자 또는 null
 */
function extractLatestNumeric(series) {
  if (!Array.isArray(series) || series.length === 0) {
    return null;
  }
  for (let i = series.length - 1; i >= 0; i -= 1) {
    const val = series[i];
    if (val !== null && val !== undefined && val !== '' && !Number.isNaN(Number(val))) {
      return Number(val);
    }
  }
  return null;
}

/**
 * 시계열 응답에서 가장 최근 유효 VIX 수치를 추출합니다.
 *
 * @param {{ vix?: Array<number|null|undefined> }|null|undefined} historicalData - 시계열 응답
 * @returns {number|null} 최근 유효 VIX 값 또는 null
 */
export function extractLatestVix(historicalData) {
  return extractLatestNumeric(historicalData?.vix);
}

/**
 * 시계열 응답에서 가장 최근 유효 낙폭(DD/MDD) 수치를 추출합니다.
 *
 * @param {{ mdd?: Array<number|null|undefined> }|null|undefined} historicalData - 시계열 응답
 * @returns {number|null} 최근 유효 낙폭 값(%) 또는 null
 */
export function extractLatestDrawdown(historicalData) {
  return extractLatestNumeric(historicalData?.mdd);
}

/**
 * 지수 현재가 및 전일 대비 등락률을 요약 맵에서 우선 조회하고,
 * 선택된 지수인데 요약 맵이 비어 있으면 차트 시계열 마지막 두 포인트로 폴백 계산합니다.
 *
 * @param {Record<string, { current_price?: number, change_rate?: number }>|null|undefined} indicesPrices - 지수 시세 맵
 * @param {string} indexName - 지수명
 * @param {Array<{ value?: number|null }>} chartData - 차트 시계열 배열
 * @param {boolean} [isSelected=false] - 현재 선택된 지수 여부
 * @returns {{ current_price: number|null, change_rate: number }|null} 시세 요약 객체 또는 null
 */
export function resolveIndexPriceInfo(indicesPrices, indexName, chartData, isSelected = false) {
  if (indicesPrices?.[indexName]) {
    return indicesPrices[indexName];
  }
  if (!isSelected || !Array.isArray(chartData) || chartData.length === 0) {
    return null;
  }
  const latest = chartData[chartData.length - 1];
  const prev = chartData.length > 1 ? chartData[chartData.length - 2] : null;
  return {
    current_price: latest.value,
    change_rate:
      prev && prev.value
        ? ((latest.value - prev.value) / prev.value) * 100
        : 0,
  };
}

/**
 * 차트 시계열 데이터로부터 기간 내 2대 극단값(최대 공포 피크 & 최대 낙폭 바닥)을 추출합니다.
 *
 * @param {Array<{ date: string, value: number|null, mdd: number|null, vix: number|null }>|null|undefined} chartData - 차트 시계열
 * @returns {{ maxVix: object|null, worstMdd: object|null } | null} 극단값 객체 또는 null
 */
export function calculateExtremeStats(chartData) {
  if (!chartData || !Array.isArray(chartData) || chartData.length === 0) {
    return null;
  }

  let maxVixItem = null;
  let worstMddItem = null;

  for (const item of chartData) {
    if (!item) continue;

    if (item.vix !== null && item.vix !== undefined && !isNaN(item.vix)) {
      if (!maxVixItem || item.vix > maxVixItem.vix) {
        maxVixItem = item;
      }
    }

    if (item.mdd !== null && item.mdd !== undefined && !isNaN(item.mdd)) {
      if (!worstMddItem || item.mdd < worstMddItem.mdd) {
        worstMddItem = item;
      }
    }
  }

  if (!maxVixItem && !worstMddItem) {
    return null;
  }

  return {
    maxVix: maxVixItem,
    worstMdd: worstMddItem,
  };
}

/**
 * 벤치마크 비교 조회 기간 메타데이터
 */
export const BENCHMARK_PERIODS = [
  { value: 'YTD', label: 'YTD', desktopLabel: '올해 누적 (YTD)', testId: 'benchmark-period-ytd' },
  { value: '1M', label: '1M', desktopLabel: '1개월', testId: 'benchmark-period-1m' },
  { value: '3M', label: '3M', desktopLabel: '3개월', testId: 'benchmark-period-3m' },
  { value: '1Y', label: '1Y', desktopLabel: '1년', testId: 'benchmark-period-1y' },
];

/**
 * 벤치마크 차트 시리즈 메타데이터 (내 포트폴리오 + 4대 지수)
 */
export const BENCHMARK_SERIES_META = [
  {
    key: '내 포트폴리오',
    label: '내 포트폴리오',
    color: '#3182F6',
    strokeWidth: 2.5,
    isPortfolio: true,
  },
  ...MAJOR_INDICES.map((idx) => ({
    key: idx.name,
    label: idx.name,
    color: idx.benchmarkColor,
    strokeWidth: 1.5,
    isPortfolio: false,
  })),
];

/**
 * 0% 기준 정규화 누적 수익률(%) 시계열로부터 최대 낙폭(MDD, %)을 계산합니다.
 *
 * @param {Array<number|null|undefined>|null|undefined} returns - 누적 수익률 배열
 * @returns {number} 소수점 둘째 자리까지 반올림된 최대 낙폭(%)
 */
export function calculateMddFromReturns(returns) {
  if (!returns || !Array.isArray(returns) || returns.length === 0) return 0.0;
  let peak = 100.0;
  let maxMdd = 0.0;

  for (const r of returns) {
    if (r === null || r === undefined || isNaN(r)) continue;
    const price = 100.0 + Number(r);
    if (price > peak) {
      peak = price;
    }
    const dd = peak > 0 ? ((price - peak) / peak) * 100.0 : 0.0;
    if (dd < maxMdd) {
      maxMdd = dd;
    }
  }
  return Math.round(maxMdd * 100) / 100;
}

/**
 * 벤치마크 API 응답의 차트 데이터셋을 Recharts 행 배열로 변환합니다.
 *
 * @param {{ chart?: { labels?: string[], datasets?: Array<{ label: string, data: number[] }> } }|null|undefined} benchmarkData
 * @returns {Array<Record<string, any>>} Recharts용 시계열 행 배열
 */
export function buildBenchmarkChartData(benchmarkData) {
  if (!benchmarkData?.chart?.labels || !benchmarkData?.chart?.datasets) {
    return [];
  }

  const { labels, datasets } = benchmarkData.chart;
  return labels.map((label, idx) => {
    const row = { date: label };
    datasets.forEach((ds) => {
      if (ds && ds.label) {
        row[ds.label] = ds.data?.[idx] !== undefined ? ds.data[idx] : null;
      }
    });
    return row;
  });
}

/**
 * 벤치마크 응답에서 포트폴리오 수익률, 포트폴리오 MDD, 4대 지수별 MDD 요약을 추출합니다.
 *
 * @param {object|null|undefined} benchmarkData - `/api/benchmark` 응답 객체
 * @returns {{
 *   indicesMdd: Record<string, number|null>,
 *   portfolioReturn: number|null,
 *   portfolioMdd: number|null,
 * }} 요약 지표 객체
 */
export function extractBenchmarkSummary(benchmarkData) {
  const indicesMdd = {
    'S&P 500': null,
    NASDAQ: null,
    KOSPI: null,
    KOSDAQ: null,
  };

  if (!benchmarkData) {
    return { indicesMdd, portfolioReturn: null, portfolioMdd: null };
  }

  if (benchmarkData.indices) {
    Object.values(benchmarkData.indices).forEach((idxItem) => {
      if (idxItem && idxItem.name && idxItem.mdd !== undefined) {
        indicesMdd[idxItem.name] = idxItem.mdd;
      }
    });
  }

  if (benchmarkData.chart?.datasets) {
    benchmarkData.chart.datasets.forEach((ds) => {
      if (ds && ds.label && ds.label !== '내 포트폴리오') {
        const matchedIndex = findMajorIndex(ds.label);
        if (matchedIndex && indicesMdd[matchedIndex.name] === null && Array.isArray(ds.data)) {
          indicesMdd[matchedIndex.name] = calculateMddFromReturns(ds.data);
        }
      }
    });
  }

  const portfolioReturn =
    benchmarkData?.portfolio?.ytd_return !== undefined ? benchmarkData.portfolio.ytd_return : null;

  const portfolioDs = benchmarkData?.chart?.datasets?.find((ds) => ds.label === '내 포트폴리오');
  const portfolioMdd = portfolioDs?.data ? calculateMddFromReturns(portfolioDs.data) : null;

  return { indicesMdd, portfolioReturn, portfolioMdd };
}
