import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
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
    window.history.pushState({}, '', '/');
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
    expect(screen.getByRole('link', { name: /^관리$/i })).toBeInTheDocument();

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

  it('미인증 상태에서 / 진입 시 LoginPage 하단에 개인정보처리방침 및 서비스 약관 링크가 렌더링되어야 한다', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/json' }),
      text: async () => JSON.stringify({ authenticated: false }),
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole('link', { name: 'Google 계정으로 로그인' })).toBeInTheDocument();
    });

    expect(screen.getByRole('link', { name: '개인정보처리방침' })).toHaveAttribute('href', '/privacy');
    expect(screen.getByRole('link', { name: '서비스 약관' })).toHaveAttribute('href', '/terms');
  });

  it('인증 로딩 중이거나 미인증 상태여도 /privacy 경로는 인증 화면 없이 개인정보처리방침을 렌더링해야 한다', async () => {
    globalThis.fetch = vi.fn().mockImplementation(() => new Promise(() => {}));
    window.history.pushState({}, '', '/privacy');

    render(<App />);

    expect(
      await screen.findByRole('heading', { level: 1, name: '개인정보처리방침' }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/인증 상태 확인 중/i)).not.toBeInTheDocument();
  });

  it('미인증 상태에서 /terms 경로는 로그인 화면 없이 서비스 약관을 렌더링해야 한다', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/json' }),
      text: async () => JSON.stringify({ authenticated: false }),
    });
    window.history.pushState({}, '', '/terms');

    render(<App />);

    expect(
      await screen.findByRole('heading', { level: 1, name: '서비스 약관' }),
    ).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Google 계정으로 로그인' })).not.toBeInTheDocument();
  });

  it('모바일 너비(500px)에서 /m/changelog 진입 시 리다이렉트 없이 업데이트 내역 헤더와 페이지가 렌더링되고 탭 타이틀이 갱신되어야 한다', async () => {
    window.innerWidth = 500;
    window.history.pushState({}, '', '/m/changelog');

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText('릴리즈 노트')).toBeInTheDocument();
    });

    expect(screen.getByRole('heading', { name: '업데이트 내역' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /뒤로 가기/i })).toBeInTheDocument();
    expect(document.title).toBe('AssetManager - 업데이트 내역');
  });

  it('데스크톱 사이드바 및 모바일 하단 탭에서 지연 로딩 라우트로 정상 전환된다', async () => {
    window.innerWidth = 1024;
    window.history.pushState({}, '', '/');
    const { unmount } = render(<App />);

    const changelogLink = await screen.findByRole('link', { name: '업데이트 내역' });
    fireEvent.click(changelogLink);

    await waitFor(() => {
      expect(window.location.pathname).toBe('/changelog');
      expect(document.title).toBe('AssetManager - 업데이트 내역');
    });
    expect(await screen.findByRole('heading', { name: /업데이트 내역/i })).toBeInTheDocument();
    unmount();

    window.innerWidth = 500;
    window.history.pushState({}, '', '/');
    render(<App />);

    const assetsTab = await screen.findByRole('link', { name: /^자산$/i });
    fireEvent.click(assetsTab);

    await waitFor(() => {
      expect(window.location.pathname).toBe('/m/assets');
    });
    expect(await screen.findByRole('heading', { name: '보유 자산' })).toBeInTheDocument();
    expect(await screen.findByText(/자산 데이터를 불러오는 중/i)).toBeInTheDocument();
  });

  it('Viewer 역할로 관리자 전용 경로(/db) 직접 진입 시 데스크톱 대시보드(/)로 리다이렉트된다', async () => {
    globalThis.fetch = vi.fn().mockImplementation(async (url) => {
      if (String(url).includes('/api/auth/me')) {
        return {
          ok: true,
          status: 200,
          headers: new Headers({ 'content-type': 'application/json' }),
          text: async () => JSON.stringify({
            authenticated: true,
            email: 'viewer@example.com',
            role: 'viewer',
            auth_method: 'session',
          }),
        };
      }
      return new Promise(() => {});
    });

    window.innerWidth = 1024;
    window.history.pushState({}, '', '/db');
    render(<App />);

    await waitFor(() => {
      expect(window.location.pathname).toBe('/');
    });
    expect(await screen.findByRole('navigation', { name: /메인 메뉴/i })).toBeInTheDocument();
    expect(screen.queryByText('DB 관리')).not.toBeInTheDocument();
  });

  it('데스크톱 레이아웃에 단일 main 랜드마크와 본문 바로가기 스킵 링크가 존재한다', async () => {
    window.innerWidth = 1024;
    window.history.pushState({}, '', '/');
    render(<App />);

    await screen.findByText('자산 데이터를 분석 중입니다...');

    const mains = screen.getAllByRole('main');
    expect(mains).toHaveLength(1);
    expect(mains[0]).toHaveAttribute('id', 'main-content');
    expect(mains[0]).toHaveAttribute('tabindex', '-1');

    const skipLink = screen.getByRole('link', { name: '본문 바로가기' });
    expect(skipLink).toHaveAttribute('href', '#main-content');
    expect(skipLink).toHaveClass('visually-hidden');

    // 앱 쉘 컨테이너가 정적 h-screen 대신 동적 뷰포트 h-dvh를 사용한다
    expect(mains[0].parentElement).toHaveClass('h-dvh');
    expect(mains[0].parentElement).not.toHaveClass('h-screen');
  });

  it('인증 로딩 화면과 로그인 화면이 정적 min-h-screen 대신 동적 뷰포트 min-h-dvh를 사용한다', async () => {
    globalThis.fetch = vi.fn().mockImplementation(() => new Promise(() => {}));
    const { unmount } = render(<App />);

    const loadingText = await screen.findByText('인증 상태 확인 중...');
    expect(loadingText).toHaveClass('min-h-dvh');
    expect(loadingText).not.toHaveClass('min-h-screen');
    unmount();

    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      headers: new Headers({ 'content-type': 'application/json' }),
      text: async () => JSON.stringify({ authenticated: false }),
    });
    render(<App />);

    const loginHeading = await screen.findByRole('heading', { name: 'AssetManager' });
    const loginShell = loginHeading.closest('.min-h-dvh');
    expect(loginShell).toBeInTheDocument();
    expect(document.querySelector('.min-h-screen')).toBeNull();
  });

  it('앱 루트에 전역 Toast 알림 영역(region)이 연결되어 있다', async () => {
    window.innerWidth = 1024;
    render(<App />);

    await screen.findByRole('navigation', { name: /메인 메뉴/i });
    expect(screen.getByRole('region', { name: '알림' })).toBeInTheDocument();
  });
});

