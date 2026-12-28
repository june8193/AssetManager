import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import DbManagementPage from './DbManagementPage';
import { MaskingProvider } from '../contexts/MaskingContext';
import { ToastProvider } from '../contexts/ToastContext';
import { ConfirmProvider } from '../contexts/ConfirmContext';

describe('DbManagementPage', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve([]) })));
  });

  it('고정 최대 폭 제한(max-w-6xl) 없이 가용 폭 전체(w-full)를 사용하고 단일 h1 마스터 관리 헤더를 렌더링한다', async () => {
    const { container } = render(
      <ToastProvider>
        <ConfirmProvider>
          <MaskingProvider>
            <DbManagementPage />
          </MaskingProvider>
        </ConfirmProvider>
      </ToastProvider>
    );

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0]).toHaveTextContent('마스터 관리');

    await waitFor(() => {
      const rootContainer = container.firstElementChild;
      expect(rootContainer).not.toBeNull();
      expect(rootContainer.className).not.toContain('max-w-6xl');
      expect(rootContainer.className).toContain('w-full');
    });
  });
});
