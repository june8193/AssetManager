import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen } from '@testing-library/react';

let resolveChangelogPage;
const delayedChangelogModule = new Promise((resolve) => {
  resolveChangelogPage = resolve;
});

vi.mock('./pages/ChangelogPage', () => delayedChangelogModule);

import App from './App';

describe('App 지연 로딩 Suspense 폴백', () => {
  let originalInnerWidth;
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    originalInnerWidth = window.innerWidth;
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: false,
      media: query,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));
    globalThis.fetch = vi.fn().mockImplementation(async (url) => {
      if (String(url).includes('/api/auth/me')) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          text: async () => JSON.stringify({
            authenticated: true,
            email: 'admin@example.com',
            role: 'admin',
            auth_method: 'session',
          }),
        };
      }
      return new Promise(() => {});
    });
  });

  afterEach(() => {
    window.innerWidth = originalInnerWidth;
    window.history.pushState({}, '', '/');
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it('지연 로딩 라우트 청크가 로드되는 동안 사이드바를 유지한 채 Suspense 로딩 폴백이 표시된 뒤 화면이 렌더링되어야 한다', async () => {
    window.innerWidth = 1024;
    window.history.pushState({}, '', '/changelog');

    render(<App />);

    expect(await screen.findByRole('status')).toHaveTextContent(/화면을 불러오는 중/i);
    expect(screen.getByRole('navigation', { name: /메인 메뉴/i })).toBeInTheDocument();

    resolveChangelogPage({ default: () => <h1>지연 로드된 업데이트 페이지</h1> });

    expect(
      await screen.findByRole('heading', { name: '지연 로드된 업데이트 페이지' }),
    ).toBeInTheDocument();
  });
});
