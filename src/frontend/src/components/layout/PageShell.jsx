import React from 'react';

const MAX_WIDTH_CLASSES = {
  '7xl': 'max-w-7xl',
  wide: 'max-w-[1600px]',
  full: 'max-w-full',
};

/**
 * PC 웹 페이지 공통 최대 폭·중앙 정렬·여백을 제공하는 레이아웃 컨테이너입니다.
 *
 * @param {Object} props
 * @param {'7xl'|'wide'|'full'} [props.maxWidth='7xl'] - 최대 폭 프리셋 (기본값: '7xl')
 * @param {string} [props.className=''] - 추가 Tailwind 클래스
 * @param {React.ReactNode} props.children - 페이지 본문
 */
export default function PageShell({
  maxWidth = '7xl',
  className = '',
  children,
  ...rest
}) {
  const maxWidthClass = MAX_WIDTH_CLASSES[maxWidth] || MAX_WIDTH_CLASSES['7xl'];

  return (
    <div
      className={`mx-auto w-full min-w-0 px-6 py-6 md:px-8 md:py-7 space-y-6 ${maxWidthClass} ${className}`.trim()}
      {...rest}
    >
      {children}
    </div>
  );
}
