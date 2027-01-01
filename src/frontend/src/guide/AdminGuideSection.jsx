import { CheckSquare, Shield } from 'lucide-react';
import GuideAccordionItem from './GuideAccordionItem.jsx';
import SectionHeader from './SectionHeader.jsx';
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
      <SectionHeader
        eyebrow="Admin Runbook"
        icon={Shield}
        headingId="admin-heading"
        title="관리자(Admin) 운영 가이드"
        description="매달 반복하는 점검 절차가 헷갈릴 때 아래 체크리스트를 펼쳐 순서대로 확인해 주세요."
      />

      <div className="mt-6 space-y-3">
        {ADMIN_CHECKLISTS.map((checklist) => (
          <GuideAccordionItem
            key={checklist.id}
            summary={
              <>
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
              </>
            }
          >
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
          </GuideAccordionItem>
        ))}
      </div>
    </section>
  );
}
