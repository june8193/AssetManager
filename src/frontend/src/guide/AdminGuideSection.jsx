import { CheckSquare, ChevronDown, Shield } from 'lucide-react';
import { ADMIN_CHECKLISTS } from './guideData.js';

/**
 * 관리자(Admin) 운영 가이드 섹션입니다.
 * 4개 정기 점검 주제를 접이식 체크리스트 아코디언으로 제공합니다.
 */
export default function AdminGuideSection() {
  return (
    <section
      id="admin"
      aria-labelledby="admin-heading"
      className="guide-section-anchor mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
    >
      <div className="max-w-2xl">
        <p className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#3182f6]">
          <Shield className="h-3.5 w-3.5" aria-hidden="true" />
          Admin Runbook
        </p>
        <h2
          id="admin-heading"
          className="guide-balance mt-1.5 text-2xl font-extrabold tracking-tight text-[#191f28] sm:text-3xl"
        >
          관리자(Admin) 운영 가이드
        </h2>
        <p className="mt-2 text-[15px] leading-relaxed text-[#4e5968]">
          매달 반복하는 점검 절차가 헷갈릴 때 아래 체크리스트를 펼쳐 순서대로 확인해 주세요.
        </p>
      </div>

      <div className="mt-6 space-y-3">
        {ADMIN_CHECKLISTS.map((checklist) => (
          <details
            key={checklist.id}
            className="guide-details overflow-hidden rounded-2xl border border-[#e5e8eb] bg-white shadow-xs open:border-[#b3c5ff]"
          >
            <summary className="flex items-start justify-between gap-3 px-5 py-4">
              <div className="flex min-w-0 items-start gap-3">
                <ChevronDown
                  className="guide-chevron mt-1 h-4 w-4 shrink-0 text-[#4e5968]"
                  aria-hidden="true"
                />
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-md bg-[#f2f4f6] px-1.5 text-[11px] font-bold text-[#4e5968]">
                      {checklist.number}
                    </span>
                    <span className="text-sm font-bold text-[#191f28] sm:text-[15px]">
                      {checklist.title}
                    </span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-[#4e5968] sm:text-[13px]">
                    {checklist.summary}
                  </p>
                </div>
              </div>
            </summary>

            <div className="border-t border-[#e5e8eb] bg-[#f9fafb] px-5 py-4">
              <ul className="space-y-2.5">
                {checklist.steps.map((step) => (
                  <li
                    key={step}
                    className="flex items-start gap-2.5 text-sm leading-relaxed text-[#191f28]"
                  >
                    <CheckSquare
                      className="mt-0.5 h-4 w-4 shrink-0 text-[#3182f6]"
                      aria-hidden="true"
                    />
                    <span>{step}</span>
                  </li>
                ))}
              </ul>
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}
