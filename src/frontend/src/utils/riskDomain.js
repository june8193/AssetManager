/**
 * 포트폴리오 내재 변동성 리스크 진단 공유 도메인 모듈
 *
 * 데스크톱(시뮬레이션 포함)과 모바일(읽기 전용)에서 공통으로 사용하는
 * 기간·정렬 옵션, 변동성 상태 배지, 게이지 스케일, 액셀/완충 자산 분류,
 * 현금 최상단 고정 정렬, 차트 시계열 변환, 시뮬레이션 연산을 단일 원천으로 캡슐화합니다.
 */
import { apiClient } from '../services/apiClient';

const TRADING_DAYS_PER_YEAR = 252;

export const RISK_PERIODS = [
  { value: '1M', label: '1개월' },
  { value: '3M', label: '3개월' },
  { value: '1Y', label: '1년 (표준)' },
];

export const RISK_SORT_OPTIONS = [
  { key: 'volatility_share', label: '기여도순', desktopLabel: '흔들림 기여도순' },
  { key: 'annualized_volatility', label: '자체 변동성순', desktopLabel: '자체 변동성순' },
  { key: 'valuation_krw', label: '보유금액순', desktopLabel: '보유금액순' },
];

export const ACCEL_BUFFER_SORT_OPTIONS = [
  { key: 'share', label: '기여도순' },
  { key: 'weight', label: '비중순' },
];

/**
 * 액셀·완충 자산 칩의 우선 지표 순서에 따라 수치 라벨을 포맷합니다.
 *
 * @param {number} weight - 비중(%)
 * @param {number} share - 흔들림 기여도(%)
 * @param {'share'|'weight'} [sortBy='share'] - 정렬 기준
 * @returns {string}
 */
export function formatAccelBufferChipMetrics(weight, share, sortBy = 'share') {
  const w = (weight ?? 0).toFixed(1);
  const s = (share ?? 0).toFixed(1);
  return sortBy === 'weight' ? `비중 ${w}% · 기여도 ${s}%` : `기여도 ${s}% · 비중 ${w}%`;
}

/**
 * 3대 시장 지수(S&P 500, NASDAQ, KOSPI) 변동성 스펙트럼 단일 색상 팔레트 및 카드 스타일 메타데이터.
 */
export const RISK_BENCHMARKS = [
  {
    key: 'sp500',
    label: 'S&P 500',
    color: '#00A870',
    dotClass: 'bg-[#00A870]',
    cardClass: 'bg-[#00A870]/5 border-[#00A870]/25',
  },
  {
    key: 'nasdaq',
    label: 'NASDAQ',
    color: '#D97706',
    dotClass: 'bg-[#D97706]',
    cardClass: 'bg-[#D97706]/5 border-[#D97706]/25',
  },
  {
    key: 'kospi',
    label: 'KOSPI',
    color: '#EC4899',
    dotClass: 'bg-[#EC4899]',
    cardClass: 'bg-[#EC4899]/5 border-[#EC4899]/25',
  },
];

/**
 * 리스크 메뉴 8개 지표의 개념 및 계산 방법 메타데이터 단일 원천.
 * 개인 보유 금액·비중·수익률 등의 수치를 포함하지 않으며 외부 AI 질문용 복사에 재사용됩니다.
 */
