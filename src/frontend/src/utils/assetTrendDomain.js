import { useState, useMemo, useCallback } from 'react';

/**
 * 자산 추이 및 수익 지수(Index) 차트 공유 도메인 모듈
 *
 * 데스크톱(AssetChart)과 모바일(MobileAssetTrendCard)에서 공통으로 사용하는
 * 상수, 포맷터, 시계열/낙폭 파생 계산, 요약 지표 추출, 호버 포인트 해석 및
 * 상태 훅(useAssetChartState)을 단일 원천으로 캡슐화합니다.
 */

export const BASE_INDEX = 1000;
const DRAWDOWN_ZERO_EPSILON = 0.005;

export const CHART_MODES = [
  { key: 'asset', label: '총자산 규모 (원)' },
  { key: 'index', label: '수익 지수 (Index)' },
];

/**
 * 지수 값을 소수점 둘째 자리까지 포맷팅하여 'pt' 단위를 붙여 반환합니다.
 *
 * @param {number} val - 지수 수치
 * @returns {string} 포맷팅된 지수 문자열 (예: '1,284.50 pt')
 */
export const formatIndexPt = (val) => {
  const num = Number(val ?? BASE_INDEX);
  return `${num.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} pt`;
};

/**
 * 등락률 수치를 부호(+/-)와 함께 소수점 둘째 자리 퍼센트 문자열로 반환합니다.
 *
 * @param {number} val - 등락률 수치
 * @returns {string} 포맷팅된 등락률 문자열 (예: '+28.45%')
 */
export const formatSignedPercent = (val) => {
  const num = Number(val ?? 0);
  return `${num >= 0 ? '+' : ''}${num.toFixed(2)}%`;
};

/**
 * 낙폭 수치가 0보다 유의미하게 작은 음수인지 판별합니다.
 *
 * @param {number|null|undefined} val - 낙폭 퍼센트 수치
 * @returns {boolean} 음수 낙폭 여부
 */
export const isNegativeDrawdown = (val) => {
  const num = Number(val);
  return val !== null && val !== undefined && !Number.isNaN(num) && num <= -DRAWDOWN_ZERO_EPSILON;
};

/**
 * 낙폭(DD / MDD) 수치를 소수점 둘째 자리 퍼센트 문자열로 포맷팅합니다.
 * 0에 근접한 값은 '-0.00%' 방지를 위해 '0.00%'로 반환합니다.
 *
 * @param {number|null|undefined} val - 낙폭 퍼센트 수치 (<= 0)
 * @returns {string} 포맷팅된 낙폭 문자열 (예: '-12.34%', '0.00%')
 */
export const formatDrawdown = (val) => {
  const num = Number(val);
  if (val === null || val === undefined || Number.isNaN(num) || Math.abs(num) < DRAWDOWN_ZERO_EPSILON) {
    return '0.00%';
  }
  return `${num.toFixed(2)}%`;
};

/**
 * 금액 수치를 전체 원화 표기 문자열로 포맷팅합니다 (프라이버시 마스킹 연동).
 *
 * @param {number} val - 평가 금액
 * @param {Function} [maskValue] - 마스킹 함수
 * @returns {string} 포맷팅된 원화 금액 문자열 (예: '143,864,000 원' 또는 '*** 원')
 */
export const formatFullCurrency = (val, maskValue) => {
  const formatted = Math.round(Number(val || 0)).toLocaleString();
  return `${typeof maskValue === 'function' ? maskValue(formatted) : formatted} 원`;
};

/**
 * 'YYYY-MM-DD' 날짜 문자열을 표시용 'YYYY.MM.DD' 형식으로 변환합니다.
 *
 * @param {string} dateStr - ISO 날짜 문자열
 * @returns {string} 변환된 날짜 문자열
 */
export const formatDisplayDate = (dateStr) => {
  if (typeof dateStr === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
    return dateStr.replace(/-/g, '.');
  }
  return dateStr ? new Date(dateStr).toLocaleDateString() : '-';
};

/**
 * 수익 지수 차트 Y축 눈금 포맷터입니다.
 *
 * @param {number} val - Y축 눈금 값
 * @returns {string} 포맷팅된 Y축 눈금 문자열
 */
export const formatIndexAxis = (val) => {
  if (val === null || val === undefined) return '0 pt';
  return `${Number(val).toLocaleString()} pt`;
};

/**
 * 자산 규모(원) 차트 Y축 눈금 포맷터입니다 (프라이버시 마스킹 연동).
 *
 * @param {number} val - 금액 수치
 * @param {Function} [maskValue] - 마스킹 함수
 * @returns {string} 축약 포맷팅 또는 마스킹된 금액 문자열
 */
export const formatShortCurrency = (val, maskValue) => {
  if (val === null || val === undefined) return '0';

  if (typeof maskValue === 'function' && maskValue(null) === '***') {
    return '***';
  }

  if (val >= 100000000) return `${(val / 100000000).toFixed(1)} 억`;
  if (val >= 10000) return `${(val / 10000).toFixed(0)} 만`;
  return val.toLocaleString();
};

/**
 * X축 타임스탬프를 'YY/M/D' 단축 날짜 문자열로 포맷팅합니다.
 *
 * @param {number} ts - 밀리초 타임스탬프
 * @returns {string} 'YY/M/D' 형식 문자열
 */
export const formatShortDateTick = (ts) => {
  const date = new Date(ts);
  const year = date.getFullYear().toString().slice(-2);
  return `${year}/${date.getMonth() + 1}/${date.getDate()}`;
};

