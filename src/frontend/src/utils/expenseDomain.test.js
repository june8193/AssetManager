import { describe, it, expect } from 'vitest';
import {
  EXPENSE_OWNER_OPTIONS,
  EXPENSE_PAGE_SIZE,
  EXPENSE_PRESET_OPTIONS,
  getPastMonth,
  buildRecentMonthOptions,
  resolvePresetRange,
  detectActivePreset,
  normalizeCustomRange,
  buildExpenseStatsParams,
  buildExpenseListParams,
} from './expenseDomain';

describe('expenseDomain', () => {
  it('소유주 옵션, 페이지 크기, 프리셋 상수를 일관되게 노출해야 한다', () => {
    expect(EXPENSE_OWNER_OPTIONS).toEqual(['전체', '장준', '성은']);
    expect(EXPENSE_PAGE_SIZE).toBe(100);
    expect(EXPENSE_PRESET_OPTIONS.map((p) => p.id)).toEqual(['1m', '3m', '6m', '1y', 'ytd']);
  });

  it('getPastMonth는 연도 경계를 넘어 과거 년월을 정확히 계산해야 한다', () => {
    expect(getPastMonth('2026-08', 2)).toBe('2026-06');
    expect(getPastMonth('2026-02', 2)).toBe('2025-12');
    expect(getPastMonth('2026-01', 11)).toBe('2025-02');
    expect(getPastMonth('', 2)).toBe('');
  });

  it('buildRecentMonthOptions는 기준일로부터 최근 24개월을 최신순으로 생성해야 한다', () => {
    const baseDate = new Date(2026, 7, 15); // 2026-08-15
    const options = buildRecentMonthOptions(24, baseDate);
    expect(options).toHaveLength(24);
    expect(options[0]).toBe('2026-08');
    expect(options[7]).toBe('2026-01');
    expect(options[8]).toBe('2025-12');
    expect(options[23]).toBe('2024-09');
  });

  it('resolvePresetRange는 각 프리셋에 맞는 시작월과 종료월을 반환해야 한다', () => {
    expect(resolvePresetRange('1m', '2026-08')).toEqual({ startMonth: '2026-08', endMonth: '2026-08' });
    expect(resolvePresetRange('3m', '2026-08')).toEqual({ startMonth: '2026-06', endMonth: '2026-08' });
    expect(resolvePresetRange('6m', '2026-08')).toEqual({ startMonth: '2026-03', endMonth: '2026-08' });
    expect(resolvePresetRange('1y', '2026-08')).toEqual({ startMonth: '2025-09', endMonth: '2026-08' });
    expect(resolvePresetRange('ytd', '2026-08')).toEqual({ startMonth: '2026-01', endMonth: '2026-08' });
  });

  it('detectActivePreset은 시작월·종료월 조합으로 활성 프리셋을 판별해야 한다', () => {
    expect(detectActivePreset('2026-08', '2026-08')).toBe('1m');
    expect(detectActivePreset('2026-06', '2026-08')).toBe('3m');
    expect(detectActivePreset('2026-03', '2026-08')).toBe('6m');
    expect(detectActivePreset('2025-09', '2026-08')).toBe('1y');
    expect(detectActivePreset('2026-01', '2026-08')).toBe('ytd');
    expect(detectActivePreset('2026-04', '2026-08')).toBe('custom');
    expect(detectActivePreset('', '2026-08')).toBe('custom');
  });

  it('normalizeCustomRange는 시작월이 종료월보다 미래면 종료월을 시작월에 맞춰 보정해야 한다', () => {
    expect(normalizeCustomRange('2026-09', '2026-06')).toEqual({
      startMonth: '2026-09',
      endMonth: '2026-09',
    });
    expect(normalizeCustomRange('2026-05', '2026-08')).toEqual({
      startMonth: '2026-05',
      endMonth: '2026-08',
    });
  });

  it('buildExpenseStatsParams와 buildExpenseListParams는 필터 조건을 API 파라미터로 정규화해야 한다', () => {
    expect(
      buildExpenseStatsParams({
        startMonth: '2026-06',
        endMonth: '2026-08',
        owner: '전체',
      })
    ).toEqual({
      start_month: '2026-06',
      end_month: '2026-08',
    });

    expect(
      buildExpenseListParams({
        startMonth: '2026-08',
        endMonth: '2026-08',
        owner: '장준',
        categoryId: '1',
        paymentMethodId: '3',
        excludedFilter: 'included',
        searchKeyword: '  스타벅스  ',
        limit: 100,
        offset: 0,
      })
    ).toEqual({
      limit: 100,
      offset: 0,
      start_month: '2026-08',
      end_month: '2026-08',
      owner: '장준',
      category_id: '1',
      payment_method_id: 3,
      is_excluded: false,
      search: '스타벅스',
    });

    expect(
      buildExpenseListParams({
        excludedFilter: 'excluded',
        offset: 100,
      })
    ).toEqual({
      limit: 100,
      offset: 100,
      is_excluded: true,
    });
  });
});
