import { useMemo, useRef, useState } from 'react';
import { ChevronDown, ChevronsUpDown, Search, X } from 'lucide-react';
import { FORMULA_CATEGORIES, FORMULA_ENTRIES } from './guideData.js';

/**
 * 실제 코드 구현 기준 계산 방식 & 지표 사전 섹션입니다.
 * 카테고리 필터, 실시간 키워드 검색, 빈 결과 안내, 접이식 아코디언 및 전체 펼치기/접기를 제공합니다.
 */
export default function FormulaDictionarySection() {
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [openIds, setOpenIds] = useState(() => new Set());
  const detailsContainerRef = useRef(null);

  const categoryCounts = useMemo(() => {
    const counts = { all: FORMULA_ENTRIES.length };
    for (const entry of FORMULA_ENTRIES) {
      counts[entry.category] = (counts[entry.category] || 0) + 1;
    }
    return counts;
  }, []);

  const filteredEntries = useMemo(() => {
    const normalizedQuery = searchQuery.trim().toLowerCase();
    return FORMULA_ENTRIES.filter((entry) => {
      if (selectedCategory !== 'all' && entry.category !== selectedCategory) {
        return false;
      }
      if (!normalizedQuery) {
        return true;
      }
      const haystack = [
        entry.title,
        entry.categoryLabel,
        entry.summary,
        entry.formula,
        entry.parameters.join(' '),
        entry.caveats,
        entry.sourceRef,
        entry.keywords.join(' '),
      ]
        .join(' ')
        .toLowerCase();
      return haystack.includes(normalizedQuery);
    });
  }, [selectedCategory, searchQuery]);

  const allExpanded =
    filteredEntries.length > 0 && filteredEntries.every((entry) => openIds.has(entry.id));

  const handleToggleItem = (id, isOpen) => {
    setOpenIds((prev) => {
      const next = new Set(prev);
      if (isOpen) {
        next.add(id);
      } else {
        next.delete(id);
      }
      return next;
    });
  };

  const handleToggleAll = () => {
    setOpenIds((prev) => {
      const next = new Set(prev);
      if (allExpanded) {
        for (const entry of filteredEntries) {
          next.delete(entry.id);
        }
      } else {
        for (const entry of filteredEntries) {
          next.add(entry.id);
        }
      }
      return next;
    });
  };

  const handleResetFilters = () => {
    setSelectedCategory('all');
    setSearchQuery('');
  };

  return (
    <section
      id="formulas"
      aria-labelledby="formulas-heading"
      className="guide-section-anchor mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16"
    >
      <div className="max-w-2xl">
        <p className="text-xs font-bold uppercase tracking-wider text-[#3182f6]">
          Formula Dictionary
        </p>
        <h2
          id="formulas-heading"
          className="guide-balance mt-1.5 text-2xl font-extrabold tracking-tight text-[#191f28] sm:text-3xl"
        >
          계산 방식 &amp; 지표 사전
        </h2>
        <p className="mt-2 text-[15px] leading-relaxed text-[#4e5968]">
          앱 화면의 수치가 어떻게 계산되는지 헷갈릴 때 찾아보세요. 실제 백엔드·프론트엔드 코드를
          직접 대조해 10가지 핵심 수식과 상수를 정리했어요.
        </p>
      </div>

      {/* 필터·검색 바 */}
      <div className="mt-6 rounded-3xl border border-[#e5e8eb] bg-white p-4 shadow-xs sm:p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div
            className="flex flex-wrap gap-2"
            role="group"
            aria-label="수식 카테고리 필터"
          >
            {FORMULA_CATEGORIES.map((category) => {
              const isSelected = selectedCategory === category.id;
              return (
                <button
                  key={category.id}
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => setSelectedCategory(category.id)}
                  className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition sm:text-sm ${
                    isSelected
                      ? 'border-[#3182f6] bg-[#3182f6] text-white'
                      : 'border-[#e5e8eb] bg-[#f9fafb] text-[#4e5968] hover:border-[#b3c5ff] hover:text-[#191f28]'
                  }`}
                >
                  {category.label}{' '}
                  <span className={isSelected ? 'text-[#dbe1ff]' : 'text-[#8b95a1]'}>
                    {categoryCounts[category.id] || 0}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2">
            <div className="relative flex-1 lg:w-64 lg:flex-none">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#8b95a1]"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="계산 방식 검색"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="키워드 검색 (예: MDD, VIX, 252)"
                className="w-full rounded-xl border border-[#e5e8eb] bg-[#f9fafb] py-2 pl-9 pr-8 text-sm text-[#191f28] placeholder:text-[#8b95a1] focus:border-[#3182f6] focus:bg-white focus:outline-none"
              />
              {searchQuery && (
                <button
                  type="button"
                  aria-label="검색어 지우기"
                  onClick={() => setSearchQuery('')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full p-1 text-[#8b95a1] hover:bg-[#e5e8eb] hover:text-[#191f28]"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              )}
            </div>

            {filteredEntries.length > 0 && (
              <button
                type="button"
                aria-expanded={allExpanded}
                onClick={handleToggleAll}
                className="inline-flex shrink-0 items-center gap-1 rounded-xl border border-[#e5e8eb] bg-white px-3 py-2 text-xs font-semibold text-[#4e5968] transition hover:bg-[#f2f4f6] hover:text-[#191f28]"
              >
                <ChevronsUpDown className="h-3.5 w-3.5" aria-hidden="true" />
                {allExpanded ? '모두 접기' : '모두 펼치기'}
              </button>
            )}
          </div>
        </div>

        <p className="mt-4 text-xs font-medium text-[#6b7684]">
          검색 결과 <strong className="text-[#191f28]">{filteredEntries.length}</strong> /{' '}
          {FORMULA_ENTRIES.length}개 항목
        </p>

        {/* 아코디언 목록 또는 빈 결과 안내 */}
        {filteredEntries.length === 0 ? (
          <div className="mt-4 rounded-2xl border border-dashed border-[#d1d6db] bg-[#f9fafb] px-4 py-10 text-center">
            <p className="text-sm font-bold text-[#191f28]">일치하는 계산 방식이 없어요.</p>
            <p className="mt-1 text-xs text-[#6b7684]">
              다른 키워드로 검색하거나 카테고리를 전체로 되돌려 보세요.
            </p>
            <button
              type="button"
              onClick={handleResetFilters}
              className="mt-4 inline-flex items-center rounded-xl bg-[#3182f6] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#1b64da]"
            >
              검색·필터 초기화
            </button>
          </div>
        ) : (
          <div ref={detailsContainerRef} className="mt-4 space-y-2.5">
            {filteredEntries.map((entry) => {
              const isOpen = openIds.has(entry.id);
              return (
                <details
                  key={entry.id}
                  open={isOpen}
                  onToggle={(event) => handleToggleItem(entry.id, event.currentTarget.open)}
                  className="guide-details overflow-hidden rounded-2xl border border-[#e5e8eb] bg-[#f9fafb] open:border-[#b3c5ff] open:bg-white"
                >
                  <summary className="flex items-start justify-between gap-3 px-4 py-3.5 sm:px-5 sm:py-4">
                    <div className="flex min-w-0 items-start gap-2.5">
                      <ChevronDown
                        className="guide-chevron mt-1 h-4 w-4 shrink-0 text-[#4e5968]"
                        aria-hidden="true"
                      />
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="inline-flex rounded-md bg-[#e8f3ff] px-2 py-0.5 text-[11px] font-semibold text-[#1b64da]">
                            {entry.categoryLabel}
                          </span>
                          <span className="text-sm font-bold text-[#191f28] sm:text-[15px]">
                            {entry.title}
                          </span>
                        </div>
                        <p className="mt-1 text-xs leading-relaxed text-[#4e5968] sm:text-[13px]">
                          {entry.summary}
                        </p>
                      </div>
                    </div>
                  </summary>

                  <div className="space-y-4 border-t border-[#e5e8eb] px-4 py-4 sm:px-5">
                    <div>
                      <p className="text-xs font-bold text-[#3182f6]">
                        코드 기준 수식 · 판정식
                      </p>
                      <pre className="guide-scroll-x mt-1.5 rounded-xl bg-[#191f28] px-4 py-3 text-xs leading-relaxed text-[#f2f4f6] sm:text-[13px]">
                        <code>{entry.formula}</code>
                      </pre>
                    </div>

                    <div>
                      <p className="text-xs font-bold text-[#191f28]">주요 파라미터 · 상수</p>
                      <ul className="mt-1.5 space-y-1.5 text-xs leading-relaxed text-[#4e5968] sm:text-[13px]">
                        {entry.parameters.map((param) => (
                          <li key={param} className="flex items-start gap-2">
                            <span
                              className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#3182f6]"
                              aria-hidden="true"
                            />
                            <span>{param}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div className="rounded-xl bg-[#f2f4f6] p-3.5 text-xs leading-relaxed text-[#4e5968]">
                      <p className="font-bold text-[#191f28]">해석 · 주의점</p>
                      <p className="mt-1">{entry.caveats}</p>
                      <p className="mt-2 text-[11px] font-medium text-[#6b7684]">
                        참조 코드: <code>{entry.sourceRef}</code>
                      </p>
                    </div>
                  </div>
                </details>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
