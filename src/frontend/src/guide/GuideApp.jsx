import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowUp } from 'lucide-react';
import GuideHeader from './GuideHeader.jsx';
import GuideHero from './GuideHero.jsx';
import GettingStartedSection from './GettingStartedSection.jsx';
import FeatureShowcaseSection from './FeatureShowcaseSection.jsx';
import FormulaDictionarySection from './FormulaDictionarySection.jsx';
import AdminGuideSection from './AdminGuideSection.jsx';
import ConvenienceSection from './ConvenienceSection.jsx';
import FaqSection from './FaqSection.jsx';
import { NAV_SECTIONS } from './guideData.js';

const TOP_BUTTON_SCROLL_THRESHOLD = 280;
const ACTIVE_SECTION_OFFSET_PX = 160;
const TOAST_DURATION_MS = 2600;

/**
 * AssetManager 공식 사용 매뉴얼(/guide) 최상위 컴포넌트입니다.
 * 비인증 공개 페이지로 라이트 톤 단일 테마와 가상 샘플 데이터만 사용합니다.
 */
export default function GuideApp() {
  const [isMasked, setIsMasked] = useState(false);
  const [activeSectionId, setActiveSectionId] = useState(NAV_SECTIONS[0].id);
  const [showTopButton, setShowTopButton] = useState(false);
  const [toastMessage, setToastMessage] = useState('');

  const toastTimerRef = useRef(null);
  const lastToastRef = useRef('');
  const mainRef = useRef(null);

  const showToast = useCallback((message) => {
    if (toastTimerRef.current) {
      window.clearTimeout(toastTimerRef.current);
    }
    // VoiceOver 등 스크린 리더가 동일 문구 재알림을 건너뛰지 않도록 구분 공백을 토글합니다.
    const nextMessage = message === lastToastRef.current ? `${message}\u00A0` : message;
    lastToastRef.current = nextMessage;
    setToastMessage(nextMessage);

    toastTimerRef.current = window.setTimeout(() => {
      setToastMessage('');
    }, TOAST_DURATION_MS);
  }, []);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    const syncScrollState = () => {
      setShowTopButton(window.scrollY > TOP_BUTTON_SCROLL_THRESHOLD);

      // 현재 뷰포트 상단 기준선에 가장 최근 도달한 섹션을 활성 내비 항목으로 동기화합니다.
      const docHeight = document.documentElement.scrollHeight;
      const isAtPageBottom =
        window.scrollY > 0 &&
        docHeight > window.innerHeight &&
        window.innerHeight + window.scrollY >= docHeight - 4;
      let nextActiveId = isAtPageBottom
        ? NAV_SECTIONS[NAV_SECTIONS.length - 1].id
        : NAV_SECTIONS[0].id;
      if (!isAtPageBottom) {
        for (const section of NAV_SECTIONS) {
          const el = document.getElementById(section.id);
          if (!el) continue;
          if (el.getBoundingClientRect().top <= ACTIVE_SECTION_OFFSET_PX) {
            nextActiveId = section.id;
          }
        }
      }
      setActiveSectionId(nextActiveId);
    };

    syncScrollState();
    window.addEventListener('scroll', syncScrollState, { passive: true });
    return () => window.removeEventListener('scroll', syncScrollState);
  }, []);

  const handleToggleMask = useCallback(() => {
    const next = !isMasked;
    setIsMasked(next);
    showToast(
      next
        ? '모자이크 모드가 켜졌어요. 샘플 금액이 가려집니다.'
        : '모자이크 모드가 해제됐어요. 샘플 금액이 다시 표시됩니다.',
    );
  }, [isMasked, showToast]);

  const handleScrollTop = useCallback(() => {
    const prefersReduced =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({ top: 0, behavior: prefersReduced ? 'auto' : 'smooth' });
  }, []);

  const handleTopButtonBlur = useCallback(
    (event) => {
      // 버튼이 스크롤로 숨겨지며 포커스가 body로 떨어지는 경우 본문 시작 영역으로 안전 이동합니다.
      if (!showTopButton && !event.relatedTarget && mainRef.current) {
        mainRef.current.focus({ preventScroll: true });
      }
    },
    [showTopButton],
  );

  return (
    <div className="min-h-screen bg-[#f2f4f6] text-[#191f28]">
      <GuideHeader
        activeSectionId={activeSectionId}
        onSelectSection={setActiveSectionId}
      />

      <main ref={mainRef} tabIndex={-1} className="pb-24 outline-none">
        <GuideHero isMasked={isMasked} onToggleMask={handleToggleMask} />
        <GettingStartedSection />
        <FeatureShowcaseSection onNotify={showToast} />
        <FormulaDictionarySection />
        <AdminGuideSection />
        <ConvenienceSection />
        <FaqSection />
      </main>

      <footer className="border-t border-[#e5e8eb] bg-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-8 text-xs text-[#6b7684] sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p className="font-medium text-[#4e5968]">
            AssetManager · 가족 전용 공식 사용 매뉴얼 (가상 샘플 데이터 기반)
          </p>
          <p>검색엔진 수집 차단(noindex) · 비인증 공개 안내 페이지</p>
        </div>
      </footer>

      {/* 플로팅 TOP 버튼 */}
      <button
        type="button"
        aria-label="맨 위로 이동"
        data-visible={showTopButton ? 'true' : 'false'}
        onClick={handleScrollTop}
        onBlur={handleTopButtonBlur}
        className="guide-top-btn fixed bottom-5 right-5 z-40 inline-flex h-11 w-11 items-center justify-center rounded-full border border-[#e5e8eb] bg-white text-[#191f28] shadow-md transition hover:border-[#3182f6] hover:text-[#3182f6] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#3182f6]"
      >
        <ArrowUp className="h-5 w-5" aria-hidden="true" />
      </button>

      {/* 라이브 영역 토스트 알림 (opacity로 제어하여 스크린 리더 알림 유지) */}
      <div
        role="status"
        aria-live="polite"
        className={`pointer-events-none fixed bottom-20 left-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 rounded-xl bg-[#191f28] px-4 py-3 text-center text-sm font-medium text-white shadow-lg transition-opacity duration-200 ${
          toastMessage ? 'opacity-100' : 'opacity-0'
        }`}
      >
        {toastMessage}
      </div>
    </div>
  );
}
