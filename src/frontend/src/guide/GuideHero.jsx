import { ArrowRight, BookOpen, Eye, EyeOff, ShieldCheck, Sparkles } from 'lucide-react';
import { HERO_SAMPLE_SUMMARY, HERO_TRUST_CHIPS } from './guideData.js';

/**
 * 매뉴얼 상단 히어로 섹션입니다.
 * 핵심 안내 칩 4종, 주요 이동 버튼, 실시간 모자이크 OFF/ON 체험용 가상 샘플 카드를 제공합니다.
 */
export default function GuideHero({ isMasked, onToggleMask }) {
  return (
    <section
      id="top"
      aria-labelledby="guide-hero-heading"
      className="mx-auto max-w-6xl px-4 pb-12 pt-8 sm:px-6 sm:pb-16 sm:pt-12"
    >
      <div className="grid items-center gap-8 lg:grid-cols-12 lg:gap-10">
        <div className="lg:col-span-7">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-[#d5e3fc] bg-[#e8f3ff] px-3 py-1 text-xs font-semibold text-[#1b64da]">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            로그인 없이 보는 가족 전용 사용 안내서
          </div>

          <h1
            id="guide-hero-heading"
            className="guide-balance mt-4 text-3xl font-extrabold leading-tight tracking-tight text-[#191f28] sm:text-4xl lg:text-[42px]"
          >
            가족 자산을 한눈에,
            <br />
            AssetManager 공식 매뉴얼
          </h1>

          <p className="mt-4 max-w-2xl text-[15px] leading-relaxed text-[#4e5968] sm:text-base">
            처음 초대받으셨나요? 스마트폰 홈 화면에 앱처럼 추가하는 방법부터 6가지 핵심 기능,
            그리고 실제 코드로 구현된 계산 방식과 관리자 체크리스트까지 한곳에 정리했어요.
          </p>

          <ul
            className="mt-5 flex flex-wrap gap-2"
            aria-label="AssetManager 핵심 특징"
          >
            {HERO_TRUST_CHIPS.map((chip) => (
              <li
                key={chip}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#e5e8eb] bg-white px-3 py-1.5 text-xs font-semibold text-[#4e5968]"
              >
                <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[#3182f6]" aria-hidden="true" />
                {chip}
              </li>
            ))}
          </ul>

          <div className="mt-7 flex flex-wrap items-center gap-3">
            <a
              href="/"
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#3182f6] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#1b64da]"
            >
              AssetManager 열기
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </a>
            <a
              href="#getting-started"
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#e5e8eb] bg-white px-5 py-3 text-sm font-semibold text-[#191f28] transition hover:bg-[#f9fafb]"
            >
              1분 시작하기
            </a>
            <a
              href="#formulas"
              className="inline-flex items-center gap-1.5 rounded-xl px-4 py-3 text-sm font-semibold text-[#3182f6] transition hover:bg-[#e8f3ff]"
            >
              <BookOpen className="h-4 w-4" aria-hidden="true" />
              계산 방식 바로가기
            </a>
          </div>
        </div>

        {/* 실시간 모자이크 마스킹 체험용 가상 샘플 카드 */}
        <div className="lg:col-span-5">
          <div className="rounded-3xl border border-[#e5e8eb] bg-white p-5 shadow-sm sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="text-xs font-medium text-[#6b7684]">
                  {HERO_SAMPLE_SUMMARY.asOfLabel}
                </p>
                <p className="mt-0.5 text-sm font-bold text-[#191f28]">
                  가상 포트폴리오 요약 체험
                </p>
              </div>
              <button
                type="button"
                aria-pressed={isMasked}
                onClick={onToggleMask}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                  isMasked
                    ? 'border-[#3182f6] bg-[#e8f3ff] text-[#1b64da]'
                    : 'border-[#e5e8eb] bg-[#f9fafb] text-[#4e5968] hover:bg-[#f2f4f6]'
                }`}
              >
                {isMasked ? (
                  <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {isMasked ? '모자이크 ON' : '모자이크 OFF'}
              </button>
            </div>

            <div className="mt-5 rounded-2xl bg-[#f2f4f6] p-4">
              <p className="text-xs font-medium text-[#4e5968]">총 평가 자산 (가상)</p>
              <p className="mt-1 text-2xl font-extrabold tracking-tight text-[#191f28] sm:text-[28px]">
                {isMasked
                  ? HERO_SAMPLE_SUMMARY.maskedTotalAmount
                  : HERO_SAMPLE_SUMMARY.totalAmount}
              </p>
              <div className="mt-2 flex items-center gap-2 text-xs font-semibold">
                <span className="rounded-md bg-[#e8f3ff] px-2 py-0.5 text-[#1b64da]">
                  누적 수익 {isMasked ? HERO_SAMPLE_SUMMARY.maskedProfit : HERO_SAMPLE_SUMMARY.cumulativeProfit}
                </span>
                <span className="text-[#1b64da]">{HERO_SAMPLE_SUMMARY.roiLabel}</span>
              </div>
            </div>

            <div
              className="mt-4 flex h-2.5 overflow-hidden rounded-full bg-[#e5e8eb]"
              aria-hidden="true"
            >
              {HERO_SAMPLE_SUMMARY.allocations.map((item) => (
                <div
                  key={item.name}
                  style={{ width: `${item.ratio}%`, backgroundColor: item.color }}
                />
              ))}
            </div>

            <ul className="mt-4 space-y-2.5">
              {HERO_SAMPLE_SUMMARY.allocations.map((item) => (
                <li
                  key={item.name}
                  className="flex items-center justify-between gap-2 text-sm"
                >
                  <span className="flex items-center gap-2 text-[#4e5968]">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: item.color }}
                      aria-hidden="true"
                    />
                    {item.name}
                  </span>
                  <span className="font-semibold text-[#191f28]">
                    {isMasked ? item.masked : item.amount}{' '}
                    <span className="text-xs font-medium text-[#6b7684]">({item.ratio}%)</span>
                  </span>
                </li>
              ))}
            </ul>

            <p className="mt-4 border-t border-[#f2f4f6] pt-3 text-xs leading-relaxed text-[#6b7684]">
              실제 앱에서도 버튼 하나로 금액을 가려 카페나 지하철에서 안심하고 확인할 수 있어요.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
