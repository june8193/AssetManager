import { ChevronDown, EyeOff, RefreshCw, ShieldCheck, Smartphone } from 'lucide-react';
import { CONVENIENCE_FEATURES, FAQ_ITEMS } from './guideData.js';

const FEATURE_ICONS = {
  masking: EyeOff,
  'mobile-readonly': Smartphone,
  'role-separation': ShieldCheck,
  'pwa-update': RefreshCw,
};

/**
 * 알아두면 편한 소소한 편의 기능 4종과 자주 묻는 질문(FAQ) 아코디언 섹션입니다.
 */
export default function ConvenienceAndFaqSection() {
  return (
    <>
      <section
        aria-labelledby="convenience-heading"
        className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
      >
        <div className="max-w-2xl">
          <p className="text-xs font-bold uppercase tracking-wider text-[#3182f6]">
            Little Helpers
          </p>
          <h2
            id="convenience-heading"
            className="guide-balance mt-1.5 text-2xl font-extrabold tracking-tight text-[#191f28] sm:text-3xl"
          >
            알아두면 편한 소소한 기능
          </h2>
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {CONVENIENCE_FEATURES.map((item) => {
            const Icon = FEATURE_ICONS[item.id] || ShieldCheck;
            return (
              <article
                key={item.id}
                className="rounded-2xl border border-[#e5e8eb] bg-white p-5 shadow-xs"
              >
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#e8f3ff] text-[#3182f6]">
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <h3 className="mt-3 text-sm font-bold text-[#191f28] sm:text-[15px]">
                  {item.title}
                </h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[#4e5968] sm:text-[13px]">
                  {item.description}
                </p>
              </article>
            );
          })}
        </div>
      </section>

      <section
        id="faq"
        aria-labelledby="faq-heading"
        className="guide-section-anchor mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
      >
        <div className="max-w-2xl">
          <p className="text-xs font-bold uppercase tracking-wider text-[#3182f6]">FAQ</p>
          <h2
            id="faq-heading"
            className="guide-balance mt-1.5 text-2xl font-extrabold tracking-tight text-[#191f28] sm:text-3xl"
          >
            자주 묻는 질문 (FAQ)
          </h2>
          <p className="mt-2 text-[15px] leading-relaxed text-[#4e5968]">
            보안, 권한, 로그인 문제, AI 연동 해제처럼 자주 궁금해하시는 내용을 모았어요.
          </p>
        </div>

        <div className="mt-6 space-y-2.5">
          {FAQ_ITEMS.map((faq) => (
            <details
              key={faq.id}
              className="guide-details overflow-hidden rounded-2xl border border-[#e5e8eb] bg-white shadow-xs open:border-[#b3c5ff]"
            >
              <summary className="flex items-start gap-3 px-5 py-4 text-sm font-bold text-[#191f28] sm:text-[15px]">
                <ChevronDown
                  className="guide-chevron mt-0.5 h-4 w-4 shrink-0 text-[#4e5968]"
                  aria-hidden="true"
                />
                <span>{faq.question}</span>
              </summary>
              <div className="border-t border-[#e5e8eb] bg-[#f9fafb] px-5 py-4 text-sm leading-relaxed text-[#4e5968]">
                {faq.answer}
              </div>
            </details>
          ))}
        </div>
      </section>
    </>
  );
}
