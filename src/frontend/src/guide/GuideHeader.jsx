import { ArrowUpRight, Wallet } from 'lucide-react';
import { NAV_SECTIONS } from './guideData.js';

/**
 * 상단 고정 네비게이션 바입니다.
 * 데스크톱에서는 인라인 링크를, 모바일에서는 가로 스크롤 서브내비를 제공합니다.
 */
export default function GuideHeader({ activeSectionId, onSelectSection }) {
  return (
    <header className="sticky top-0 z-40 border-b border-[#e5e8eb] bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4 sm:px-6">
        <a
          href="#top"
          className="flex min-w-0 items-center gap-2.5 text-[#191f28] transition hover:opacity-80"
        >
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[#3182f6] text-white">
            <Wallet className="h-4 w-4" aria-hidden="true" />
          </span>
          <span className="truncate text-sm font-bold tracking-tight sm:text-[15px]">
            AssetManager · 공식 매뉴얼
          </span>
        </a>

        <nav
          aria-label="매뉴얼 주요 섹션"
          className="hidden items-center gap-1 md:flex"
        >
          {NAV_SECTIONS.map((section) => {
            const isActive = activeSectionId === section.id;
            return (
              <a
                key={section.id}
                href={`#${section.id}`}
                aria-current={isActive ? 'location' : undefined}
                onClick={() => onSelectSection?.(section.id)}
                className={`rounded-lg px-3 py-2 text-sm font-medium transition ${
                  isActive
                    ? 'bg-[#e8f3ff] font-semibold text-[#1b64da]'
                    : 'text-[#4e5968] hover:bg-[#f2f4f6] hover:text-[#191f28]'
                }`}
              >
                {section.label}
              </a>
            );
          })}
        </nav>

        <a
          href="/"
          className="inline-flex shrink-0 items-center gap-1 rounded-xl bg-[#3182f6] px-3.5 py-2 text-sm font-semibold text-white transition hover:bg-[#1b64da]"
        >
          앱 열기
          <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
        </a>
      </div>

      {/* 모바일 전용 가로 스크롤 서브내비 */}
      <nav
        aria-label="모바일 섹션 바로가기"
        className="guide-scroll-x border-t border-[#f2f4f6] bg-white px-3 py-2 md:hidden"
      >
        <div className="flex items-center gap-1.5">
          {NAV_SECTIONS.map((section) => {
            const isActive = activeSectionId === section.id;
            return (
              <a
                key={section.id}
                href={`#${section.id}`}
                aria-current={isActive ? 'location' : undefined}
                onClick={() => onSelectSection?.(section.id)}
                className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                  isActive
                    ? 'bg-[#3182f6] text-white'
                    : 'bg-[#f2f4f6] text-[#4e5968] hover:bg-[#e5e8eb]'
                }`}
              >
                {section.label}
              </a>
            );
          })}
        </div>
      </nav>
    </header>
  );
}
