import React, { useEffect, useState, useCallback, useId } from 'react';
import {
  Activity,
  AlertCircle,
  Bell,
  BellOff,
  Clock,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import { marketService } from '../../services/marketService';
import { getApiErrorMessage } from '../../services/apiClient';
import { formatPercent } from '../../utils/formatters';

const DEFAULT_ERROR_MESSAGE = '동적 리밸런싱 신호를 불러오는데 실패했습니다.';
const RECOVERY_PROGRESS_PHASES = new Set(['RECOVERY_WATCH', 'RECOVERY_READY', 'FEAR_HOLD']);

const PHASE_STYLES = {
  NO_DATA: 'bg-slate-100 text-slate-600 border-slate-200',
  NORMAL: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  FEAR_WATCH: 'bg-amber-50 text-amber-800 border-amber-200',
  FEAR_CONFIRMED: 'bg-rose-50 text-rose-700 border-rose-200',
  FEAR_HOLD: 'bg-orange-50 text-orange-800 border-orange-200',
  RECOVERY_WATCH: 'bg-sky-50 text-sky-700 border-sky-200',
  RECOVERY_READY: 'bg-indigo-50 text-indigo-700 border-indigo-200',
};

const isValidNumber = (value) =>
  value !== null && value !== undefined && value !== '' && !Number.isNaN(Number(value));

const formatNumber = (value, digits = 2) => {
  if (!isValidNumber(value)) {
    return '-';
  }
  return Number(value).toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
};

const formatRatioPercent = (value) => {
  if (!isValidNumber(value)) {
    return '-';
  }
  const numeric = Number(value);
  return `${Number.isInteger(numeric) ? numeric : Number(numeric.toFixed(2))}%`;
};

const resolveProgress = (signal) => {
  const thresholds = signal.thresholds || {};
  const confirmDays = thresholds.confirm_days ?? 3;
  const recoveryConfirmDays = thresholds.recovery_confirm_days ?? 20;

  if (RECOVERY_PROGRESS_PHASES.has(signal.phase)) {
    return {
      label: '환원 안착 연속',
      current: signal.recovery_consecutive_days ?? 0,
      target: recoveryConfirmDays,
    };
  }

  const activeStage = signal.raw_stage > 0 ? signal.raw_stage : signal.confirmed_stage;
  const stageDays =
    activeStage > 0 ? Number(signal.consecutive_days?.[String(activeStage)] ?? 0) : 0;

  return {
    label: activeStage > 0 ? `공포 ${activeStage}단계 연속` : '연속 유지',
    current: stageDays,
    target: confirmDays,
  };
};

/**
 * 시장 분석 페이지 상단에 표시되는 동적 리밸런싱 신호 상태 카드 컴포넌트입니다.
 */
export default function RebalancingSignalCard() {
  const [signal, setSignal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const tableTitleId = useId();

  const loadSignalIntoState = useCallback((isActive) => {
    return marketService
      .getRebalancingSignal()
      .then((data) => {
        if (!isActive()) return;
        setSignal(data);
        setError(null);
      })
      .catch((err) => {
        if (!isActive()) return;
        setSignal(null);
        setError(getApiErrorMessage(err, DEFAULT_ERROR_MESSAGE));
      })
      .finally(() => {
        if (!isActive()) return;
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    let active = true;
    loadSignalIntoState(() => active);
    return () => {
      active = false;
    };
  }, [loadSignalIntoState]);

  const handleRetry = useCallback(() => {
    setLoading(true);
    setError(null);
    loadSignalIntoState(() => true);
  }, [loadSignalIntoState]);

  const progress = signal ? resolveProgress(signal) : null;
  const phaseBadgeClass = signal
    ? PHASE_STYLES[signal.phase] || PHASE_STYLES.NO_DATA
    : PHASE_STYLES.NO_DATA;
  const thresholds = signal?.thresholds || null;
  const stages = Array.isArray(thresholds?.stages) ? thresholds.stages : [];
  const hasPortfolioRatio = isValidNumber(signal?.portfolio_stock_ratio);

  return (
    <article
      data-testid="rebalancing-signal-card"
      aria-busy={loading}
      className="mb-6 bg-white rounded-2xl border border-slate-200/80 shadow-sm p-5"
    >
      <header className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="p-2 rounded-xl bg-slate-100 text-slate-700">
            <Activity size={18} />
          </div>
          <h2 className="text-base font-bold text-slate-800">동적 리밸런싱 신호</h2>
          {signal && !loading && !error && (
            <span
              data-testid="signal-phase-badge"
              className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-semibold border ${phaseBadgeClass}`}
            >
              {signal.phase_label}
            </span>
          )}
        </div>

        {signal && !loading && !error && (
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 tabular-nums">
            {thresholds && (
              <>
                <span
                  data-testid="signal-alert-enabled-badge"
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full font-semibold border ${
                    thresholds.enabled
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : 'bg-slate-100 text-slate-600 border-slate-200'
                  }`}
                >
                  {thresholds.enabled ? <Bell size={12} /> : <BellOff size={12} />}
                  {thresholds.enabled ? '알림 ON' : '알림 OFF'}
                </span>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-50 text-slate-600 border border-slate-200/80">
                  <Clock size={12} />
                  화~토 {thresholds.check_time} KST
                </span>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-50 text-slate-600 border border-slate-200/80">
                  {thresholds.confirm_days}거래일 확정
                </span>
              </>
            )}
            <span className="pl-1">
              기준일:{' '}
              <span className="font-semibold text-slate-700">
                {signal.latest_market_date ?? '-'}
              </span>
            </span>
          </div>
        )}
      </header>

      {loading && (
        <div className="py-6 flex items-center justify-center gap-2.5 text-sm text-slate-500">
          <RefreshCw size={16} className="animate-spin text-slate-400" />
          <span>신호 상태를 불러오는 중...</span>
        </div>
      )}

      {!loading && error && (
        <div
          data-testid="signal-error-state"
          className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50/70 px-4 py-3 text-sm text-rose-800"
        >
          <div className="flex items-center gap-2">
            <AlertCircle size={16} className="text-rose-500 shrink-0" />
            <span>{error}</span>
          </div>
          <button
            type="button"
            onClick={handleRetry}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-rose-200 text-xs font-semibold text-rose-700 hover:bg-rose-100 transition-colors cursor-pointer"
          >
            <RefreshCw size={12} />
            다시 시도
          </button>
        </div>
      )}

      {!loading && !error && signal && (
        <div className="mt-4 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="p-3 rounded-xl bg-slate-50/70 border border-slate-200/60">
              <p className="text-xs font-medium text-slate-500">S&amp;P 500 종가</p>
              <p className="mt-1 text-lg font-bold text-slate-900 tabular-nums">
                {formatNumber(signal.sp500_close)}
              </p>
              <p className="mt-0.5 text-xs text-slate-500 tabular-nums">
                ATH{' '}
                <span className="font-semibold text-slate-700">
                  {formatNumber(signal.sp500_ath)}
                </span>
              </p>
            </div>

            <div className="p-3 rounded-xl bg-slate-50/70 border border-slate-200/60">
              <p className="text-xs font-medium text-slate-500">ATH 대비 MDD</p>
              <p className="mt-1 text-lg font-bold text-rose-600 tabular-nums">
                {formatPercent(signal.mdd_pct, { showSign: false })}
              </p>
            </div>

            <div className="p-3 rounded-xl bg-slate-50/70 border border-slate-200/60">
              <p className="text-xs font-medium text-slate-500">현재 VIX</p>
              <p className="mt-1 text-lg font-bold text-purple-700 tabular-nums">
                {formatNumber(signal.vix)}
              </p>
              <p className="mt-0.5 text-xs text-slate-500 tabular-nums">
                최근 {signal.vix_lookback_days}거래일 최고{' '}
                <span className="font-semibold text-slate-700">
                  {formatNumber(signal.recent_max_vix)}
                </span>
              </p>
            </div>

            <div className="p-3 rounded-xl bg-slate-50/70 border border-slate-200/60">
              <p className="text-xs font-medium text-slate-500">{progress.label}</p>
              <p
                data-testid="signal-progress-value"
                className="mt-1 text-lg font-bold text-slate-900 tabular-nums"
              >
                {progress.current} / {progress.target}거래일
              </p>
            </div>

            <div className="p-3 rounded-xl bg-slate-50/70 border border-slate-200/60">
              <p className="text-xs font-medium text-slate-500">포트폴리오 참고 주식 비중</p>
              <p
                data-testid="signal-portfolio-ratio"
                className="mt-1 text-lg font-bold text-slate-900 tabular-nums"
              >
                {formatPercent(signal.portfolio_stock_ratio, { showSign: false })}
              </p>
              <p className="mt-0.5 text-xs text-slate-500 tabular-nums">
                목표 {formatRatioPercent(signal.target_stock_ratio)} ·{' '}
                {hasPortfolioRatio ? '참고용' : '조회 불가'}
              </p>
            </div>
          </div>

          {thresholds && (
            <div className="space-y-2.5 pt-3 border-t border-slate-100">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 id={tableTitleId} className="text-xs font-bold text-slate-700">
                  적용 기준표 (공포 1~3단계 · 7:3 환원)
                </h3>
                <p className="text-[11px] text-slate-500 tabular-nums">
                  VIX 룩백 {thresholds.vix_lookback_days}거래일 · 미확정 쿨다운{' '}
                  {thresholds.initial_alert_cooldown_days}거래일
                </p>
              </div>

              <div
                tabIndex={0}
                role="region"
                aria-labelledby={tableTitleId}
                className="overflow-x-auto rounded-xl border border-slate-200/80"
              >
                <table className="w-full text-xs text-left border-collapse">
                  <caption className="sr-only">공포 1~3단계 기준표</caption>
                  <thead className="bg-slate-50 text-slate-600 font-semibold border-b border-slate-200/80">
                    <tr>
                      <th scope="col" className="px-3 py-2 whitespace-nowrap">단계</th>
                      <th scope="col" className="px-3 py-2 whitespace-nowrap">명칭</th>
                      <th scope="col" className="px-3 py-2 whitespace-nowrap">MDD 기준</th>
                      <th scope="col" className="px-3 py-2 whitespace-nowrap">VIX 기준 (당일/룩백)</th>
                      <th scope="col" className="px-3 py-2 whitespace-nowrap">목표 주식 비중</th>
                      <th scope="col" className="px-3 py-2 whitespace-nowrap">현재 연속</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {stages.map((stage) => {
                      const stageDays = Number(signal.consecutive_days?.[String(stage.stage)] ?? 0);
                      const isConfirmed = signal.confirmed_stage === stage.stage;
                      const isRawActive = signal.raw_stage === stage.stage && !isConfirmed;
                      const rowClass = isConfirmed
                        ? 'bg-rose-50/50'
                        : isRawActive
                          ? 'bg-amber-50/50'
                          : 'bg-white';
                      const rowTag = isConfirmed ? '확정' : isRawActive ? '관찰' : null;

                      return (
                        <tr key={stage.stage} className={rowClass}>
                          <th
                            scope="row"
                            className="px-3 py-2 font-semibold text-slate-800 whitespace-nowrap tabular-nums"
                          >
                            {stage.stage}단계
                            {rowTag && (
                              <span
                                className={`ml-1.5 inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold border ${
                                  isConfirmed
                                    ? 'bg-rose-100 text-rose-700 border-rose-200'
                                    : 'bg-amber-100 text-amber-800 border-amber-200'
                                }`}
                              >
                                {rowTag}
                              </span>
                            )}
                          </th>
                          <td className="px-3 py-2 text-slate-700 whitespace-nowrap">{stage.name}</td>
                          <td className="px-3 py-2 text-slate-700 whitespace-nowrap tabular-nums">
                            ≤ {Number(stage.mdd_threshold).toFixed(1)}%
                          </td>
                          <td className="px-3 py-2 text-slate-700 whitespace-nowrap tabular-nums">
                            ≥ {Number(stage.vix_threshold).toFixed(1)}
                          </td>
                          <td className="px-3 py-2 font-semibold text-slate-800 whitespace-nowrap tabular-nums">
                            {formatRatioPercent(stage.target_stock_ratio)}
                          </td>
                          <td className="px-3 py-2 text-slate-700 whitespace-nowrap tabular-nums">
                            {stageDays} / {thresholds.confirm_days}거래일
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div
                data-testid="signal-recovery-criteria"
                className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200/70 text-xs text-slate-700"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 font-semibold text-slate-800">
                    <ShieldCheck size={14} className="text-sky-600" />
                    7:3 환원 기준
                  </span>
                  <span className="tabular-nums text-slate-600">
                    MDD &gt; {Number(thresholds.recovery_mdd_threshold).toFixed(1)}% &amp; VIX &lt;{' '}
                    {Number(thresholds.recovery_vix_threshold).toFixed(1)} · 연속{' '}
                    {thresholds.recovery_confirm_days}거래일 안착 시 목표 70%
                  </span>
                </div>
                <span className="font-semibold text-slate-800 tabular-nums">
                  안착 {signal.recovery_consecutive_days ?? 0} / {thresholds.recovery_confirm_days}거래일
                </span>
              </div>
            </div>
          )}
        </div>
      )}
    </article>
  );
}
