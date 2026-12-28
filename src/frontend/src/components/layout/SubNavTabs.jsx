import React, { useEffect, useRef } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { normalizePathname } from '../../constants/navigation';

/**
 * 페이지 내 하위 라우트를 전환하는 밑줄 스타일 상단 네비게이션 탭 바입니다.
 *
 * 라우트 이동용 내비게이션이므로 WAI-ARIA `tablist` 대신 시맨틱 `<nav>` + `aria-current="page"`를 사용합니다.
 * 가로 폭이 좁을 경우 단일 행 가로 스크롤로 대응하며, 비활성 탭도 동일한 `border-b-2`를 유지해 레이아웃 시프트를 방지합니다.
 *
 * @param {Object} props
 * @param {Array<{ label: string, to: string, end?: boolean }>} props.items - 탭 항목 목록
 * @param {string} [props.ariaLabel='하위 메뉴'] - `<nav>` 접근성 라벨
 * @param {string} [props.className=''] - 추가 Tailwind 클래스
 */
export default function SubNavTabs({
  items,
  ariaLabel = '하위 메뉴',
  className = '',
  ...rest
}) {
  const navRef = useRef(null);
  const { pathname } = useLocation();
  const normalizedPathname = normalizePathname(pathname);
  const hasBorderOverride = /\bborder-b-0\b/.test(className);

  useEffect(() => {
    const activeLink = navRef.current?.querySelector('[aria-current="page"]');
    if (typeof activeLink?.scrollIntoView === 'function') {
      activeLink.scrollIntoView({ block: 'nearest', inline: 'nearest', container: 'nearest' });
    }
  }, [normalizedPathname]);

  return (
    <nav
      ref={navRef}
      aria-label={ariaLabel}
      className={`overflow-x-auto ${hasBorderOverride ? '' : 'border-b border-slate-200/80'} ${className}`.trim()}
      {...rest}
    >
      <ul className="flex min-w-max flex-nowrap items-center gap-1">
        {items.map((item) => {
          const normalizedTo = normalizePathname(item.to);
          const isActive = item.end
            ? normalizedPathname === normalizedTo
            : normalizedPathname === normalizedTo ||
              (normalizedTo === '/'
                ? false
                : normalizedPathname.startsWith(`${normalizedTo}/`));

          return (
            <li key={item.to} className="shrink-0">
              <Link
                to={item.to}
                aria-current={isActive ? 'page' : undefined}
                className={[
                  '-mb-px inline-flex items-center whitespace-nowrap border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors',
                  'focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600 focus-visible:rounded-t-md',
                  isActive
                    ? 'border-blue-600 text-blue-700'
                    : 'border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900',
                ].join(' ')}
              >
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
