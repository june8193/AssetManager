import GuideAccordionItem from './GuideAccordionItem.jsx';
import SectionHeader from './SectionHeader.jsx';
import { FAQ_ITEMS } from './guideData.js';

/**
 * 자주 묻는 질문(FAQ) 아코디언 섹션입니다.
 */
export default function FaqSection() {
  return (
    <section
      id="faq"
      aria-labelledby="faq-heading"
      className="guide-section-anchor mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
    >
      <SectionHeader
        eyebrow="FAQ"
        headingId="faq-heading"
        title="자주 묻는 질문 (FAQ)"
        description="보안, 권한, 로그인 문제, AI 연동 해제처럼 자주 궁금해하시는 내용을 모았어요."
      />

      <div className="mt-6 space-y-2.5">
        {FAQ_ITEMS.map((faq) => (
          <GuideAccordionItem
            key={faq.id}
            summary={
              <span className="text-sm font-bold text-[#191f28] sm:text-[15px]">
                {faq.question}
              </span>
            }
          >
            <p className="text-sm leading-relaxed text-[#4e5968]">{faq.answer}</p>
          </GuideAccordionItem>
        ))}
      </div>
    </section>
  );
}
