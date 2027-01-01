import { EyeOff, RefreshCw, ShieldCheck, Smartphone } from 'lucide-react';
import SectionHeader from './SectionHeader.jsx';
import { CONVENIENCE_FEATURES } from './guideData.js';

const FEATURE_ICONS = {
  masking: EyeOff,
  'mobile-readonly': Smartphone,
  'role-separation': ShieldCheck,
  'pwa-update': RefreshCw,
};

/**
 * 알아두면 편한 소소한 편의 기능 4종 섹션입니다.
 */
export default function ConvenienceSection() {
  return (
    <section
      aria-labelledby="convenience-heading"
      className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
    >
      <SectionHeader
        eyebrow="Little Helpers"
        headingId="convenience-heading"
        title="알아두면 편한 소소한 기능"
      />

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
  );
}
