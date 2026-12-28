import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import PageHeader from './PageHeader';

describe('PageHeader', () => {
  it('단일 h1 제목, 보조 설명, 우측 액션 슬롯, 하단 1px 보더를 렌더링한다', () => {
    render(
      <PageHeader
        title="포트폴리오 분석"
        description="보유 자산의 비중과 성과를 점검합니다."
        actions={<button type="button">새로고침</button>}
        data-testid="page-header"
      />
    );

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0]).toHaveTextContent('포트폴리오 분석');
    expect(screen.getByText('보유 자산의 비중과 성과를 점검합니다.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '새로고침' })).toBeInTheDocument();

    const header = screen.getByTestId('page-header');
    expect(header.tagName).toBe('HEADER');
    expect(header).toHaveClass('border-b');
  });

  it('description과 actions가 없을 때 불필요한 빈 요소 없이 제목만 깔끔하게 렌더링한다', () => {
    render(<PageHeader title="대시보드" data-testid="page-header" />);

    expect(screen.getByRole('heading', { level: 1, name: '대시보드' })).toBeInTheDocument();
    const header = screen.getByTestId('page-header');
    expect(header.querySelector('p')).toBeNull();
    expect(header.querySelector('button')).toBeNull();
  });
});
