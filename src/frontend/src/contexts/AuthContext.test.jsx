import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, act } from '@testing-library/react';
import App from '../App';
import { apiClient } from '../services/apiClient';

vi.mock('../pages/DashboardPage', () => ({
  default: () => <div data-testid="mock-dashboard">DashboardPage</div>,
}));

describe('AuthProvider 및 로그인 게이트 통합', () => {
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
    globalThis.fetch = vi.fn();
  });

  afterEach(() => {
    window.innerWidth = originalInnerWidth;
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  const mockAuthMe = (payload) => {
    globalThis.fetch.mockImplementation(async (url) => {
      if (String(url).includes('/api/auth/me')) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          text: async () => JSON.stringify(payload),
        };
      }
      if (String(url).includes('/api/auth/logout')) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          text: async () => JSON.stringify({ status: 'ok', authenticated: false }),
        };
      }
      return {
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        text: async () => JSON.stringify({}),
      };
    });
  };

  it('미인증 상태(authenticated=false)이면 데스크톱과 모바일 모두 공통 로그인 화면을 렌더링한다', async () => {
    mockAuthMe({ authenticated: false });

    window.innerWidth = 1024;
    const { unmount } = render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('link', { name: /Google 계정으로 로그인/i })).toBeInTheDocument();
    });
    expect(screen.queryByRole('navigation', { name: /메인 메뉴/i })).not.toBeInTheDocument();
    unmount();

    window.innerWidth = 500;
    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole('link', { name: /Google 계정으로 로그인/i })).toBeInTheDocument();
    });
    expect(screen.queryByRole('heading', { name: '자산 현황' })).not.toBeInTheDocument();
  });

  it('401 응답 수신 시 인증 상태를 초기화하여 로그인 화면으로 복귀한다', async () => {
    mockAuthMe({
      authenticated: true,
      email: 'admin@example.com',
      name: '관리자',
      role: 'admin',
      auth_method: 'session',
    });

    window.innerWidth = 1024;
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('navigation', { name: /메인 메뉴/i })).toBeInTheDocument();
    });

    // 이후 보호 API 호출이 401을 반환하는 상황 시뮬레이션
    globalThis.fetch.mockResolvedValueOnce({
      ok: false,
      status: 401,
      statusText: 'Unauthorized',
      headers: new Headers({ 'content-type': 'application/json' }),
      text: async () => JSON.stringify({ detail: '세션이 만료되었습니다.' }),
    });

    await act(async () => {
      await expect(apiClient.get('/api/accounts')).rejects.toMatchObject({ status: 401 });
    });

    await waitFor(() => {
      expect(screen.getByRole('link', { name: /Google 계정으로 로그인/i })).toBeInTheDocument();
    });
    expect(screen.getByText(/세션이 만료되었거나 인증이 필요합니다/i)).toBeInTheDocument();
  });

  it('데스크톱 사이드바 로그아웃 버튼 클릭 시 POST /api/auth/logout 호출 후 로그인 화면으로 전환한다', async () => {
    mockAuthMe({
      authenticated: true,
      email: 'admin@example.com',
      name: '관리자',
      role: 'admin',
      auth_method: 'session',
    });

    window.innerWidth = 1024;
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /로그아웃/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /로그아웃/i }));

    await waitFor(() => {
      expect(screen.getByRole('link', { name: /Google 계정으로 로그인/i })).toBeInTheDocument();
    });
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/auth/logout'),
      expect.objectContaining({ method: 'POST' }),
    );
  });

  it('모바일 설정 화면 로그아웃 버튼 클릭 시 POST /api/auth/logout 호출 후 로그인 화면으로 전환한다', async () => {
    mockAuthMe({
      authenticated: true,
      email: 'admin@example.com',
      name: '관리자',
      role: 'admin',
      auth_method: 'session',
    });

    window.innerWidth = 500;
    window.history.pushState({}, '', '/m/settings');
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /로그아웃/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /로그아웃/i }));

    await waitFor(() => {
      expect(screen.getByRole('link', { name: /Google 계정으로 로그인/i })).toBeInTheDocument();
    });
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/auth/logout'),
      expect.objectContaining({ method: 'POST' }),
    );
  });
});
