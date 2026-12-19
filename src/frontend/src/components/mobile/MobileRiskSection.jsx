import { useState, useEffect, useMemo, useCallback, forwardRef, useImperativeHandle } from 'react';
import { RefreshCw, Flame, Shield } from 'lucide-react';
import { useMasking } from '../../contexts/MaskingContext';
import { MobileErrorCard } from './MobileStatusFeedback';
import MobileRiskChartsCard from './MobileRiskChartsCard';
import { RiskMetricSheetTrigger, RiskMetricBottomSheet } from '../Risk/RiskMetricInfo';
import {
  RISK_PERIODS,
  RISK_SORT_OPTIONS,
  ACCEL_BUFFER_SORT_OPTIONS,
  formatAccelBufferChipMetrics,
  getVolatilityStatusBadge,
  computeGaugeMax,
  toGaugePercent,
  computeSp500Ratio,
  buildBenchmarkSpectrumItems,
  classifyAccelAssets,
  classifyBufferAssets,
  sortRiskAssets,
  fetchRiskVolatility,
} from '../../utils/riskDomain';

/**
 * 모바일 리스크 관리(포트폴리오 내재 변동성 진단) 섹션 컴포넌트입니다. (Read-Only)
 *
 * @param {object} props - 컴포넌트 속성
 * @param {React.Ref} ref - 외부 새로고침 제어 ref (`refresh()` 노출)
 */