export const RISK_METRIC_DESCRIPTIONS = {
  portfolio_vol: {
    title: '포트폴리오 내재 변동성',
    concept: '보유 자산의 비중과 종목 간 상관관계(분산 효과)를 반영해 향후 1년간 포트폴리오 가치가 위아래로 흔들릴 수 있는 예상 연율화 변동 폭입니다.',
    formula: '√(wᵀ · Σ · w) — 자산 비중 벡터(w)와 일별 수익률 연율화 공분산 행렬(Σ, 252거래일 기준)의 행렬곱 제곱근으로 산출합니다.',
  },
  daily_vol: {
    title: '평소 하루 평균 출렁임',
    concept: '연율화 내재 변동성을 거래일 기준으로 환산해, 일반적인 하루 동안 포트폴리오가 오르내릴 수 있는 표준편차 범위입니다.',
    formula: '연율화 포트폴리오 변동성(%) ÷ √252 (예상 일간 변동 금액 = 총 평가액 × 일간 변동성%)',
  },
  market_ratio: {
    title: '시장 대비 변동성 배수',
    concept: '대표 시장 지수(S&P 500 등)와 비교해 내 포트폴리오가 얼마나 더 공격적이거나 안정적인지를 나타내는 상대 위험 배수입니다.',
    formula: '포트폴리오 연율화 변동성 ÷ 기준 지수(S&P 500) 연율화 변동성 (0.85 미만 안정적, 0.85~1.15 시장 유사, 1.15 초과 공격적)',
  },
  index_vol: {
    title: '시장 지수 변동성 (S&P 500 · NASDAQ · KOSPI)',
    concept: '동일한 분석 기간 동안 미국 및 국내 대표 주가지수가 보인 연율화 변동성으로, 포트폴리오 위험 수준을 가늠하는 기준선입니다.',
    formula: '각 지수 일별 수익률의 표본 표준편차 × √252 × 100(%)',
  },
  asset_vol: {
    title: '종목 자체 변동성',
    concept: '다른 자산과의 상관관계를 배제하고 해당 종목 단독으로 지난 기간 동안 얼마나 크게 출렁였는지 나타내는 연율화 변동성입니다.',
    formula: '개별 종목 일별 수익률의 표본 표준편차 × √252 × 100(%)',
  },
  vol_share: {
    title: '흔들림 기여도 (위험 기여 점유율)',
    concept: '단순 평가 비중이 아니라, 각 종목이 전체 포트폴리오 변동성에서 실제로 몇 %의 위험을 유발하고 있는지 나타내는 기여 비중입니다.',
    formula: '(종목별 한계 위험 기여도 wᵢ · (Σw)ᵢ ÷ σₚ) ÷ 포트폴리오 전체 변동성(σₚ) × 100(%)',
  },
  mdd_defense: {
    title: 'MDD 방어력',
    concept: '분석 기간 내 직전 최고점(Peak) 대비 하락한 누적 낙폭(Drawdown) 추이를 시장 지수와 비교해 하락장 방어력을 확인하는 지표입니다.',
    formula: '(특정 시점 누적 지수 ÷ 해당 시점까지의 직전 최고점 - 1) × 100(%)',
  },
  accel_buffer: {
    title: '액셀 자산 · 완충 자산 분류 기준',
    concept: 'S&P 500 변동성을 기준으로 시장보다 크게 흔들리며 위험을 주도하는 액셀 자산과, 현금·저변동성으로 충격을 흡수하는 완충 자산을 구분합니다.',
    formula: '액셀 자산: 비현금 · 비중 > 0 · 자체 변동성 ≥ S&P 500 변동성 / 완충 자산: 현금 또는 비중 > 0 · 자체 변동성 < S&P 500 변동성 (공통 정렬 토글로 기여도순·비중순 전환)',
  },
};

/**
 * 지표 키에 해당하는 설명 메타데이터를 AI 질문용 클립보드 복사 텍스트로 포맷합니다.
 *
 * @param {string} metricKey - RISK_METRIC_DESCRIPTIONS 키
 * @returns {string} 포맷된 복사 텍스트 (미정의 키는 빈 문자열 반환)
 */
export function formatRiskDescriptionForCopy(metricKey) {
  if (!metricKey || typeof metricKey !== 'string') return '';
  const entry = Object.prototype.hasOwnProperty.call(RISK_METRIC_DESCRIPTIONS, metricKey)
    ? RISK_METRIC_DESCRIPTIONS[metricKey]
    : null;
  if (!entry) return '';
  return `[${entry.title}]\n개념: ${entry.concept}\n계산 방법: ${entry.formula}`;
}

