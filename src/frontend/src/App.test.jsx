import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import App from './App';

describe('App 적응형 레이아웃 분기', () => {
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
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it('데스크톱 너비(1024px)에서는 사이드바(Desktop Navigation)가 렌더링되어야 한다', async () => {
    window.innerWidth = 1024;
    render(<App />);

    // 데스크톱 사이드바 네비게이션 확인
    await waitFor(() => {
      expect(screen.getByRole('navigation', { name: /메인 메뉴/i })).toBeInTheDocument();
    });
    // 모바일 탭바는 렌더링되지 않아야 함
    expect(screen.queryByRole('link', { name: /자산 조회/i })).not.toBeInTheDocument();
  });

  it('모바일 너비(500px)에서는 MobileLayout(단일 헤더 + 하단 5탭바)이 렌더링되어야 한다', async () => {
    window.innerWidth = 500;
    render(<App />);

    // 모바일 단일 헤더 및 하단 5탭 바 확인
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: '자산 현황' })).toBeInTheDocument();
    });
    expect(screen.getByRole('link', { name: /환경 설정/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^홈$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^자산$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^지출$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^시장$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^비중$/i })).toBeInTheDocument();

    // 데스크톱 사이드바는 렌더링되지 않아야 함
    expect(screen.queryByRole('navigation', { name: /메인 메뉴/i })).not.toBeInTheDocument();
  });

  it('모바일 모드 기본 진입 시 MobileDashboardPage(로딩 스켈레톤/대시보드 뷰)가 렌더링되어야 한다', async () => {
    window.innerWidth = 500;
    render(<App />);

    // MobileDashboardPage의 초기 로딩 스켈레톤 확인
    await waitFor(() => {
      expect(screen.getByText(/자산 데이터를 불러오는 중/i)).toBeInTheDocument();
    });
  });
});

