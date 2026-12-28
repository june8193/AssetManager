import React, { useId } from 'react';
import { Bell } from 'lucide-react';

/**
 * 동적 리밸런싱 신호 알림([rebalancing_alert]) 설정 편집 섹션 컴포넌트입니다.
 *
 * @param {Object} props
 * @param {Object} props.value - rebalancing_alert 폼 상태 객체
 * @param {Function} props.onChange - 전체 rebalancing_alert 상태 변경 콜백
 */
const RebalancingAlertSettingsSection = ({ value, onChange }) => {
  const idPrefix = useId();
  const enabledId = `${idPrefix}-enabled`;
  const checkTimeId = `${idPrefix}-check-time`;
  const vixLookbackId = `${idPrefix}-vix-lookback`;
  const confirmDaysId = `${idPrefix}-confirm-days`;
  const cooldownId = `${idPrefix}-cooldown`;
  const recoveryMddId = `${idPrefix}-recovery-mdd`;
  const recoveryVixId = `${idPrefix}-recovery-vix`;
  const recoveryDaysId = `${idPrefix}-recovery-days`;

  const updateField = (field, fieldValue) => {
    onChange({
      ...value,
      [field]: fieldValue,
    });
  };

  const updateStageField = (index, field, fieldValue) => {
    const nextStages = value.stages.map((stage, i) =>
      i === index ? { ...stage, [field]: fieldValue } : stage
    );
    onChange({
      ...value,
      stages: nextStages,
    });
  };

  const inputClassName =
    'w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:outline-none';
  const numericInputClassName = `${inputClassName} tabular-nums`;
  const tableInputClassName =
    'w-full px-2.5 py-1.5 text-sm border border-slate-300 rounded-md focus:ring-2 focus:ring-indigo-500 focus:outline-none';
  const tableNumericInputClassName = `${tableInputClassName} tabular-nums`;

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
        <div className="flex items-center gap-2">
          <Bell className="w-5 h-5 text-indigo-600" />
          <h2 className="text-base font-semibold text-slate-800">
            동적 리밸런싱 신호 알림 ([rebalancing_alert])
          </h2>
        </div>
        <label
          htmlFor={enabledId}
          className="flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer"
        >
          <input
            id={enabledId}
            type="checkbox"
            checked={Boolean(value.enabled)}
            onChange={(e) => updateField('enabled', e.target.checked)}
            className="w-4 h-4 accent-indigo-600 rounded border-slate-300 focus:ring-2 focus:ring-indigo-500"
          />
          알림 활성화
        </label>
      </div>

      {/* 스케줄 및 판정 기간 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div>
          <label
            htmlFor={checkTimeId}
            className="block text-xs font-semibold text-slate-600 mb-1"
          >
            검사 시각 (KST, HH:MM) <span className="text-rose-500">*</span>
          </label>
          <input
            id={checkTimeId}
            type="text"
            value={value.check_time}
            onChange={(e) => updateField('check_time', e.target.value)}
            placeholder="07:30"
            inputMode="numeric"
            spellCheck={false}
            className={`${numericInputClassName} font-mono`}
          />
        </div>
        <div>
          <label
            htmlFor={vixLookbackId}
            className="block text-xs font-semibold text-slate-600 mb-1"
          >
            VIX 룩백 일수 (거래일) <span className="text-rose-500">*</span>
          </label>
          <input
            id={vixLookbackId}
            type="number"
            min="1"
            step="1"
            value={value.vix_lookback_days}
            onChange={(e) => updateField('vix_lookback_days', e.target.value)}
            className={numericInputClassName}
          />
        </div>
        <div>
          <label
            htmlFor={confirmDaysId}
            className="block text-xs font-semibold text-slate-600 mb-1"
          >
            확정 거래일수 <span className="text-rose-500">*</span>
          </label>
          <input
            id={confirmDaysId}
            type="number"
            min="1"
            step="1"
            value={value.confirm_days}
            onChange={(e) => updateField('confirm_days', e.target.value)}
            className={numericInputClassName}
          />
        </div>
        <div>
          <label
            htmlFor={cooldownId}
            className="block text-xs font-semibold text-slate-600 mb-1"
          >
            미확정 쿨다운 (거래일) <span className="text-rose-500">*</span>
          </label>
          <input
            id={cooldownId}
            type="number"
            min="1"
            step="1"
            value={value.initial_alert_cooldown_days}
            onChange={(e) => updateField('initial_alert_cooldown_days', e.target.value)}
            className={numericInputClassName}
          />
        </div>
      </div>

      {/* 7:3 환원 개시 기준 */}
      <div className="pt-4 border-t border-slate-100 space-y-3">
        <h3 className="text-xs font-semibold text-slate-700">7:3 환원 개시 기준</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label
              htmlFor={recoveryMddId}
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              환원 MDD 기준 (%, 초과 &gt;) <span className="text-rose-500">*</span>
            </label>
            <input
              id={recoveryMddId}
              type="number"
              step="0.5"
              value={value.recovery_mdd_threshold}
              onChange={(e) => updateField('recovery_mdd_threshold', e.target.value)}
              className={numericInputClassName}
            />
          </div>
          <div>
            <label
              htmlFor={recoveryVixId}
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              환원 VIX 기준 (미만 &lt;) <span className="text-rose-500">*</span>
            </label>
            <input
              id={recoveryVixId}
              type="number"
              step="0.5"
              value={value.recovery_vix_threshold}
              onChange={(e) => updateField('recovery_vix_threshold', e.target.value)}
              className={numericInputClassName}
            />
          </div>
          <div>
            <label
              htmlFor={recoveryDaysId}
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              환원 안착 일수 (거래일) <span className="text-rose-500">*</span>
            </label>
            <input
              id={recoveryDaysId}
              type="number"
              min="1"
              step="1"
              value={value.recovery_confirm_days}
              onChange={(e) => updateField('recovery_confirm_days', e.target.value)}
              className={numericInputClassName}
            />
          </div>
        </div>
      </div>

      {/* 공포 1~3단계 기준표 */}
      <div className="pt-4 border-t border-slate-100 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-slate-700">공포 1~3단계 기준표</h3>
          <span className="text-xs text-slate-500">
            MDD 내림차순, VIX·목표 주식 비중 오름차순(0~100%)을 유지해야 합니다.
          </span>
        </div>

        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 text-xs font-semibold text-slate-600 border-b border-slate-200">
              <tr>
                <th className="px-3 py-2.5 w-20">단계</th>
                <th className="px-3 py-2.5 min-w-32">명칭</th>
                <th className="px-3 py-2.5 min-w-32">MDD 기준 (≤ %)</th>
                <th className="px-3 py-2.5 min-w-32">VIX 기준 (≥)</th>
                <th className="px-3 py-2.5 min-w-36">목표 주식 비중 (%)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {value.stages.map((stage, idx) => (
                <tr key={stage.stage} className="bg-white">
                  <td className="px-3 py-2.5 font-semibold text-slate-700 tabular-nums">
                    {stage.stage}단계
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="text"
                      aria-label={`${stage.stage}단계 명칭`}
                      value={stage.name}
                      onChange={(e) => updateStageField(idx, 'name', e.target.value)}
                      className={tableInputClassName}
                    />
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="number"
                      step="0.5"
                      aria-label={`${stage.stage}단계 MDD 기준`}
                      value={stage.mdd_threshold}
                      onChange={(e) => updateStageField(idx, 'mdd_threshold', e.target.value)}
                      className={tableNumericInputClassName}
                    />
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="number"
                      step="0.5"
                      aria-label={`${stage.stage}단계 VIX 기준`}
                      value={stage.vix_threshold}
                      onChange={(e) => updateStageField(idx, 'vix_threshold', e.target.value)}
                      className={tableNumericInputClassName}
                    />
                  </td>
                  <td className="px-3 py-2">
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="0.5"
                      aria-label={`${stage.stage}단계 목표 주식 비중`}
                      value={stage.target_stock_ratio}
                      onChange={(e) =>
                        updateStageField(idx, 'target_stock_ratio', e.target.value)
                      }
                      className={tableNumericInputClassName}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default RebalancingAlertSettingsSection;