/**
 * 선택된 계좌 필터 키에 해당하는 표시 이름을 반환합니다.
 *
 * @param {string} filter - 'total' 또는 'acc_{id}'
 * @param {Array} accounts - 계좌 목록
 * @returns {string} 필터 표시명
 */
export const getCurrentFilterName = (filter, accounts) => {
  if (filter === 'total') return '총 자산';
  return accounts?.find((a) => `acc_${a.id}` === filter)?.name || '계좌';
};

/**
 * 히스토리 시계열을 차트 모드('asset' | 'index')와 계좌 필터에 맞게 변환하고,
 * 현재 표시 중인 displayValue 시계열 기준 고점 대비 낙폭(drawdown)을 함께 계산합니다.
 *
 * @param {Array} history - 스냅샷 시계열 배열
 * @param {'asset' | 'index'} chartMode - 차트 표시 모드
 * @param {string} filter - 계좌 필터 키 ('total' 또는 'acc_{id}')
 * @returns {Array} Recharts 렌더링용 데이터 배열 (displayValue, drawdown 포함)
 */
export const buildChartDisplayData = (history, chartMode, filter) => {
  if (!history || history.length === 0) return [];

  let runningPeak = -Infinity;

  return history.map((item) => {
    const displayValue =
      chartMode === 'index'
        ? Number(item.index ?? BASE_INDEX)
        : filter === 'total'
          ? Number(item.total || 0)
          : Number(item[filter] || 0);

    if (displayValue > runningPeak) {
      runningPeak = displayValue;
    }

    const drawdown =
      runningPeak > 0 ? ((displayValue - runningPeak) / runningPeak) * 100 : 0;

    return {
      ...item,
      timestamp: new Date(item.date).getTime(),
      displayValue,
      drawdown,
    };
  });
};

/**
 * 변환된 차트 시계열에서 상시 요약 바용 최신 지표 및 역대 최대 낙폭(MDD)을 추출합니다.
 *
 * @param {Array} chartData - buildChartDisplayData가 반환한 시계열 배열
 * @returns {Object} 상시 요약 지표 객체
 */
export const getChartSummaryMetrics = (chartData) => {
  if (!chartData || chartData.length === 0) {
    return {
      latest: null,
      latestValue: 0,
      latestIndex: BASE_INDEX,
      latestCumReturn: 0,
      currentDrawdown: 0,
      maxDrawdown: 0,
    };
  }

  const latest = chartData[chartData.length - 1];
  const maxDrawdown = chartData.reduce(
    (minDd, item) => Math.min(minDd, Number(item.drawdown ?? 0)),
    0
  );

  return {
    latest,
    latestValue: Number(latest.displayValue ?? 0),
    latestIndex: Number(latest.index ?? BASE_INDEX),
    latestCumReturn: Number(latest.index_cum_return_pct ?? 0),
    currentDrawdown: Number(latest.drawdown ?? 0),
    maxDrawdown,
  };
};

/**
 * Recharts AreaChart의 onMouseMove 상태 객체에서 호버 중인 데이터 포인트를 안전하게 추출합니다.
 *
 * @param {Object} chartState - Recharts 차트 이벤트 상태 객체
 * @param {Array} chartData - 현재 차트 시계열 배열
 * @returns {Object|null} 호버 중인 데이터 포인트 또는 null
 */
export const resolveHoveredChartPoint = (chartState, chartData) => {
  if (!chartState || chartState.isTooltipActive === false || !Array.isArray(chartData)) {
    return null;
  }

  if (chartState.activeTooltipIndex !== undefined && chartState.activeTooltipIndex !== null) {
    const idx = Number(chartState.activeTooltipIndex);
    if (Number.isInteger(idx) && idx >= 0 && idx < chartData.length) {
      return chartData[idx];
    }
  }

  return chartState.activePayload?.[0]?.payload || null;
};

/**
 * 차트 영역을 가리는 플로팅 툴팁을 렌더링하지 않기 위한 빈 툴팁 렌더러입니다.
 *
 * @returns {null}
 */
export const renderNullTooltip = () => null;

/**
 * 데스크탑 및 모바일 자산 추이 차트에서 공통으로 사용하는 상태 및 파생 지표 훅입니다.
 *
 * @param {Object} params
 * @param {Array} [params.history] - 스냅샷 시계열 배열
 * @param {Array} [params.accounts] - 계좌 목록 배열
 * @returns {Object} 차트 모드, 필터, 호버 포인트, 파생 시계열/요약 지표 및 이벤트 핸들러
 */
export const useAssetChartState = ({ history, accounts }) => {
  const [chartMode, setChartMode] = useState('asset');
  const [filter, setFilter] = useState('total');
  const [hoveredPoint, setHoveredPoint] = useState(null);

  const chartData = useMemo(
    () => buildChartDisplayData(history, chartMode, filter),
    [history, filter, chartMode]
  );

  const summary = useMemo(() => getChartSummaryMetrics(chartData), [chartData]);
  const currentFilterName = getCurrentFilterName(filter, accounts);

  const handleModeChange = useCallback((nextMode) => {
    setChartMode(nextMode);
    setHoveredPoint(null);
  }, []);

  const handleFilterChange = useCallback((nextFilter) => {
    setFilter(nextFilter);
    setHoveredPoint(null);
  }, []);

  const handleChartMouseMove = useCallback(
    (chartState) => {
      setHoveredPoint(resolveHoveredChartPoint(chartState, chartData));
    },
    [chartData]
  );

  const clearHoveredPoint = useCallback(() => {
    setHoveredPoint(null);
  }, []);

  return {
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
  };
};
