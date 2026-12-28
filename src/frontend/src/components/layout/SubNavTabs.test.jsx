import React from 'react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect } from 'vitest';
import SubNavTabs from './SubNavTabs';

const SAMPLE_TABS = [
  { label: '마스터 관리', to: '/db', end: true },
  { label: '스냅샷 생성', to: '/db/snapshots/new' },
  { label: '관심종목·섹터', to: '/db/watchlist-sector' },
];

describe('SubNavTabs', () => {
  it('nav 랜드마크 안에서 밑줄 탭 링크를 가로 스크롤 가능한 단일 행으로 렌더링한다', () => {
    render(
      <MemoryRouter initialEntries={['/db/snapshots/new']}>
        <SubNavTabs items={SAMPLE_TABS} ariaLabel="데이터 관리 하위 메뉴" />
      </MemoryRouter>
    );

    const nav = screen.getByRole('navigation', { name: '데이터 관리 하위 메뉴' });
    expect(nav).toHaveClass('overflow-x-auto', 'border-b');
    expect(nav.querySelector('[role="tablist"]')).toBeNull();

    const links = screen.getAllByRole('link');
    expect(links).toHaveLength(3);
    expect(links[0]).toHaveAttribute('href', '/db');
    expect(links[1]).toHaveAttribute('href', '/db/snapshots/new');
    expect(links[2]).toHaveAttribute('href', '/db/watchlist-sector');
  });

  it('현재 라우트와 일치하는 탭에만 aria-current="page"와 활성 밑줄을 부여한다', () => {
    const { rerender } = render(
      <MemoryRouter initialEntries={['/db']}>
        <SubNavTabs items={SAMPLE_TABS} ariaLabel="데이터 관리" />
      </MemoryRouter>
    );

    expect(screen.getByRole('link', { name: '마스터 관리' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: '스냅샷 생성' })).not.toHaveAttribute('aria-current');
    expect(screen.getByRole('link', { name: '관심종목·섹터' })).not.toHaveAttribute('aria-current');

    rerender(
      <MemoryRouter initialEntries={['/db/snapshots/new']} key="snapshots">
        <SubNavTabs items={SAMPLE_TABS} ariaLabel="데이터 관리" />
      </MemoryRouter>
    );

    expect(screen.getByRole('link', { name: '마스터 관리' })).not.toHaveAttribute('aria-current');
    expect(screen.getByRole('link', { name: '스냅샷 생성' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: '관심종목·섹터' })).not.toHaveAttribute('aria-current');

    // 비활성 탭도 레이아웃 시프트 방지를 위해 동일한 border-b-2 높이를 유지한다
    expect(screen.getByRole('link', { name: '스냅샷 생성' })).toHaveClass('border-b-2');
    expect(screen.getByRole('link', { name: '마스터 관리' })).toHaveClass('border-b-2', 'border-transparent');
  });
});
