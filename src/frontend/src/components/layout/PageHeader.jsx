import React from 'react';

/**
 * PC 웹 페이지 공통 상단 헤더 컴포넌트입니다.
 *
 * 단일 `<h1>`, 간결한 보조 설명, 우측 액션 슬롯, 하단 `1px` 구분선을 제공합니다.
 *
 * @param {Object} props
 * @param {string} props.title - 페이지 제목 (단일 `<h1>`)
 * @param {React.ReactNode} [props.description] - 제목 하단 보조 설명
 * @param {React.ReactNode} [props.actions] - 우측 액션 버튼 슬롯
 * @param {string} [props.className=''] - 추가 Tailwind 클래스
 */
export default function PageHeader({
  title,
  description,
  actions,
  className = '',
  ...rest
}) {
  return (
    <header
      className={`flex flex-col gap-3 border-b border-slate-200/80 pb-5 sm:flex-row sm:items-end sm:justify-between ${className}`.trim()}
      {...rest}
    >
      <div className="min-w-0">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">
          {title}
        </h1>
        {description && (
          <p className="mt-1 text-sm text-slate-500">{description}</p>
        )}
      </div>
      {actions && (
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {actions}
        </div>
      )}
    </header>
  );
}
