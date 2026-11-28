import React, { useMemo } from 'react';
import { Calendar } from 'lucide-react';
import {
  EXPENSE_PRESET_OPTIONS,
  getPastMonth,
  buildRecentMonthOptions,
  resolvePresetRange,
  detectActivePreset,
  normalizeCustomRange,
} from '../utils/expenseDomain';

export { getPastMonth };

/**
 * 지출 기간 선택 공통 컴포넌트입니다.
 * 5종 프리셋(당월, 3개월, 6개월, 1년, 올해 누적)과 시작월~종료월 직접 선택 콤보박스를 지원합니다.
 *
 * @param {Object} props
 * @param {string} props.startMonth - 조회 시작년월 (YYYY-MM)
 * @param {string} props.endMonth - 조회 종료년월 (YYYY-MM)
 * @param {Function} props.onChange - 기간 변경 콜백 ({ startMonth, endMonth, preset })
 * @param {Array<string>} [props.monthOptions] - 선택 가능한 년월 옵션 배열
 * @param {string} [props.className] - 추가 스타일 클래스
 */
export default function ExpensePeriodSelector({
  startMonth,
  endMonth,
  onChange,
  monthOptions = [],
  className = '',
}) {
  // 현재 선택된 상태가 어떤 프리셋에 해당하는지 계산
  const activePreset = useMemo(() => detectActivePreset(startMonth, endMonth), [startMonth, endMonth]);

  // 프리셋 클릭 핸들러
  const handlePresetClick = (presetId) => {
    const baseEnd = endMonth || monthOptions[0] || buildRecentMonthOptions(1)[0];
    const { startMonth: newStart, endMonth: newEnd } = resolvePresetRange(presetId, baseEnd);

    onChange({
      startMonth: newStart,
      endMonth: newEnd,
      preset: presetId,
    });
  };

  // 시작월 드롭다운 변경 핸들러
  const handleStartMonthChange = (e) => {
    const { startMonth: nextStart, endMonth: nextEnd } = normalizeCustomRange(e.target.value, endMonth);
    onChange({
      startMonth: nextStart,
      endMonth: nextEnd,
      preset: 'custom',
    });
  };

  // 종료월 드롭다운 변경 핸들러
  const handleEndMonthChange = (e) => {
    const val = e.target.value;
    const nextStart = startMonth && val < startMonth ? val : startMonth;
    onChange({
      startMonth: nextStart,
      endMonth: val,
      preset: 'custom',
    });
  };

  // 월 옵션이 없는 경우 기본 24개월 생성
  const options = useMemo(() => {
    if (monthOptions && monthOptions.length > 0) {
      return monthOptions;
    }
    return buildRecentMonthOptions(24);
  }, [monthOptions]);

  return (
    <div
      className={`flex flex-wrap items-center gap-2.5 bg-slate-50 border border-slate-200 p-1.5 rounded-xl ${className}`}
      data-testid="expense-period-selector"
    >
      {/* 1. 프리셋 버튼 그룹 */}
      <div className="inline-flex rounded-lg bg-white border border-slate-200/80 p-0.5 shadow-xs">
        {EXPENSE_PRESET_OPTIONS.map((preset) => {
          const isActive = activePreset === preset.id;
          return (
            <button
              key={preset.id}
              type="button"
              onClick={() => handlePresetClick(preset.id)}
              className={`px-3 py-1.5 rounded-md text-xs font-semibold transition-all ${
                isActive
                  ? 'bg-blue-600 text-white shadow-xs'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
              }`}
            >
              {preset.label}
            </button>
          );
        })}
      </div>

      <div className="h-5 w-px bg-slate-200 hidden sm:block" />

      {/* 2. 시작월 ~ 종료월 직접 선택 드롭다운 */}
      <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
        <Calendar size={15} className="text-slate-400 flex-shrink-0" />
        <select
          value={startMonth}
          onChange={handleStartMonthChange}
          aria-label="시작년월 선택"
          className="text-xs font-semibold text-slate-800 bg-white border border-slate-200 rounded-lg px-2 py-1 focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          {options.map((ym) => (
            <option key={`start-${ym}`} value={ym}>
              {ym}
            </option>
          ))}
        </select>
        <span className="text-slate-400">~</span>
        <select
          value={endMonth}
          onChange={handleEndMonthChange}
          aria-label="종료년월 선택"
          className="text-xs font-semibold text-slate-800 bg-white border border-slate-200 rounded-lg px-2 py-1 focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          {options.map((ym) => (
            <option key={`end-${ym}`} value={ym}>
              {ym}
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
