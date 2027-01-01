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

  it('미인증 상태에서 / 진입 시 LoginPage 하단에 정적 매뉴얼 링크(사용법 안내, href="/guide")가 노출되어야 한다', async () => {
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

    const guideLink = screen.getByRole('link', { name: '사용법 안내' });
    expect(guideLink).toHaveAttribute('href', '/guide');
    expect(guideLink.tagName).toBe('A');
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

    const versionBadgeLink = await screen.findByRole('link', { name: /업데이트 내역 \(v/i });
    fireEvent.click(versionBadgeLink);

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
    expect(screen.queryByRole('link', { name: '데이터 관리' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: '시스템' })).not.toBeInTheDocument();
  });

  it('통합 그룹 경로 진입 시 상단 SubNavTabs와 사이드바 메뉴·탭 타이틀이 URL과 1:1로 동기화된다', async () => {
    window.innerWidth = 1024;
    const cases = [
      {
        path: '/performance',
        navLabel: '포트폴리오 분석 하위 메뉴',
        sidebarLabel: '포트폴리오 분석',
        activeTab: '리스크 관리',
        tabs: ['비중 점검', '리스크 관리', '배당 분석', '벤치마크 비교'],
        title: 'AssetManager - 리스크 관리',
      },
      {
        path: '/simulation/compound-interest',
        navLabel: '시뮬레이션 하위 메뉴',
        sidebarLabel: '시뮬레이션',
        activeTab: '복리 계산기',
        tabs: ['자산배분', '복리 계산기'],
        title: 'AssetManager - 복리 계산기',
      },
      {
        path: '/benchmark/compare-returns',
        navLabel: '시장 분석 하위 메뉴',
        sidebarLabel: '시장 분석',
        activeTab: '섹터·수익률 비교',
        tabs: ['지수', '환율', '종목', '섹터·수익률 비교'],
        title: 'AssetManager - 섹터·수익률 비교',
      },
      {
        path: '/db/watchlist-sector',
        navLabel: '데이터 관리 하위 메뉴',
        sidebarLabel: '데이터 관리',
        activeTab: '관심종목·섹터',
        tabs: ['마스터 관리', '스냅샷 생성', '관심종목·섹터'],
        title: 'AssetManager - 관심종목·섹터',
      },
      {
        path: '/connection',
        navLabel: '시스템 하위 메뉴',
        sidebarLabel: '시스템',
        activeTab: 'API 연결',
        tabs: ['환경 설정', 'API 연결', 'DB 탐색기', '시스템 로그'],
        title: 'AssetManager - API 연결',
      },
      {
        path: '/performance/',
        navLabel: '포트폴리오 분석 하위 메뉴',
        sidebarLabel: '포트폴리오 분석',
        activeTab: '리스크 관리',
        tabs: ['비중 점검', '리스크 관리', '배당 분석', '벤치마크 비교'],
        title: 'AssetManager - 리스크 관리',
      },
    ];

    for (const c of cases) {
      window.history.pushState({}, '', c.path);
      const { unmount } = render(<App />);

      const subNav = await screen.findByRole('navigation', { name: c.navLabel });
      expect(subNav, `path=${c.path}`).toHaveClass('max-w-7xl', 'mx-auto');
      expect(subNav.parentElement, `path=${c.path}`).not.toHaveClass('sticky');
      const tabLinks = Array.from(subNav.querySelectorAll('a'));
      expect(tabLinks.map((el) => el.textContent.trim()), `path=${c.path}`).toEqual(c.tabs);

      const activeTab = tabLinks.find((el) => el.getAttribute('aria-current') === 'page');
      expect(activeTab?.textContent.trim(), `path=${c.path}`).toBe(c.activeTab);

      const mainNav = screen.getByRole('navigation', { name: /메인 메뉴/i });
      const activeSidebarLinks = Array.from(mainNav.querySelectorAll('a')).filter(
        (el) => el.getAttribute('aria-current') === 'page',
      );
      expect(activeSidebarLinks.map((el) => el.textContent.trim()), `path=${c.path}`).toEqual([
        c.sidebarLabel,
      ]);
      expect(document.title, `path=${c.path}`).toBe(c.title);

      unmount();
    }
  });

  it('단일 페이지(/, /expenses, /changelog)에서는 상단 SubNavTabs가 표시되지 않는다', async () => {
    window.innerWidth = 1024;
    for (const path of ['/', '/expenses', '/changelog']) {
      window.history.pushState({}, '', path);
      const { unmount } = render(<App />);

      await screen.findByRole('navigation', { name: /메인 메뉴/i });
      expect(screen.queryByRole('navigation', { name: /하위 메뉴/i }), `path=${path}`).not.toBeInTheDocument();
      unmount();
    }
  });

  it('통합 그룹 SubNavTabs 클릭 시 URL과 활성 탭·타이틀이 전환된다', async () => {
    window.innerWidth = 1024;
    window.history.pushState({}, '', '/ratios/check');
    render(<App />);

    const subNav = await screen.findByRole('navigation', { name: '포트폴리오 분석 하위 메뉴' });
    const dividendTab = Array.from(subNav.querySelectorAll('a')).find(
      (el) => el.textContent.trim() === '배당 분석',
    );
    fireEvent.click(dividendTab);

    await waitFor(() => {
      expect(window.location.pathname).toBe('/dividend');
      expect(document.title).toBe('AssetManager - 배당 분석');
    });
    expect(dividendTab).toHaveAttribute('aria-current', 'page');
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

