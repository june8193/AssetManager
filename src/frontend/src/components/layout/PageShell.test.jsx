import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import PageShell from './PageShell';

describe('PageShell', () => {
  it('기본 max-w-7xl, 중앙 정렬, 통일 패딩으로 자식 콘텐츠를 감싼다', () => {
    render(
      <PageShell data-testid="page-shell">
        <p>페이지 본문</p>
      </PageShell>
    );

    const shell = screen.getByTestId('page-shell');
    expect(shell).toHaveClass('max-w-7xl', 'mx-auto', 'w-full', 'min-w-0');
    expect(shell.className).toMatch(/\bpx-\d+/);
    expect(shell.className).toMatch(/\bpy-\d+/);
    expect(screen.getByText('페이지 본문')).toBeInTheDocument();
  });

  it('wide 또는 full maxWidth 옵션으로 폭을 확장하고 추가 className을 병합한다', () => {
    const { rerender } = render(
      <PageShell maxWidth="wide" className="custom-gap" data-testid="page-shell">
        <p>넓은 화면</p>
      </PageShell>
    );

    let shell = screen.getByTestId('page-shell');
    expect(shell).toHaveClass('max-w-[1600px]', 'custom-gap');
    expect(shell).not.toHaveClass('max-w-7xl');

    rerender(
      <PageShell maxWidth="full" data-testid="page-shell">
        <p>풀폭 화면</p>
      </PageShell>
    );

    shell = screen.getByTestId('page-shell');
    expect(shell).toHaveClass('max-w-full');
    expect(shell).not.toHaveClass('max-w-7xl');
  });
});
