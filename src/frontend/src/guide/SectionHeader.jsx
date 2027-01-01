/**
 * 매뉴얼 각 섹션의 공통 상단 제목 블록입니다.
 */
export default function SectionHeader({ eyebrow, headingId, title, description, icon: Icon }) {
  return (
    <div className="max-w-2xl">
      <p className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#3182f6]">
        {Icon && <Icon className="h-3.5 w-3.5" aria-hidden="true" />}
        {eyebrow}
      </p>
      <h2
        id={headingId}
        className="guide-balance mt-1.5 text-2xl font-extrabold tracking-tight text-[#191f28] sm:text-3xl"
      >
        {title}
      </h2>
      {description && (
        <p className="mt-2 text-[15px] leading-relaxed text-[#4e5968]">{description}</p>
      )}
    </div>
  );
}
