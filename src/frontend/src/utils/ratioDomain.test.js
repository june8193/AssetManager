import { describe, it, expect } from 'vitest';
import {
  calculateRealtimeRebalancing,
  summarizeRebalancing,
  isRatioTotalValid,
  flattenRatioTargets,
  parseRatioInput,
  calculateAutoFillPercentage,
  getItemsAtLevel,
} from './ratioDomain';

const sampleHierarchy = [
  {
    category_name: '주식',
    current_value: 60000000,
    target_percentage: 70,
    children: [
      {
        category_name: '미국주식',
        current_value: 40000000,
        target_percentage: 60,
        children: [
          {
            name: '애플',
            ticker: 'AAPL',
            valuation_krw: 40000000,
            target_percentage: 100,
          },
        ],
      },
      {
        category_name: '국내주식',
        current_value: 20000000,
        target_percentage: 40,
        children: [],
      },
    ],
  },
  {
    category_name: '현금',
    current_value: 40000000,
    target_percentage: 30,
    children: [],
  },
];

describe('ratioDomain', () => {
  it('calculateRealtimeRebalancing은 3계층 목표 금액과 과부족 금액을 정확히 계산해야 한다', () => {
    const result = calculateRealtimeRebalancing(sampleHierarchy, 10000000);
    // 총 목표 자산 = 1억 + 1천만 = 1.1억
    expect(result[0].target_amt).toBe(77000000); // 1.1억 * 70%
    expect(result[0].diff_amt).toBe(17000000); // 7700만 - 6000만
    expect(result[0].children[0].target_amt).toBe(46200000); // 7700만 * 60%
    expect(result[0].children[0].diff_amt).toBe(6200000);
    expect(result[0].children[0].children[0].target_amt).toBe(46200000);
    expect(result[0].children[0].children[0].diff_amt).toBe(6200000);
    expect(result[1].target_amt).toBe(33000000);
    expect(result[1].diff_amt).toBe(-7000000);
  });

  it('summarizeRebalancing은 총 현재 자산과 최대 리밸런싱 규모를 산출해야 한다', () => {
    const rebalancing = calculateRealtimeRebalancing(sampleHierarchy, 0);
    expect(summarizeRebalancing(rebalancing)).toEqual({
      totalCurrentValue: 100000000,
      rebalanceAmount: 10000000,
    });
    expect(summarizeRebalancing([])).toEqual({
      totalCurrentValue: 0,
      rebalanceAmount: 0,
    });
  });

  it('isRatioTotalValid는 합계가 100%인지 부동소수점 오차 범위 내에서 검증해야 한다', () => {
    expect(isRatioTotalValid(100)).toBe(true);
    expect(isRatioTotalValid(100.0005)).toBe(true);
    expect(isRatioTotalValid(99.9)).toBe(false);
    expect(isRatioTotalValid(100.1)).toBe(false);
  });

  it('flattenRatioTargets는 3계층 트리를 저장용 평탄화 배열로 변환해야 한다', () => {
    const flat = flattenRatioTargets(sampleHierarchy);
    expect(flat).toEqual([
      { category_name: '주식', category_type: 'major', target_percentage: 70, parent_category: null },
      { category_name: '미국주식', category_type: 'sub', target_percentage: 60, parent_category: '주식' },
      { category_name: 'AAPL', category_type: 'stock', target_percentage: 100, parent_category: '미국주식' },
      { category_name: '국내주식', category_type: 'sub', target_percentage: 40, parent_category: '주식' },
      { category_name: '현금', category_type: 'major', target_percentage: 30, parent_category: null },
    ]);
  });

  it('parseRatioInput은 소수점 첫째 자리까지만 절사해 숫자로 변환해야 한다', () => {
    expect(parseRatioInput('33.37')).toBe(33.3);
    expect(parseRatioInput('50')).toBe(50);
    expect(parseRatioInput('')).toBe(0);
  });

  it('calculateAutoFillPercentage는 나머지 항목 합을 100에서 뺀 잔여 비중을 반환해야 한다', () => {
    const items = [
      { category_name: '주식', target_percentage: 65.4 },
      { category_name: '현금', target_percentage: 10 },
    ];
    expect(calculateAutoFillPercentage(items, '현금', 'root')).toBe(34.6);

    const stocks = [
      { ticker: 'AAPL', name: '애플', target_percentage: 120 },
      { ticker: 'MSFT', name: '마소', target_percentage: 10 },
    ];
    expect(calculateAutoFillPercentage(stocks, 'MSFT', 'sub')).toBe(0);
  });

  it('getItemsAtLevel은 현재 드릴다운 레벨에 해당하는 노드 배열을 반환해야 한다', () => {
    expect(getItemsAtLevel(sampleHierarchy, 'root')).toHaveLength(2);
    expect(getItemsAtLevel(sampleHierarchy, 'major', '주식')).toHaveLength(2);
    expect(getItemsAtLevel(sampleHierarchy, 'sub', '주식', '미국주식')).toHaveLength(1);
    expect(getItemsAtLevel(sampleHierarchy, 'sub', '없는대분류', '미국주식')).toEqual([]);
  });
});
