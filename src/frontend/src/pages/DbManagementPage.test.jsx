import { render, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import DbManagementPage from './DbManagementPage';
import { MaskingProvider } from '../contexts/MaskingContext';
import { ToastProvider } from '../contexts/ToastContext';
import { ConfirmProvider } from '../contexts/ConfirmContext';

describe('DbManagementPage', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve([]) })));
  });

  it('고정 최대 폭 제한(max-w-6xl) 없이 가용 폭 전체(w-full)를 사용해야 한다', async () => {
    const { container } = render(
      <ToastProvider>
        <ConfirmProvider>
          <MaskingProvider>
            <DbManagementPage />
          </MaskingProvider>
        </ConfirmProvider>
      </ToastProvider>
    );

    await waitFor(() => {
      const rootContainer = container.firstElementChild;
      expect(rootContainer).not.toBeNull();
      expect(rootContainer.className).not.toContain('max-w-6xl');
      expect(rootContainer.className).toContain('w-full');
    });
  });
});