const MobileRiskSection = forwardRef(function MobileRiskSection(_, ref) {
  const { maskValue } = useMasking();
  const [selectedPeriod, setSelectedPeriod] = useState('1Y');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [sortKey, setSortKey] = useState('volatility_share');
  const [accelBufferSortBy, setAccelBufferSortBy] = useState('share');
  const [activeMetricKey, setActiveMetricKey] = useState(null);

  const fetchVolatility = useCallback(async (period, { throwOnError = false } = {}) => {
    setLoading(true);
    setError(null);
    try {
      const json = await fetchRiskVolatility({ period });
      setData(json);
      return json;
    } catch (err) {
      const message = '포트폴리오 내재 변동성 데이터를 불러오는 데 실패했습니다.';
      setError(message);
      if (throwOnError) {
        throw err instanceof Error ? err : new Error(message);
      }
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useImperativeHandle(
    ref,
    () => ({
      refresh: () => fetchVolatility(selectedPeriod, { throwOnError: true }),
    }),
    [fetchVolatility, selectedPeriod]
  );

  useEffect(() => {
    fetchVolatility(selectedPeriod);
  }, [selectedPeriod, fetchVolatility]);

  const formatMoney = (val) => maskValue(Math.round(val || 0).toLocaleString('ko-KR'));

  const gaugeMax = useMemo(() => computeGaugeMax(data), [data]);

  const sp500Vol = data?.benchmarks?.sp500?.annualized_volatility;

  const accelSummary = useMemo(
    () => classifyAccelAssets(data?.assets, sp500Vol, { sortBy: accelBufferSortBy }),
    [data, sp500Vol, accelBufferSortBy]
  );

  const bufferSummary = useMemo(
    () => classifyBufferAssets(data?.assets, sp500Vol, { sortBy: accelBufferSortBy }),
    [data, sp500Vol, accelBufferSortBy]
  );

  const sortedAssets = useMemo(
    () => sortRiskAssets(data?.assets, sortKey, 'desc'),
    [data, sortKey]
  );

  if (loading && !data) {
    return (
      <div className="space-y-3 animate-pulse">
        <div className="h-36 bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 flex flex-col items-center justify-center gap-3">
          <RefreshCw className="w-5 h-5 text-[#3182F6] animate-spin" />
          <span className="text-xs text-[#8B95A1] font-medium">리스크 데이터를 불러오는 중...</span>
        </div>
        <div className="h-32 bg-white border border-[#E5E8EB]/60 rounded-2xl" />
        <div className="h-44 bg-white border border-[#E5E8EB]/60 rounded-2xl" />
      </div>
    );
  }

  if (error && !data) {
    return <MobileErrorCard message={error} onRetry={() => fetchVolatility(selectedPeriod)} />;
  }

  const portfolio = data?.portfolio;
  const benchmarks = data?.benchmarks;
  const annVol = portfolio?.annualized_volatility ?? 0;
  const dailyPct = portfolio?.daily_volatility_pct ?? 0;
  const dailyKrw = portfolio?.daily_volatility_krw ?? 0;
  const sp500Ratio = portfolio?.sp500_ratio ?? 0;
  const nasdaqRatio = portfolio?.nasdaq_ratio ?? 0;
  const kospiRatio = portfolio?.kospi_ratio ?? 0;
  const statusBadge = getVolatilityStatusBadge(sp500Ratio, 'mobile');
  const myPinPercent = toGaugePercent(annVol, gaugeMax, 6, 94);
  const myPinRatio = computeSp500Ratio(annVol, sp500Vol ?? 0);
  const myPinEdgeShift =
    myPinPercent < 18 ? 'translate-x-6' : myPinPercent > 82 ? '-translate-x-6' : '';

  const benchmarkChips = buildBenchmarkSpectrumItems(benchmarks);

  return (
    <div className="space-y-3">
      {/* 기간 선택 바 */}
      <div className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-2 flex items-center gap-1">
        {RISK_PERIODS.map((p) => {
          const active = selectedPeriod === p.value;
          return (
            <button
              key={p.value}
              type="button"
              onClick={() => setSelectedPeriod(p.value)}
              className={`flex-1 py-1.5 rounded-xl text-xs transition-all ${
                active
                  ? 'bg-[#3182F6] text-white font-semibold shadow-xs'
                  : 'text-[#6B7684] hover:bg-[#F2F4F6] font-medium'
              }`}
            >
              {p.label}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="px-4 py-2.5 rounded-xl bg-[#FFF0F1] border border-[#F04452]/20 text-[#F04452] text-xs font-medium">
          {error}
        </div>
      )}

      {data && portfolio && benchmarks && (
        <>
          {/* 1. 핵심 KPI 통합 카드 */}
          <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 space-y-3.5 tabular-nums">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1 text-xs font-medium text-[#8B95A1]">
                <span>포트폴리오 내재 변동성</span>
                <RiskMetricSheetTrigger metricKey="portfolio_vol" onOpen={setActiveMetricKey} />
              </span>
              <span
                className={`px-2.5 py-0.5 rounded-full border text-[11px] font-semibold ${statusBadge.badgeClass}`}
              >
                {statusBadge.label}
              </span>
            </div>

            <div>
              <div className="text-3xl font-bold text-[#191F28] tracking-tight">
                {annVol.toFixed(2)}%
              </div>
              <div className="text-[11px] text-[#8B95A1] mt-0.5">
                연율화 표준편차 ({data.period} 기준 · {data.as_of_date})
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5 pt-3 border-t border-[#F2F4F6]">
              <div className="bg-[#F9FAFB] rounded-xl p-3">
                <span className="inline-flex items-center gap-1 text-[11px] text-[#8B95A1]">
                  <span>하루 평균 출렁임</span>
                  <RiskMetricSheetTrigger metricKey="daily_vol" onOpen={setActiveMetricKey} />
                </span>
                <div className="text-sm font-bold text-[#191F28] mt-0.5">
                  ±{dailyPct.toFixed(2)}%
                </div>
                <div className="text-[11px] text-[#6B7684] mt-0.5">
                  약 ±{formatMoney(dailyKrw)}원
                </div>
              </div>
              <div className="bg-[#F9FAFB] rounded-xl p-3">
                <span className="inline-flex items-center gap-1 text-[11px] text-[#8B95A1]">
                  <span>시장 대비 변동성 배수</span>
                  <RiskMetricSheetTrigger metricKey="market_ratio" onOpen={setActiveMetricKey} />
                </span>
                <div className="text-sm font-bold text-[#191F28] mt-0.5">
                  S&amp;P 500의 {sp500Ratio.toFixed(2)}배
                </div>
                <div className="text-[11px] text-[#6B7684] mt-0.5">
                  NDX {nasdaqRatio.toFixed(2)} · KOSPI {kospiRatio.toFixed(2)}
                </div>
              </div>
            </div>
          </section>

          {/* 2. 3대 시장 지수 대비 변동성 위치 스펙트럼 카드 */}
          <section
            data-testid="mobile-volatility-spectrum"
            className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 space-y-3 tabular-nums"
          >
            <div className="flex items-center gap-1">
              <h3 className="text-[14px] font-bold text-[#191F28]">시장 지수 대비 변동성 위치</h3>
              <RiskMetricSheetTrigger metricKey="index_vol" onOpen={setActiveMetricKey} />
            </div>

            <div className="pt-7 pb-1">
              <div className="relative h-2.5 w-full rounded-full bg-gradient-to-r from-[#D1FAE5] via-[#DBEAFE] to-[#FDE68A]">
                {/* 내 포트폴리오 핀 */}
                <div
                  className="absolute -top-7 -translate-x-1/2 flex flex-col items-center z-20 transition-all duration-300"
                  style={{ left: `${myPinPercent}%` }}
                >
                  <span
                    className={`px-2 py-0.5 rounded-md bg-[#3182F6] text-white text-[10px] font-bold whitespace-nowrap shadow-xs ${myPinEdgeShift}`}
                  >
                    내 포폴 {annVol.toFixed(2)}% ({myPinRatio.toFixed(2)}배)
                  </span>
                  <div className="w-0.5 h-2.5 bg-[#3182F6]" />
                  <div className="w-3 h-3 rounded-full bg-[#3182F6] border-2 border-white shadow-xs -mt-0.5" />
                </div>

                {/* 벤치마크 점 마커 */}
                {benchmarkChips.map((bm) => (
                  <div
                    key={bm.key}
                    data-testid={`mobile-spectrum-dot-${bm.key}`}
                    className={`absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-2.5 h-2.5 rounded-full ${bm.dotClass} ring-2 ring-white`}
                    style={{ left: `${toGaugePercent(bm.volatility, gaugeMax, 2, 98)}%` }}
                  />
                ))}
              </div>

              <div className="flex items-center justify-between text-[11px] text-[#8B95A1] mt-2">
                <span>0%</span>
                <span>{gaugeMax}%</span>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-1.5 pt-1">
              {benchmarkChips.map((bm) => (
                <div
                  key={bm.key}
                  data-testid={`mobile-spectrum-card-${bm.key}`}
                  className={`rounded-xl border px-2 py-2 text-center ${bm.cardClass}`}
                >
                  <div className="inline-flex items-center justify-center gap-1 text-[10px] text-[#6B7684] font-medium">
                    <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${bm.dotClass}`} />
                    <span>{bm.label}</span>
                  </div>
                  <div className="text-xs font-bold text-[#191F28] mt-0.5">{bm.volatility.toFixed(2)}%</div>
                  <div className="text-[10px] font-semibold text-[#6B7684] mt-0.5">
                    {bm.sp500Ratio.toFixed(2)}배
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* 3. 액셀 자산 & 완충 자산 카드 */}
          <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl p-5 space-y-3.5">
            <div className="flex items-center justify-between gap-2 pb-1">
              <span className="text-[11px] font-semibold text-[#6B7684]">정렬 기준</span>
              <div
                data-testid="mobile-accel-buffer-sort-toggle"
                role="group"
                aria-label="액셀·완충 자산 정렬 기준"
                className="inline-flex items-center bg-[#F2F4F6] p-0.5 rounded-xl"
              >
                {ACCEL_BUFFER_SORT_OPTIONS.map((opt) => {
                  const active = accelBufferSortBy === opt.key;
                  return (
                    <button
                      key={opt.key}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setAccelBufferSortBy(opt.key)}
                      className={`px-2.5 py-1 rounded-[10px] text-[11px] transition-all ${
                        active
                          ? 'bg-white text-[#191F28] font-bold shadow-xs'
                          : 'text-[#6B7684] font-medium hover:text-[#191F28]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>
            {[
              {
                key: 'accel',
                testId: 'mobile-risk-card-accel',
                title: '액셀 자산',
                summary: accelSummary,
                emptyText: '표시할 액셀 자산이 없습니다.',
                icon: <Flame className="w-3.5 h-3.5 shrink-0" />,
                showInfo: true,
                titleColor: 'text-[#D97706]',
                countBadgeClass: 'bg-[#FFF8E6] text-[#D97706] border-[#FDE68A]',
                chipClass: 'bg-[#FFF8E6] border-[#FDE68A]',
                valueColor: 'text-[#D97706]',
              },
              {
                key: 'buffer',
                testId: 'mobile-risk-card-buffer',
                title: '완충 자산',
                summary: bufferSummary,
                emptyText: '현재 완충 자산이 없습니다.',
                icon: <Shield className="w-3.5 h-3.5 shrink-0" />,
                showInfo: false,
                titleColor: 'text-[#00A870]',
                countBadgeClass: 'bg-[#E8F8F2] text-[#00A870] border-[#A7F3D0]',
                chipClass: 'bg-[#E8F8F2] border-[#A7F3D0]',
                valueColor: 'text-[#00A870]',
              },
            ].map((group, idx) => (
              <div
                key={group.key}
                data-testid={group.testId}
                className={idx > 0 ? 'pt-3 border-t border-[#F2F4F6]' : ''}
              >
                <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 mb-2">
                  <div className={`flex items-center gap-1.5 text-xs font-bold ${group.titleColor}`}>
                    {group.icon}
                    <span>{group.title}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded-full border text-[10px] font-bold tabular-nums ${group.countBadgeClass}`}
                    >
                      {group.summary.assets.length}개
                    </span>
                    {group.showInfo && (
                      <RiskMetricSheetTrigger metricKey="accel_buffer" onOpen={setActiveMetricKey} />
                    )}
                  </div>
                  <span className="text-[11px] font-semibold text-[#4E5968] tabular-nums">
                    총 비중 {group.summary.totalWeight.toFixed(1)}% · 기여도{' '}
                    {group.summary.totalShare.toFixed(1)}%
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {group.summary.assets.length > 0 ? (
                    group.summary.assets.map((item) => (
                      <div
                        key={item.ticker}
                        data-chip-ticker={item.ticker}
                        className={`max-w-full px-2.5 py-1.5 rounded-xl border text-xs flex flex-wrap items-center gap-x-1.5 gap-y-0.5 ${group.chipClass}`}
                      >
                        <span className="font-semibold text-[#191F28]">{item.name}</span>
                        <span className={`font-bold tabular-nums ${group.valueColor}`}>
                          {formatAccelBufferChipMetrics(
                            item.weight,
                            item.volatility_share,
                            accelBufferSortBy
                          )}
                        </span>
                      </div>
                    ))
                  ) : (
                    <span className="text-xs text-[#8B95A1]">{group.emptyText}</span>
                  )}
                </div>
              </div>
            ))}
          </section>

          {/* 4. 시각화 차트 카드 (옵션 A: 2종 탭 + 상위 8개 기본/전체 보기 토글) */}
          <MobileRiskChartsCard
            assets={data.assets}
            benchmarks={benchmarks}
            drawdownComparison={data.drawdown_comparison}
            onOpenMetricInfo={setActiveMetricKey}
          />

          {/* 5. 종목별 변동성 & 기여도 리스트 카드 */}
          <section className="bg-white border border-[#E5E8EB]/60 rounded-2xl overflow-hidden tabular-nums">
            <div className="px-5 pt-4 pb-3 border-b border-[#F2F4F6] space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1">
                  <h3 className="text-[14px] font-bold text-[#191F28]">종목별 변동성 &amp; 기여도</h3>
                  <RiskMetricSheetTrigger metricKey="asset_vol" onOpen={setActiveMetricKey} />
                  <RiskMetricSheetTrigger metricKey="vol_share" onOpen={setActiveMetricKey} />
                </div>
                <span className="text-[11px] text-[#8B95A1]">현금 최상단 고정</span>
              </div>
              <div className="flex items-center gap-1.5">
                {RISK_SORT_OPTIONS.map((opt) => {
                  const active = sortKey === opt.key;
                  return (
                    <button
                      key={opt.key}
                      type="button"
                      onClick={() => setSortKey(opt.key)}
                      className={`px-2.5 py-1 rounded-lg text-[11px] border transition-colors ${
                        active
                          ? 'bg-[#E8F3FF] border-[#3182F6]/40 text-[#3182F6] font-semibold'
                          : 'bg-white border-[#E5E8EB] text-[#6B7684] hover:bg-[#F9FAFB]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="divide-y divide-[#F2F4F6]">
              {sortedAssets.map((asset) => {
                const share = asset.volatility_share ?? 0;
                const barWidth = Math.min(100, Math.max(0, share));
                return (
                  <div
                    key={asset.ticker}
                    data-testid={`mobile-risk-asset-${asset.ticker}`}
                    data-ticker={asset.ticker}
                    className={`px-5 py-3.5 space-y-2 ${
                      asset.is_cash ? 'bg-[#F9FAFB]' : 'bg-white'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-[13px] font-bold text-[#191F28] truncate">
                          {asset.name}
                        </div>
                        <div className="text-[11px] text-[#8B95A1] mt-0.5">
                          {asset.ticker} · {asset.category_label}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="text-[13px] font-bold text-[#191F28]">
                          {formatMoney(asset.valuation_krw)}원
                        </div>
                        <div className="text-[11px] text-[#8B95A1] mt-0.5">
                          비중 {(asset.weight ?? 0).toFixed(1)}%
                        </div>
                      </div>
                    </div>

                    {asset.is_cash ? (
                      <div className="text-[11px] text-[#00A870] font-medium">
                        변동성 0.0% · 완충 역할 수행
                      </div>
                    ) : (
                      <div className="space-y-1">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="text-[#6B7684]">
                            자체 변동성{' '}
                            <strong className="text-[#191F28]">
                              {(asset.annualized_volatility ?? 0).toFixed(1)}%
                            </strong>
                          </span>
                          <span className="text-[#3182F6] font-bold">
                            흔들림 기여도 {share.toFixed(1)}%
                          </span>
                        </div>
                        <div className="h-1.5 w-full rounded-full bg-[#F2F4F6] overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[#3182F6] transition-all duration-300"
                            style={{ width: `${barWidth}%` }}
                          />
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        </>
      )}

      <RiskMetricBottomSheet
        metricKey={activeMetricKey}
        onClose={() => setActiveMetricKey(null)}
      />
    </div>
  );
});

export default MobileRiskSection;
