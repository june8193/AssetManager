import { useEffect, useRef, useState } from 'react';
import { Check, Copy, Sparkles } from 'lucide-react';
import { copyTextToClipboard } from '../utils/clipboard.js';
import FeaturePreview from './FeaturePreview.jsx';
import GuideTablist, { GuideTabPanel } from './GuideTablist.jsx';
import SectionHeader from './SectionHeader.jsx';
import { FEATURE_SHOWCASES } from './guideData.js';

const COPIED_BADGE_DURATION_MS = 2000;

/**
 * 6개 핵심 기능 쇼케이스 섹션입니다.
 * 탭 전환, 미리보기 카드(추후 WebP 교체 가능), AI 비서 연동(MCP) 예시 질문 복사를 제공합니다.
 */
export default function FeatureShowcaseSection({ onNotify }) {
  const [activeFeatureId, setActiveFeatureId] = useState(FEATURE_SHOWCASES[0].id);
  const [copiedPromptId, setCopiedPromptId] = useState(null);
  const copyTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const handleCopyPrompt = async (prompt) => {
    const ok = await copyTextToClipboard(prompt.text);
    if (ok) {
      if (copyTimerRef.current) {
        window.clearTimeout(copyTimerRef.current);
      }
      setCopiedPromptId(prompt.id);
      onNotify?.('예시 질문이 복사됐어요. AI 비서에 붙여넣어 보세요.');
      copyTimerRef.current = window.setTimeout(() => {
        setCopiedPromptId(null);
      }, COPIED_BADGE_DURATION_MS);
      return;
    }
    onNotify?.('자동 복사가 제한된 환경이에요. 문장을 선택해 직접 복사해 주세요.');
  };

  return (
    <section
      id="features"
      aria-labelledby="features-heading"
      className="guide-section-anchor mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
    >
      <SectionHeader
        eyebrow="Core Features"
        headingId="features-heading"
        title="핵심 기능 사용법"
        description="자주 쓰는 6가지 기능을 탭별로 살펴보세요. 각 화면의 주요 포인트와 권장 사용 환경을 정리했어요."
      />

      <div className="mt-6 overflow-hidden rounded-3xl border border-[#e5e8eb] bg-white shadow-xs">
        <GuideTablist
          ariaLabel="AssetManager 핵심 기능 6종"
          tabs={FEATURE_SHOWCASES}
          activeId={activeFeatureId}
          onSelect={setActiveFeatureId}
          idPrefix="feature"
          className="px-3 sm:px-5"
        />

        {FEATURE_SHOWCASES.map((feature, idx) => (
          <GuideTabPanel
            key={feature.id}
            idPrefix="feature"
            tabId={feature.id}
            isActive={feature.id === activeFeatureId}
          >
            <div className="grid gap-6 p-5 sm:p-6 lg:grid-cols-12 lg:items-start">
                <div className={feature.screenshots?.length > 0 && feature.screenshots[0].frame === 'desktop' ? 'lg:col-span-5' : 'lg:col-span-6'}>
                  <span className="inline-flex rounded-full bg-[#e8f3ff] px-3 py-1 text-xs font-semibold text-[#1b64da]">
                    {feature.viewportLabel}
                  </span>
                  <h3 className="mt-3 text-xl font-extrabold tracking-tight text-[#191f28]">
                    {feature.title}
                  </h3>
                  <p className="mt-2 text-sm leading-relaxed text-[#4e5968]">
                    {feature.summary}
                  </p>
                  <ul className="mt-4 space-y-2.5 text-sm text-[#191f28]">
                    {feature.highlights.map((point) => (
                      <li key={point} className="flex items-start gap-2.5">
                        <span
                          className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#3182f6]"
                          aria-hidden="true"
                        />
                        <span className="leading-relaxed">{point}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className={feature.screenshots?.length > 0 && feature.screenshots[0].frame === 'desktop' ? 'lg:col-span-7' : 'lg:col-span-6'}>
                  <FeaturePreview feature={feature} isInitialTab={idx === 0} />
                </div>

                {feature.aiPrompts && (
                  <div className="lg:col-span-12">
                    <div className="rounded-2xl border border-[#d5e3fc] bg-[#f7faff] p-4 sm:p-5">
                      <div className="flex items-center gap-2 text-sm font-bold text-[#191f28]">
                        <Sparkles className="h-4 w-4 text-[#3182f6]" aria-hidden="true" />
                        바로 복사해서 물어보는 예시 질문
                      </div>
                      <div className="mt-3 grid gap-3 md:grid-cols-3">
                        {feature.aiPrompts.map((prompt) => {
                          const isCopied = copiedPromptId === prompt.id;
                          return (
                            <div
                              key={prompt.id}
                              className="flex flex-col justify-between gap-3 rounded-xl border border-[#e5e8eb] bg-white p-4"
                            >
                              <div>
                                <p className="text-xs font-bold text-[#3182f6]">{prompt.label}</p>
                                <p className="mt-1.5 text-sm leading-relaxed text-[#191f28]">
                                  &ldquo;{prompt.text}&rdquo;
                                </p>
                              </div>
                              <button
                                type="button"
                                onClick={() => handleCopyPrompt(prompt)}
                                className={`inline-flex min-h-9 w-full items-center justify-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                                  isCopied
                                    ? 'border-[#3182f6] bg-[#e8f3ff] text-[#1b64da]'
                                    : 'border-[#e5e8eb] bg-[#f9fafb] text-[#4e5968] hover:border-[#3182f6] hover:text-[#1b64da]'
                                }`}
                              >
                                {isCopied ? (
                                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                                ) : (
                                  <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                                )}
                                {isCopied ? '복사됨' : `${prompt.label} 질문 복사`}
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  </div>
                )}
              </div>
          </GuideTabPanel>
        ))}
      </div>
    </section>
  );
}
