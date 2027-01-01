import { useCallback, useRef } from 'react';

/**
 * 키보드 좌/우/Home/End 이동 및 선택 탭 가시 영역 스크롤을 지원하는 공통 탭 목록입니다.
 * 색상 외 하단 선(.guide-tab[aria-selected="true"]::after)으로 선택 상태를 표시합니다.
 */
export default function GuideTablist({
  ariaLabel,
  tabs,
  activeId,
  onSelect,
  idPrefix,
  className = '',
}) {
  const tabRefs = useRef(new Map());

  const selectAndFocus = useCallback(
    (tabId) => {
      onSelect(tabId);
      const node = tabRefs.current.get(tabId);
      if (node) {
        node.focus();
        node.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
      }
    },
    [onSelect],
  );

  const handleKeyDown = useCallback(
    (event, currentIndex) => {
      const lastIndex = tabs.length - 1;
      let nextIndex = null;
      if (event.key === 'ArrowRight') {
        nextIndex = currentIndex === lastIndex ? 0 : currentIndex + 1;
      } else if (event.key === 'ArrowLeft') {
        nextIndex = currentIndex === 0 ? lastIndex : currentIndex - 1;
      } else if (event.key === 'Home') {
        nextIndex = 0;
      } else if (event.key === 'End') {
        nextIndex = lastIndex;
      }
      if (nextIndex !== null) {
        event.preventDefault();
        selectAndFocus(tabs[nextIndex].id);
      }
    },
    [tabs, selectAndFocus],
  );

  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={`guide-scroll-x flex border-b border-[#e5e8eb] ${className}`}
    >
      {tabs.map((tab, index) => {
        const isSelected = tab.id === activeId;
        return (
          <button
            key={tab.id}
            ref={(el) => {
              if (el) {
                tabRefs.current.set(tab.id, el);
              } else {
                tabRefs.current.delete(tab.id);
              }
            }}
            type="button"
            role="tab"
            id={`${idPrefix}-tab-${tab.id}`}
            aria-selected={isSelected}
            tabIndex={isSelected ? 0 : -1}
            onClick={() => onSelect(tab.id)}
            onKeyDown={(event) => handleKeyDown(event, index)}
            className={`guide-tab shrink-0 whitespace-nowrap px-4 py-3 text-sm transition focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[#3182f6] ${
              isSelected
                ? 'font-bold text-[#1b64da]'
                : 'font-medium text-[#4e5968] hover:text-[#191f28]'
            }`}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
