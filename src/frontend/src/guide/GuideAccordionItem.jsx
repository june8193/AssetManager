import { ChevronDown } from 'lucide-react';

/**
 * 매뉴얼 전반(수식 사전·관리자 체크리스트·FAQ)에서 재사용하는 네이티브 details/summary 아코디언 항목입니다.
 */
export default function GuideAccordionItem({
  open,
  onToggle,
  summary,
  children,
  className = 'bg-white',
  bodyClassName = 'bg-[#f9fafb]',
}) {
  return (
    <details
      open={open}
      onToggle={onToggle}
      className={`guide-details overflow-hidden rounded-2xl border border-[#e5e8eb] shadow-xs open:border-[#b3c5ff] ${className}`}
    >
      <summary className="flex items-start gap-3 px-4 py-3.5 sm:px-5 sm:py-4">
        <ChevronDown
          className="guide-chevron mt-1 h-4 w-4 shrink-0 text-[#4e5968]"
          aria-hidden="true"
        />
        <div className="min-w-0 flex-1">{summary}</div>
      </summary>
      <div className={`border-t border-[#e5e8eb] px-4 py-4 sm:px-5 ${bodyClassName}`}>
        {children}
      </div>
    </details>
  );
}
