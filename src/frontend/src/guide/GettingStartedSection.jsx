import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Smartphone } from 'lucide-react';
import GuideTablist from './GuideTablist.jsx';
import { KAKAO_INAPP_WARNING, ONBOARDING_STEPS, PWA_INSTALL_TABS } from './guideData.js';

/**
 * 1분 시작하기 섹션입니다.
 * 3단계 온보딩 카드, 카카오톡 인앱 브라우저 탈출 주의 안내, OS별 PWA 설치 탭을 제공합니다.
 */
export default function GettingStartedSection() {
  const [activeOs, setActiveOs] = useState(PWA_INSTALL_TABS[0].id);

  return (
    <section
      id="getting-started"
      aria-labelledby="getting-started-heading"
      className="guide-section-anchor mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
    >
      <div className="max-w-2xl">
        <p className="text-xs font-bold uppercase tracking-wider text-[#3182f6]">
          Getting Started
        </p>
        <h2
          id="getting-started-heading"
          className="guide-balance mt-1.5 text-2xl font-extrabold tracking-tight text-[#191f28] sm:text-3xl"
        >
          1분 시작하기
        </h2>
        <p className="mt-2 text-[15px] leading-relaxed text-[#4e5968]">
          별도 앱스토어 설치 없이, 아래 세 단계만 따라 하면 내 스마트폰과 PC에서 바로 사용할 수 있어요.
        </p>
      </div>

      {/* 3단계 온보딩 카드 */}
      <div className="mt-6 grid gap-4 md:grid-cols-3">
        {ONBOARDING_STEPS.map((item) => (
          <article
            key={item.step}
            className="rounded-2xl border border-[#e5e8eb] bg-white p-5 shadow-xs"
          >
            <span className="inline-flex h-8 min-w-8 items-center justify-center rounded-lg bg-[#e8f3ff] px-2 text-xs font-extrabold text-[#1b64da]">
              {item.step}
            </span>
            <h3 className="mt-3 text-base font-bold text-[#191f28]">{item.title}</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-[#4e5968]">{item.description}</p>
          </article>
        ))}
      </div>

      {/* 카카오톡 인앱 브라우저 탈출 주의 안내 */}
      <div
        role="note"
        className="mt-5 flex items-start gap-3 rounded-2xl border border-[#ffd8a8] bg-[#fff4e6] p-4 text-sm sm:p-5"
      >
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[#d9480f]" aria-hidden="true" />
        <div className="min-w-0">
          <p className="font-bold text-[#9c3605]">{KAKAO_INAPP_WARNING.title}</p>
          <p className="mt-1 leading-relaxed text-[#7c2d12]">
            {KAKAO_INAPP_WARNING.description}
          </p>
        </div>
      </div>

      {/* OS별 PWA 설치 가이드 탭 */}
      <div className="mt-6 overflow-hidden rounded-3xl border border-[#e5e8eb] bg-white shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-5 sm:px-6">
          <div className="flex items-center gap-2">
            <Smartphone className="h-5 w-5 text-[#3182f6]" aria-hidden="true" />
            <h3 className="text-base font-bold text-[#191f28]">
              홈 화면에 앱처럼 추가하기 (PWA)
            </h3>
          </div>
          <span className="text-xs font-medium text-[#6b7684]">
            사용 중인 스마트폰을 선택해 주세요
          </span>
        </div>

        <GuideTablist
          ariaLabel="OS별 홈 화면 추가 방법"
          tabs={PWA_INSTALL_TABS}
          activeId={activeOs}
          onSelect={setActiveOs}
          idPrefix="pwa"
          className="mt-3 px-4 sm:px-6"
        />

        {PWA_INSTALL_TABS.map((guide) => {
          const isActive = guide.id === activeOs;
          return (
            <div
              key={guide.id}
              role="tabpanel"
              aria-labelledby={`pwa-tab-${guide.id}`}
              hidden={!isActive}
              tabIndex={isActive ? 0 : undefined}
            >
              <div className="p-5 sm:p-6">
                <span className="inline-flex rounded-full bg-[#f2f4f6] px-3 py-1 text-xs font-semibold text-[#4e5968]">
                  {guide.badge}
                </span>
                <ol className="mt-4 space-y-3">
                  {guide.steps.map((stepText, idx) => (
                    <li
                      key={stepText}
                      className="flex items-start gap-3 text-sm leading-relaxed text-[#191f28]"
                    >
                      <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#3182f6] text-xs font-bold text-white">
                        {idx + 1}
                      </span>
                      <span>{stepText}</span>
                    </li>
                  ))}
                </ol>
                <p className="mt-4 flex items-start gap-2 rounded-xl bg-[#f2f4f6] p-3.5 text-xs leading-relaxed text-[#4e5968]">
                  <CheckCircle2
                    className="mt-0.5 h-4 w-4 shrink-0 text-[#3182f6]"
                    aria-hidden="true"
                  />
                  <span>{guide.tip}</span>
                </p>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
