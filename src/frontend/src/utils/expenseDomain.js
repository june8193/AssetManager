/**
 * 지출 모니터링 및 거래 원장 공유 도메인 모듈
 *
 * 데스크톱(ExpensesPage, ExpensePeriodSelector)과 모바일(MobileExpensesPage)에서
 * 공통으로 사용하는 24개월 옵션, 기간 프리셋 역산, 커스텀 기간 보정,
 * 통계·원장 API 파라미터 빌더를 단일 원천으로 캡슐화합니다.
 */

export const EXPENSE_OWNER_OPTIONS = ['전체', '장준', '성은'];
export const EXPENSE_PAGE_SIZE = 100;

export const EXPENSE_PRESET_OPTIONS = [
  { id: '1m', label: '당월', mobileLabel: '당월', offset: 0 },
  { id: '3m', label: '3개월', mobileLabel: '3개월', offset: 2 },
  { id: '6m', label: '6개월', mobileLabel: '6개월', offset: 5 },
  { id: '1y', label: '1년', mobileLabel: '1년', offset: 11 },
  { id: 'ytd', label: '올해 누적', mobileLabel: '올해' },
];

/**
 * 년월(YYYY-MM)과 오프셋(과거 개월 수)을 받아 과거 년월 문자열을 반환합니다.
 *
 * @param {string} ym - 기준 년월 (YYYY-MM)
 * @param {number} offsetMonths - 과거로 이동할 개월 수
 * @returns {string} 계산된 과거 년월 (YYYY-MM)
 */
export function getPastMonth(ym, offsetMonths) {
  if (!ym) return ym;
  const [yearStr, monthStr] = ym.split('-');
  let y = parseInt(yearStr, 10);
  let m = parseInt(monthStr, 10);
  if (Number.isNaN(y) || Number.isNaN(m)) return ym;

  for (let i = 0; i < offsetMonths; i++) {
    m -= 1;
    if (m === 0) {
      m = 12;
      y -= 1;
    }
  }
  return `${y}-${String(m).padStart(2, '0')}`;
}

/**
 * 기준일로부터 최근 N개월(기본 24개월)의 'YYYY-MM' 목록을 최신순으로 생성합니다.
 *
 * @param {number} [count=24] - 생성할 개월 수
 * @param {Date} [baseDate=new Date()] - 기준 날짜
 * @returns {string[]} 'YYYY-MM' 배열
 */
export function buildRecentMonthOptions(count = 24, baseDate = new Date()) {
  const list = [];
  let y = baseDate.getFullYear();
  let m = baseDate.getMonth() + 1;
  for (let i = 0; i < count; i++) {
    list.push(`${y}-${String(m).padStart(2, '0')}`);
    m -= 1;
    if (m === 0) {
      m = 12;
      y -= 1;
    }
  }
  return list;
}

/**
 * 프리셋 ID와 기준 종료월로부터 시작월·종료월을 계산합니다.
 *
 * @param {string} presetId - '1m' | '3m' | '6m' | '1y' | 'ytd'
 * @param {string} baseEndMonth - 기준 종료월 (YYYY-MM)
 * @returns {{ startMonth: string, endMonth: string }}
 */
export function resolvePresetRange(presetId, baseEndMonth) {
  const endMonth = baseEndMonth || buildRecentMonthOptions(1)[0];
  if (presetId === 'ytd') {
    const year = endMonth.split('-')[0];
    return { startMonth: `${year}-01`, endMonth };
  }

  const preset = EXPENSE_PRESET_OPTIONS.find(
    (option) => option.id === presetId && typeof option.offset === 'number'
  );
  const startMonth = preset ? getPastMonth(endMonth, preset.offset) : endMonth;

  return { startMonth, endMonth };
}

/**
 * 시작월·종료월 조합이 어떤 프리셋에 해당하는지 판별합니다.
 *
 * @param {string} startMonth - 시작월 (YYYY-MM)
 * @param {string} endMonth - 종료월 (YYYY-MM)
 * @returns {string} 프리셋 ID 또는 'custom'
 */
export function detectActivePreset(startMonth, endMonth) {
  if (!startMonth || !endMonth) return 'custom';

  const matched = EXPENSE_PRESET_OPTIONS.find(
    (option) =>
      typeof option.offset === 'number' && startMonth === getPastMonth(endMonth, option.offset)
  );
  if (matched) return matched.id;

  const endYear = endMonth.split('-')[0];
  if (startMonth === `${endYear}-01`) return 'ytd';
  return 'custom';
}

/**
 * 직접 지정 기간에서 시작월이 종료월보다 미래인 경우 종료월을 시작월에 맞춰 보정합니다.
 *
 * @param {string} startMonth - 시작월 (YYYY-MM)
 * @param {string} endMonth - 종료월 (YYYY-MM)
 * @returns {{ startMonth: string, endMonth: string }}
 */
export function normalizeCustomRange(startMonth, endMonth) {
  let finalEnd = endMonth;
  if (startMonth && finalEnd && startMonth > finalEnd) {
    finalEnd = startMonth;
  }
  return { startMonth, endMonth: finalEnd };
}

/**
 * 지출 통계 API(`/api/expenses/stats`) 조회용 파라미터를 구성합니다.
 *
 * @param {Object} params
 * @param {string} [params.startMonth]
 * @param {string} [params.endMonth]
 * @param {string} [params.owner]
 * @returns {Object}
 */
export function buildExpenseStatsParams({ startMonth, endMonth, owner } = {}) {
  const params = {};
  if (startMonth) params.start_month = startMonth;
  if (endMonth) params.end_month = endMonth;
  if (owner && owner !== '전체') params.owner = owner;
  return params;
}

/**
 * 지출 거래 원장 API(`/api/expenses`) 조회용 파라미터를 구성합니다.
 *
 * @param {Object} params
 * @returns {Object}
 */
export function buildExpenseListParams({
  startMonth,
  endMonth,
  owner,
  categoryId,
  paymentMethodId,
  excludedFilter = 'all',
  searchKeyword = '',
  limit = EXPENSE_PAGE_SIZE,
  offset = 0,
} = {}) {
  const params = { limit, offset };
  if (startMonth) params.start_month = startMonth;
  if (endMonth) params.end_month = endMonth;
  if (owner && owner !== '전체') params.owner = owner;
  if (categoryId) params.category_id = categoryId;
  if (paymentMethodId) params.payment_method_id = Number(paymentMethodId);
  if (excludedFilter === 'included') params.is_excluded = false;
  if (excludedFilter === 'excluded') params.is_excluded = true;
  if (searchKeyword && searchKeyword.trim()) params.search = searchKeyword.trim();
  return params;
}