const VOLATILITY_BADGE_THEMES = {
  stable: {
    label: '안정적 (시장 하회)',
    desktop: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    mobile: 'bg-[#E8F8F2] text-[#00A870] border-[#00A870]/30',
  },
  neutral: {
    label: '시장 유사',
    desktop: 'bg-blue-50 text-blue-700 border-blue-200',
    mobile: 'bg-[#E8F3FF] text-[#3182F6] border-[#3182F6]/30',
  },
  aggressive: {
    label: '공격적 (시장 상회)',
    desktop: 'bg-amber-50 text-amber-700 border-amber-200',
    mobile: 'bg-[#FFF8E6] text-[#D97706] border-[#D97706]/30',
  },
};

/**
 * S&P 500 대비 변동성 배수에 따른 상태 배지 정보를 반환합니다.
 *
 * @param {number} ratio - S&P 500 대비 변동성 배수
 * @param {'desktop'|'mobile'} [theme='desktop'] - 뷰포트 테마
 * @returns {{ label: string, badgeClass: string }}
 */
export function getVolatilityStatusBadge(ratio, theme = 'desktop') {
  const key = ratio < 0.85 ? 'stable' : ratio <= 1.15 ? 'neutral' : 'aggressive';
  const entry = VOLATILITY_BADGE_THEMES[key];
  return {
    label: entry.label,
    badgeClass: entry[theme] || entry.desktop,
  };
}

/**
 * 스펙트럼 게이지 최대 스케일을 계산합니다 (최소 20 기준, 후보 최댓값의 1.15배 올림).
 *
 * @param {object|null} data - 리스크 API 응답 객체
 * @param {number[]} [extraVolatilities=[]] - 시뮬레이션 등 추가 비교 변동성 배열
 * @returns {number}
 */
export function computeGaugeMax(data, extraVolatilities = []) {
  if (!data) return 30;
  const candidates = [
    data.portfolio?.annualized_volatility || 0,
    data.benchmarks?.sp500?.annualized_volatility || 0,
    data.benchmarks?.nasdaq?.annualized_volatility || 0,
    data.benchmarks?.kospi?.annualized_volatility || 0,
    ...extraVolatilities.map((v) => v || 0),
    20,
  ];
  return Math.ceil(Math.max(...candidates) * 1.15);
}

/**
 * 변동성 수치를 스펙트럼 게이지 퍼센트 위치로 변환합니다.
 *
 * @param {number} val - 변동성 수치(%)
 * @param {number} gaugeMax - 게이지 최대값
 * @param {number} [minPct=0] - 최소 클램핑 퍼센트
 * @param {number} [maxPct=100] - 최대 클램핑 퍼센트
 * @returns {number}
 */
export function toGaugePercent(val, gaugeMax, minPct = 0, maxPct = 100) {
  if (!gaugeMax) return 0;
  return Math.max(minPct, Math.min(maxPct, (val / gaugeMax) * 100));
}

/**
 * 대상 변동성의 S&P 500 변동성 대비 배수를 계산합니다.
 * S&P 500 변동성이 0이거나 유효하지 않으면 안전하게 0을 반환합니다.
 *
 * @param {number} targetVol - 대상 연율화 변동성(%)
 * @param {number} sp500Vol - S&P 500 연율화 변동성(%)
 * @returns {number}
 */
export function computeSp500Ratio(targetVol, sp500Vol) {
  if (!Number.isFinite(targetVol) || !Number.isFinite(sp500Vol) || sp500Vol <= 0) {
    return 0;
  }
  return targetVol / sp500Vol;
}

/**
 * API 벤치마크 응답 객체로부터 3대 지수 스펙트럼 표시용 항목 목록을 생성합니다.
 *
 * @param {object|null|undefined} benchmarks - 백엔드 benchmarks 응답 객체
 * @returns {Array<{ key: string, label: string, color: string, dotClass: string, cardClass: string, volatility: number, sp500Ratio: number }>}
 */
export function buildBenchmarkSpectrumItems(benchmarks) {
  const sp500Vol = benchmarks?.sp500?.annualized_volatility ?? 0;
  return RISK_BENCHMARKS.map((meta) => {
    const volatility = benchmarks?.[meta.key]?.annualized_volatility ?? 0;
    return {
      ...meta,
      volatility,
      sp500Ratio: computeSp500Ratio(volatility, sp500Vol),
    };
  });
}

