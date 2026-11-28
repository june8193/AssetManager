/**
 * 3계층 자산 비중·리밸런싱 공유 도메인 모듈
 *
 * 데스크톱(RatioCheckPage)과 모바일(MobileRatiosPage)에서 공통으로 사용하는
 * 3계층(대분류 → 중분류 → 종목) 실시간 리밸런싱 계산, 리밸런싱 규모 요약,
 * 100% 합계 검증, 저장용 평탄화, 잔여 비중 자동 채우기 연산을 단일 원천으로 캡슐화합니다.
 */

export const RATIO_TOTAL_TOLERANCE = 0.001;

/**
 * 3계층 비중 트리 및 추가 투자금을 바탕으로 목표 금액과 과부족(diff_amt)을 계산합니다.
 *
 * @param {Array} hierarchy - 대분류/중분류/종목 3계층 트리 배열
 * @param {number} [additionalCash=0] - 추가 투자(또는 인출) 금액
 * @returns {Array} 목표 금액과 과부족이 반영된 3계층 트리 배열
 */
export function calculateRealtimeRebalancing(hierarchy, additionalCash = 0) {
  if (!hierarchy || hierarchy.length === 0) return [];

  const totalCurrentValue = hierarchy.reduce((sum, major) => sum + (major.current_value || 0), 0);
  const totalTargetValue = totalCurrentValue + additionalCash;

  return hierarchy.map((major) => {
    const majorTargetAmt = totalTargetValue * ((major.target_percentage || 0) / 100);
    const majorDiffAmt = majorTargetAmt - (major.current_value || 0);

    return {
      ...major,
      target_amt: majorTargetAmt,
      diff_amt: majorDiffAmt,
      children: (major.children || []).map((sub) => {
        const subTargetAmt = majorTargetAmt * ((sub.target_percentage || 0) / 100);
        const subDiffAmt = subTargetAmt - (sub.current_value || 0);

        return {
          ...sub,
          target_amt: subTargetAmt,
          diff_amt: subDiffAmt,
          children: (sub.children || []).map((stock) => {
            const stockTargetAmt = subTargetAmt * ((stock.target_percentage || 0) / 100);
            const stockDiffAmt = stockTargetAmt - (stock.valuation_krw || 0);

            return {
              ...stock,
              target_amt: stockTargetAmt,
              diff_amt: stockDiffAmt,
            };
          }),
        };
      }),
    };
  });
}

/**
 * 계산된 리밸런싱 결과에서 현재 총 자산과 최대 리밸런싱 규모를 산출합니다.
 *
 * @param {Array} rebalancingResult - calculateRealtimeRebalancing 반환 배열
 * @returns {{ totalCurrentValue: number, rebalanceAmount: number }}
 */
export function summarizeRebalancing(rebalancingResult) {
  if (!rebalancingResult || rebalancingResult.length === 0) {
    return { totalCurrentValue: 0, rebalanceAmount: 0 };
  }

  const totalCurrentValue = rebalancingResult.reduce(
    (sum, item) => sum + (item.current_value || 0),
    0
  );

  let needBuy = 0;
  let overSold = 0;
  rebalancingResult.forEach((major) => {
    if (major.diff_amt > 0) needBuy += major.diff_amt;
    else if (major.diff_amt < 0) overSold += Math.abs(major.diff_amt);
  });

  return {
    totalCurrentValue,
    rebalanceAmount: Math.max(needBuy, overSold),
  };
}

/**
 * 목표 비중 합계가 100%(허용 오차 0.001% 이내)인지 검증합니다.
 *
 * @param {number} totalPercentage
 * @returns {boolean}
 */
export function isRatioTotalValid(totalPercentage) {
  return Math.abs(Number(totalPercentage || 0) - 100) <= RATIO_TOTAL_TOLERANCE;
}

/**
 * 3계층 목표 비중 트리를 백엔드 저장 API용 평탄화 배열로 변환합니다.
 *
 * @param {Array} hierarchy
 * @returns {Array<{ category_name: string, category_type: string, target_percentage: number, parent_category: string|null }>}
 */
export function flattenRatioTargets(hierarchy) {
  if (!hierarchy || hierarchy.length === 0) return [];
  const flatTargets = [];

  hierarchy.forEach((major) => {
    flatTargets.push({
      category_name: major.category_name,
      category_type: 'major',
      target_percentage: major.target_percentage,
      parent_category: null,
    });

    (major.children || []).forEach((sub) => {
      flatTargets.push({
        category_name: sub.category_name,
        category_type: 'sub',
        target_percentage: sub.target_percentage,
        parent_category: major.category_name,
      });

      (sub.children || []).forEach((stock) => {
        flatTargets.push({
          category_name: stock.ticker,
          category_type: 'stock',
          target_percentage: stock.target_percentage,
          parent_category: sub.category_name,
        });
      });
    });
  });

  return flatTargets;
}

/**
 * 목표 비중 입력값을 소수점 첫째 자리까지만 절사하여 숫자로 변환합니다.
 *
 * @param {string|number} value
 * @returns {number}
 */
export function parseRatioInput(value) {
  let valStr = (value ?? '').toString();
  const dotIdx = valStr.indexOf('.');
  if (dotIdx !== -1 && valStr.length - dotIdx - 1 > 1) {
    valStr = valStr.substring(0, dotIdx + 2);
  }
  return parseFloat(valStr) || 0;
}

/**
 * 현재 드릴다운 레벨('root' | 'major' | 'sub')에 해당하는 노드 목록을 반환합니다.
 *
 * @param {Array} hierarchy
 * @param {'root'|'major'|'sub'} level
 * @param {string|null} [selectedMajorName]
 * @param {string|null} [selectedSubName]
 * @returns {Array}
 */
export function getItemsAtLevel(hierarchy, level, selectedMajorName = null, selectedSubName = null) {
  if (!hierarchy || hierarchy.length === 0) return [];
  if (level === 'root') return hierarchy;

  const majorNode = hierarchy.find((m) => m.category_name === selectedMajorName);
  if (!majorNode) return [];
  if (level === 'major') return majorNode.children || [];

  if (level === 'sub') {
    const subNode = (majorNode.children || []).find((s) => s.category_name === selectedSubName);
    return subNode ? subNode.children || [] : [];
  }

  return [];
}

/**
 * 현재 레벨의 나머지 항목 합계를 100에서 뺀 잔여 비중(소수점 첫째 자리 반올림, 최소 0)을 계산합니다.
 *
 * @param {Array} items - 현재 레벨의 항목 배열
 * @param {string} targetName - 자동 채우기 대상 항목 식별자
 * @param {'root'|'major'|'sub'} level - 현재 드릴다운 레벨
 * @returns {number}
 */
export function calculateAutoFillPercentage(items, targetName, level) {
  const otherSum = (items || []).reduce((sum, item) => {
    const itemName = level === 'sub' ? item.ticker || item.name : item.category_name;
    if (itemName === targetName) return sum;
    return sum + (item.target_percentage || 0);
  }, 0);

  return Math.round(Math.max(0, 100 - otherSum) * 10) / 10;
}
