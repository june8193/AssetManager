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

    const profileTrigger = await screen.findByRole('button', { name: /프로필 메뉴/i });
    fireEvent.click(profileTrigger);

    const logoutButton = await screen.findByRole('button', { name: /로그아웃/i });
    fireEvent.click(logoutButton);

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

  function mockDevRoleSwitcherFetch(calledUrls = []) {
    let currentRole = 'admin';
    globalThis.fetch.mockImplementation(async (url, options = {}) => {
      const urlStr = String(url);
      calledUrls.push(urlStr);
      if (urlStr.includes('/api/auth/me')) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          text: async () => JSON.stringify({
            authenticated: true,
            email: 'dev@local.test',
            name: 'Developer',
            role: currentRole,
            auth_method: 'dev_bypass',
            dev_role_switcher_enabled: true,
          }),
        };
      }
      if (urlStr.includes('/api/auth/dev/role') && options.method === 'POST') {
        const body = JSON.parse(options.body);
        currentRole = body.role;
        return {
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          text: async () => JSON.stringify({
            status: 'ok',
            role: currentRole,
            dev_role_switcher_enabled: true,
          }),
        };
      }
      return {
        ok: true,
        status: 200,
        headers: new Headers({ 'content-type': 'application/json' }),
        text: async () => JSON.stringify({ status: 'ok' }),
      };
    });
  }

  it('dev_role_switcher_enabled=true일 때 원클릭 역할 전환기로 Admin↔Viewer 전환 시 사이드바 메뉴가 즉시 반영된다', async () => {
    mockDevRoleSwitcherFetch();

    window.innerWidth = 1024;
    window.history.pushState({}, '', '/');
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('link', { name: '데이터 관리' })).toBeInTheDocument();
      expect(screen.getByRole('link', { name: '시스템' })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /프로필 메뉴/i }));
    const switcherBtn = await screen.findByRole('button', { name: /Viewer로 전환/i });
    fireEvent.click(switcherBtn);

    await waitFor(() => {
      expect(screen.queryByRole('link', { name: '데이터 관리' })).not.toBeInTheDocument();
      expect(screen.queryByRole('link', { name: '시스템' })).not.toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /프로필 메뉴/i }));
    expect(await screen.findByRole('button', { name: /Admin으로 전환/i })).toBeInTheDocument();
  });

  it('dev_role_switcher_enabled=false일 때 역할 전환기를 표시하지 않는다', async () => {
    mockAuthMe({
      authenticated: true,
      email: 'admin@example.com',
      name: '운영 관리자',
      role: 'admin',
      auth_method: 'session',
      dev_role_switcher_enabled: false,
    });

    window.innerWidth = 1024;
    window.history.pushState({}, '', '/');
    render(<App />);

    const profileTrigger = await screen.findByRole('button', { name: /프로필 메뉴/i });
    fireEvent.click(profileTrigger);
    expect(await screen.findByRole('button', { name: /로그아웃/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Viewer로 전환/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Admin으로 전환/i })).not.toBeInTheDocument();
  });

  it('Viewer 역할일 때 비허용 URL(/system/settings, /db) 직접 접근 시 대시보드(/)로 리다이렉트된다', async () => {
    mockAuthMe({
      authenticated: true,
      email: 'viewer@example.com',
      name: '가족 뷰어',
      role: 'viewer',
      auth_method: 'session',
      dev_role_switcher_enabled: false,
    });

    window.innerWidth = 1024;
    window.history.pushState({}, '', '/system/settings');
    render(<App />);

    await waitFor(() => {
      expect(window.location.pathname).toBe('/');
    });
    expect(screen.queryByRole('link', { name: '데이터 관리' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: '시스템' })).not.toBeInTheDocument();
  });

  it('모바일 설정 화면에서 dev_role_switcher_enabled=true일 때 역할 전환기가 동작하고 Viewer는 /api/health로 헬스체크한다', async () => {
    const calledUrls = [];
    mockDevRoleSwitcherFetch(calledUrls);

    window.innerWidth = 500;
    window.history.pushState({}, '', '/m/settings');
    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Viewer로 전환/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Viewer로 전환/i }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Admin으로 전환/i })).toBeInTheDocument();
    });
    expect(calledUrls.some((u) => u.includes('/api/health'))).toBe(true);
  });
});