/**
 * 비현금 보유 종목 중 변동성 기여도 상위 3개(액셀 Top 3)를 반환합니다.
 *
 * @param {Array} assets - 자산 목록
 * @param {object} [options]
 * @param {boolean} [options.useSimulated=false] - 시뮬레이션 필드(`sim_volatility_share`) 사용 여부
 * @returns {Array}
 */
export function getAccelTop3(assets, { useSimulated = false } = {}) {
  if (!assets?.length) return [];
  const shareKey = useSimulated ? 'sim_volatility_share' : 'volatility_share';
  return [...assets]
    .filter((a) => !a.is_cash && (a[shareKey] ?? 0) > 0)
    .sort((a, b) => (b[shareKey] ?? 0) - (a[shareKey] ?? 0))
    .slice(0, 3);
}

function resolveClassificationContext(sp500Vol, useSimulated, sortBy = 'share') {
  const weightKey = useSimulated ? 'sim_weight' : 'weight';
  const shareKey = useSimulated ? 'sim_volatility_share' : 'volatility_share';
  return {
    benchmarkVol: sp500Vol || 15,
    weightKey,
    shareKey,
    sortKey: sortBy === 'weight' ? weightKey : shareKey,
  };
}

function isBufferAsset(asset, weightKey, benchmarkVol) {
  return (
    asset.is_cash ||
    ((asset[weightKey] ?? 0) > 0 && (asset.annualized_volatility ?? 0) < benchmarkVol)
  );
}

/**
 * 현금 및 S&P 500 변동성보다 낮은 저변동성 보유 자산(완충 자산)을 필터링합니다.
 *
 * @param {Array} assets - 자산 목록
 * @param {number} [sp500Vol=15] - S&P 500 연율화 변동성(%)
 * @param {object} [options]
 * @param {boolean} [options.useSimulated=false] - 시뮬레이션 비중(`sim_weight`) 사용 여부
 * @returns {Array}
 */
export function getBufferAssets(assets, sp500Vol = 15, { useSimulated = false } = {}) {
  if (!assets?.length) return [];
  const { benchmarkVol, weightKey } = resolveClassificationContext(sp500Vol, useSimulated);
  return assets.filter((a) => isBufferAsset(a, weightKey, benchmarkVol));
}

function summarizeClassifiedAssets(classifiedAssets, weightKey, shareKey) {
  let totalWeight = 0;
  let totalShare = 0;
  for (const asset of classifiedAssets) {
    totalWeight += asset[weightKey] ?? 0;
    totalShare += asset[shareKey] ?? 0;
  }
  return {
    assets: classifiedAssets,
    totalWeight,
    totalShare,
  };
}

/**
 * S&P 500 변동성 이상인 비현금 보유 종목(액셀 자산) 전체를 필터링해 선택 기준 내림차순으로 정렬하고 합계를 반환합니다.
 *
 * @param {Array} assets - 자산 목록
 * @param {number} [sp500Vol=15] - S&P 500 연율화 변동성(%)
 * @param {object} [options]
 * @param {boolean} [options.useSimulated=false] - 시뮬레이션 필드(`sim_weight`, `sim_volatility_share`) 사용 여부
 * @param {'share'|'weight'} [options.sortBy='share'] - 정렬 기준 ('share': 기여도순, 'weight': 비중순)
 * @returns {{ assets: Array, totalWeight: number, totalShare: number }}
 */
export function classifyAccelAssets(
  assets,
  sp500Vol = 15,
  { useSimulated = false, sortBy = 'share' } = {}
) {
  if (!assets?.length) return { assets: [], totalWeight: 0, totalShare: 0 };
  const { benchmarkVol, weightKey, shareKey, sortKey } = resolveClassificationContext(
    sp500Vol,
    useSimulated,
    sortBy
  );

  const filtered = assets
    .filter(
      (a) =>
        !a.is_cash &&
        (a[weightKey] ?? 0) > 0 &&
        (a.annualized_volatility ?? 0) >= benchmarkVol
    )
    .sort((a, b) => (b[sortKey] ?? 0) - (a[sortKey] ?? 0));

  return summarizeClassifiedAssets(filtered, weightKey, shareKey);
}

/**
 * 현금 및 S&P 500 변동성 미만 저변동성 보유 자산(완충 자산)을 필터링해
 * 선택 기준 내림차순으로 정렬하고 합계를 반환합니다.
 *
 * @param {Array} assets - 자산 목록
 * @param {number} [sp500Vol=15] - S&P 500 연율화 변동성(%)
 * @param {object} [options]
 * @param {boolean} [options.useSimulated=false] - 시뮬레이션 필드(`sim_weight`, `sim_volatility_share`) 사용 여부
 * @param {'share'|'weight'} [options.sortBy='share'] - 정렬 기준 ('share': 기여도순, 'weight': 비중순)
 * @returns {{ assets: Array, totalWeight: number, totalShare: number }}
 */
export function classifyBufferAssets(
  assets,
  sp500Vol = 15,
  { useSimulated = false, sortBy = 'share' } = {}
) {
  if (!assets?.length) return { assets: [], totalWeight: 0, totalShare: 0 };
  const { benchmarkVol, weightKey, shareKey, sortKey } = resolveClassificationContext(
    sp500Vol,
    useSimulated,
    sortBy
  );

  const filtered = assets
    .filter((a) => isBufferAsset(a, weightKey, benchmarkVol))
    .sort((a, b) => (b[sortKey] ?? 0) - (a[sortKey] ?? 0));

  return summarizeClassifiedAssets(filtered, weightKey, shareKey);
}

/**
 * 현금 행을 최상단에 고정하고 비현금 종목만 지정 기준·방향으로 정렬합니다.
 *
 * @param {Array} assets - 자산 목록
 * @param {string} sortKey - 정렬 키 ('volatility_share' | 'annualized_volatility' | 'valuation_krw')
 * @param {'desc'|'asc'} [sortOrder='desc'] - 정렬 방향
 * @param {object} [options]
 * @param {boolean} [options.useSimulated=false] - 시뮬레이션 필드 사용 여부
 * @returns {Array}
 */
export function sortRiskAssets(
  assets,
  sortKey = 'volatility_share',
  sortOrder = 'desc',
  { useSimulated = false } = {}
) {
  if (!assets?.length) return [];
  const cashRows = assets.filter((a) => a.is_cash);
  const nonCashRows = assets.filter((a) => !a.is_cash);

  const getSortValue = (asset) => {
    if (useSimulated) {
      if (sortKey === 'valuation_krw') return asset.sim_valuation_krw ?? 0;
      if (sortKey === 'volatility_share') return asset.sim_volatility_share ?? 0;
    }
    return asset[sortKey] ?? 0;
  };

  nonCashRows.sort((a, b) => {
    const valA = getSortValue(a);
    const valB = getSortValue(b);
    return sortOrder === 'desc' ? valB - valA : valA - valB;
  });

  return [...cashRows, ...nonCashRows];
}

/**
 * 종목별 자체 변동성 vs 흔들림 기여도 막대 차트용 데이터를 생성합니다.
 *
 * @param {Array} assets - 자산 목록
 * @param {object} [options]
 * @param {number} [options.maxNameLength=10] - 차트 라벨 최대 글자 수
 * @param {boolean} [options.sortByShareDesc=false] - 기여도 내림차순 정렬 여부
 * @returns {Array}
 */
export function buildVolatilityBarData(
  assets,
  { maxNameLength = 10, sortByShareDesc = false } = {}
) {
  if (!assets?.length) return [];
  const filtered = assets.filter((a) => !a.is_cash && ((a.weight ?? 0) > 0 || a.is_added));
  const ordered = sortByShareDesc
    ? [...filtered].sort((a, b) => (b.volatility_share ?? 0) - (a.volatility_share ?? 0))
    : filtered;

  return ordered.map((a) => ({
    name: a.name.length > maxNameLength ? `${a.name.slice(0, maxNameLength)}…` : a.name,
    fullName: a.name,
    ticker: a.ticker,
    annualized_volatility: Number((a.annualized_volatility ?? 0).toFixed(2)),
    volatility_share: Number((a.volatility_share ?? 0).toFixed(2)),
  }));
}

/**
 * 벤치마크 대비 누적 낙폭(MDD) 시계열 차트 데이터를 생성합니다.
 *
 * @param {object|null} drawdownComparison - 일별 낙폭 비교 객체
 * @param {object} [options]
 * @param {number[]|null} [options.simDrawdownSeries=null] - 시뮬레이션 낙폭 시계열
 * @param {boolean} [options.isModified=false] - 시뮬레이션 수정 여부
 * @returns {Array}
 */
export function buildDrawdownChartData(
  drawdownComparison,
  { simDrawdownSeries = null, isModified = false } = {}
) {
  if (!drawdownComparison?.dates?.length) return [];
  const { dates, benchmarks: bmSeries, portfolio_current } = drawdownComparison;
  return dates.map((date, idx) => ({
    date,
    sp500: bmSeries?.sp500?.[idx] ?? 0,
    nasdaq: bmSeries?.nasdaq?.[idx] ?? 0,
    kospi: bmSeries?.kospi?.[idx] ?? 0,
    current: portfolio_current?.[idx] ?? 0,
    ...(isModified && simDrawdownSeries ? { simulated: simDrawdownSeries[idx] ?? 0 } : {}),
  }));
}

/**
 * 공분산 행렬과 자산별 일별 수익률 시계열을 기반으로 클라이언트 측 실시간 매매 시뮬레이션 결과를 계산합니다.
 *
 * @param {object} params
 * @param {object} params.data - 백엔드 `/api/v1/risk/volatility` 응답 데이터
 * @param {Record<string, number>} params.simValuations - 비현금 자산별 시뮬레이션 평가액(원) 맵
 * @param {number} [params.extraCashKrw=0] - 신규 여유자금 추가/인출 금액(원)
 * @returns {object|null} 시뮬레이션 포트폴리오 지표, 자산별 기여도, 낙폭 시계열
 */
export function computeSimulatedRisk({ data, simValuations, extraCashKrw = 0 }) {
  if (!data?.assets?.length) return null;

  const assets = data.assets;
  const covMatrix = data.covariance_matrix || [];
  const cashAsset = assets.find((a) => a.is_cash);
  const baseCash = cashAsset ? cashAsset.valuation_krw : 0;

  let netBuyDiff = 0;
  let isAssetChanged = false;

  assets.forEach((asset) => {
    if (asset.is_cash) return;
    const baseVal = asset.valuation_krw || 0;
    const simVal = simValuations[asset.ticker] ?? baseVal;
    netBuyDiff += simVal - baseVal;
    if (Math.abs(simVal - baseVal) > 1e-6 || asset.is_added) {
      isAssetChanged = true;
    }
  });

  const simCash = baseCash + extraCashKrw - netBuyDiff;
  const effectiveCash = Math.max(0, simCash);
  const isCashShortage = simCash < -1e-6;
  const cashShortageAmount = isCashShortage ? Math.abs(simCash) : 0;
  const isModified = isAssetChanged || Math.abs(extraCashKrw) > 1e-6;

  const resolvedValuations = assets.map((asset) => {
    if (asset.is_cash) return effectiveCash;
    return Math.max(0, simValuations[asset.ticker] ?? asset.valuation_krw ?? 0);
  });

  const simTotalValuation = resolvedValuations.reduce((acc, v) => acc + v, 0);
  const weights = resolvedValuations.map((val) =>
    simTotalValuation > 0 ? val / simTotalValuation : 0
  );

  const n = assets.length;
  const sigmaW = new Array(n).fill(0);
  for (let i = 0; i < n; i += 1) {
    const row = covMatrix[i] || [];
    let sum = 0;
    for (let j = 0; j < n; j += 1) {
      sum += (row[j] || 0) * weights[j];
    }
    sigmaW[i] = sum;
  }

  let variance = 0;
  for (let i = 0; i < n; i += 1) {
    variance += weights[i] * sigmaW[i];
  }
  const simAnnVol = isModified
    ? Math.sqrt(Math.max(0, variance))
    : data.portfolio.annualized_volatility;

  const simDailyPct = isModified
    ? simAnnVol / Math.sqrt(TRADING_DAYS_PER_YEAR)
    : data.portfolio.daily_volatility_pct;
  const simDailyKrw = isModified
    ? simTotalValuation * (simDailyPct / 100)
    : data.portfolio.daily_volatility_krw;

  const safeRatio = (benchKey, fallback) => {
    if (!isModified) return fallback;
    const bVol = data.benchmarks?.[benchKey]?.annualized_volatility || 0;
    return bVol > 0 ? simAnnVol / bVol : 0;
  };

  const simAssets = assets.map((asset, idx) => {
    const val = asset.is_cash ? simCash : resolvedValuations[idx];
    const weightPct = weights[idx] * 100;
    if (!isModified) {
      return {
        ...asset,
        sim_valuation_krw: val,
        sim_weight: asset.weight,
        sim_component_volatility: asset.component_volatility,
        sim_volatility_share: asset.volatility_share,
      };
    }

    const compVol =
      simAnnVol > 0 && !asset.is_cash ? (weights[idx] * sigmaW[idx]) / simAnnVol : 0;
    const volShare = simAnnVol > 0 && !asset.is_cash ? (compVol / simAnnVol) * 100 : 0;

    return {
      ...asset,
      sim_valuation_krw: val,
      sim_weight: weightPct,
      sim_component_volatility: compVol,
      sim_volatility_share: volShare,
    };
  });

  let simDrawdownSeries = null;
  const drawdown = data.drawdown_comparison;
  if (isModified && drawdown?.dates?.length) {
    const returnsMap = drawdown.asset_daily_returns || {};
    const datesLen = drawdown.dates.length;
    let indexVal = 100;
    let peakVal = 100;
    simDrawdownSeries = new Array(datesLen).fill(0);

    for (let t = 0; t < datesLen; t += 1) {
      let portRet = 0;
      for (let i = 0; i < n; i += 1) {
        if (assets[i].is_cash) continue;
        const series = returnsMap[assets[i].ticker];
        if (series && t < series.length) {
          portRet += weights[i] * (series[t] || 0);
        }
      }
      indexVal = indexVal * (1 + portRet);
      if (indexVal > peakVal) {
        peakVal = indexVal;
      }
      simDrawdownSeries[t] =
        peakVal > 0 ? Number((((indexVal / peakVal) - 1) * 100).toFixed(2)) : 0;
    }
  }

  return {
    isModified,
    simCash,
    effectiveCash,
    isCashShortage,
    cashShortageAmount,
    simTotalValuation,
    annualizedVolatility: simAnnVol,
    deltaVolatilityPctp: simAnnVol - data.portfolio.annualized_volatility,
    dailyVolatilityPct: simDailyPct,
    dailyVolatilityKrw: simDailyKrw,
    sp500Ratio: safeRatio('sp500', data.portfolio.sp500_ratio),
    nasdaqRatio: safeRatio('nasdaq', data.portfolio.nasdaq_ratio),
    kospiRatio: safeRatio('kospi', data.portfolio.kospi_ratio),
    assets: simAssets,
    simDrawdownSeries,
  };
}

/**
 * 포트폴리오 내재 변동성 리스크 진단 데이터를 백엔드 API에서 조회합니다.
 *
 * @param {object} [options]
 * @param {string} [options.period='1Y'] - 분석 기간 ('1M' | '3M' | '1Y')
 * @param {string[]} [options.extraTickers=[]] - 편입 테스트용 추가 티커 목록
 * @returns {Promise<object>}
 */
export async function fetchRiskVolatility({ period = '1Y', extraTickers = [] } = {}) {
  const params = { period };
  if (extraTickers.length > 0) {
    params.extra_tickers = extraTickers.join(',');
  }
  return apiClient.get('/api/v1/risk/volatility', params);
}
