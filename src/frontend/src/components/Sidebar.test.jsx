import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import Sidebar from './Sidebar';
import { MaskingProvider } from '../contexts/MaskingContext';
import { AuthProvider } from '../contexts/AuthContext';
import { installFakeFetch } from '../test/fakeHttp';

const SIDEBAR_STORAGE_KEY = 'assetmanager.sidebar.collapsed';

/**
 * 슬림 사이드바(A안) 컴포넌트 테스트
 */
describe('Sidebar Component', () => {
  let fakeHttp;

  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    fakeHttp?.restore();
    fakeHttp = null;
    window.localStorage.clear();
  });

  const renderSidebar = ({ initialEntries = ['/'], auth = false } = {}) => {
    if (auth) {
      return render(
        <MemoryRouter initialEntries={initialEntries}>
          <AuthProvider>
            <MaskingProvider>
              <Sidebar />
            </MaskingProvider>
          </AuthProvider>
        </MemoryRouter>
      );
    }

    return render(
      <MemoryRouter initialEntries={initialEntries}>
        <MaskingProvider>
          <Sidebar />
        </MaskingProvider>
      </MemoryRouter>
    );
  };

  it('로고와 /changelog로 연결되는 버전 배지가 중첩 없이 나란히 렌더링되어야 한다', () => {
    renderSidebar();

    const logoLink = screen.getByRole('link', { name: 'AssetManager' });
    expect(logoLink).toHaveAttribute('href', '/');

    const versionBadge = screen.getByRole('link', { name: /업데이트 내역 \(v/i });
    expect(versionBadge).toHaveAttribute('href', '/changelog');
    expect(versionBadge.textContent).toMatch(/^v\d+\.\d+\.\d+/);
    expect(logoLink.contains(versionBadge)).toBe(false);
  });

  it('Admin 계정에서 4개 섹션·7개 메뉴가 아코디언 없이 지정된 순서와 링크로 렌더링되어야 한다', () => {
    renderSidebar();

    const nav = screen.getByRole('navigation', { name: '메인 메뉴' });
    const sectionLabels = Array.from(nav.querySelectorAll('[data-sidebar-section-label]')).map(
      (el) => el.textContent.trim()
    );
    expect(sectionLabels).toEqual(['자산 · 가계', '포트폴리오', '시장', '관리']);

    // 아코디언 버튼이 없고 모든 메뉴가 링크로 렌더링된다
    expect(within(nav).queryAllByRole('button')).toHaveLength(0);

    const links = within(nav).getAllByRole('link');
    expect(links.map((el) => [el.textContent.trim(), el.getAttribute('href')])).toEqual([
      ['대시보드', '/'],
      ['지출 관리', '/expenses'],
      ['포트폴리오 분석', '/ratios/check'],
      ['시뮬레이션', '/simulation/asset-allocation'],
      ['시장 분석', '/market/analysis'],
      ['데이터 관리', '/db'],
      ['시스템', '/system/settings'],
    ]);
  });

  it('Viewer 계정에서는 [관리] 섹션이 숨겨져 5개 메뉴만 표시되어야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/auth/me': {
        authenticated: true,
        email: 'viewer@example.com',
        role: 'viewer',
        auth_method: 'session',
      },
    });

    renderSidebar({ auth: true });

    await waitFor(() => {
      expect(screen.queryByText('관리')).not.toBeInTheDocument();
    });

    const nav = screen.getByRole('navigation', { name: '메인 메뉴' });
    expect(within(nav).getAllByRole('link').map((el) => el.textContent.trim())).toEqual([
      '대시보드',
      '지출 관리',
      '포트폴리오 분석',
      '시뮬레이션',
      '시장 분석',
    ]);
    expect(screen.queryByRole('link', { name: '데이터 관리' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: '시스템' })).not.toBeInTheDocument();
  });

  it('사이드바 하단에는 모자이크 모드 토글과 프로필 팝오버 트리거만 기본 노출되어야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/auth/me': {
        authenticated: true,
        email: 'admin@example.com',
        role: 'admin',
        auth_method: 'dev_bypass',
        dev_role_switcher_enabled: true,
      },
    });

    renderSidebar({ auth: true });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /프로필 메뉴/i })).toBeInTheDocument();
    });

    // 모자이크 토글 유지
    const maskingButton = screen.getByRole('button', { name: '모자이크 모드' });
    expect(maskingButton).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(maskingButton);
    expect(maskingButton).toHaveAttribute('aria-pressed', 'true');

    // 팝오버가 닫혀 있을 때는 내부 항목이 노출되지 않는다
    expect(screen.queryByRole('link', { name: '개인정보처리방침' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: '서비스 약관' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: '로그아웃' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Viewer로 전환/i })).not.toBeInTheDocument();
  });

  it('프로필 팝오버에 이메일·역할·Dev 전환·법적 링크·로그아웃이 수납되고 바깥 클릭과 Esc 키로 닫힌다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/auth/me': {
        authenticated: true,
        email: 'admin@example.com',
        role: 'admin',
        auth_method: 'dev_bypass',
        dev_role_switcher_enabled: true,
      },
    });

    renderSidebar({ auth: true });

    const trigger = await screen.findByRole('button', { name: /프로필 메뉴/i });
    expect(trigger).toHaveAttribute('aria-expanded', 'false');

    // 팝오버 열기
    fireEvent.click(trigger);
    expect(trigger).toHaveAttribute('aria-expanded', 'true');

    const popover = screen.getByRole('region', { name: '프로필 메뉴' });
    expect(within(popover).getByText('admin@example.com')).toBeInTheDocument();
    expect(within(popover).getByText('admin')).toBeInTheDocument();
    expect(within(popover).getByRole('button', { name: 'Viewer로 전환' })).toBeInTheDocument();
    expect(within(popover).getByRole('link', { name: '업데이트 내역' })).toHaveAttribute('href', '/changelog');
    expect(within(popover).getByRole('link', { name: '개인정보처리방침' })).toHaveAttribute('href', '/privacy');
    expect(within(popover).getByRole('link', { name: '서비스 약관' })).toHaveAttribute('href', '/terms');
    expect(within(popover).getByRole('button', { name: '로그아웃' })).toBeInTheDocument();

    // Esc 키로 닫히고 트리거로 포커스가 복귀한다
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('region', { name: '프로필 메뉴' })).not.toBeInTheDocument();
    expect(trigger).toHaveAttribute('aria-expanded', 'false');
    expect(trigger).toHaveFocus();

    // 다시 연 뒤 바깥 클릭으로 닫힌다
    fireEvent.click(trigger);
    expect(screen.getByRole('region', { name: '프로필 메뉴' })).toBeInTheDocument();
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole('region', { name: '프로필 메뉴' })).not.toBeInTheDocument();
    expect(trigger).toHaveAttribute('aria-expanded', 'false');
  });

  it('사이드바 접힘/펼침 상태가 localStorage에 저장·복원되고 접힌 상태에서도 툴팁·모자이크·팝오버가 동작한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/auth/me': {
        authenticated: true,
        email: 'admin@example.com',
        role: 'admin',
        auth_method: 'session',
      },
    });

    const { unmount } = renderSidebar({ auth: true });

    await screen.findByText('admin@example.com');
    fireEvent.click(screen.getByLabelText('사이드바 접기'));
    expect(window.localStorage.getItem(SIDEBAR_STORAGE_KEY)).toBe('true');

    unmount();

    // 재마운트 시 localStorage에서 접힘 상태가 복원되어야 한다
    renderSidebar({ auth: true });

    expect(screen.getByLabelText('사이드바 펼치기')).toBeInTheDocument();
    expect(screen.queryByText('대시보드')).not.toBeInTheDocument();

    // 접힌 상태 아이콘 title 툴팁 확인
    expect(screen.getByTitle('대시보드')).toHaveAttribute('href', '/');
    expect(screen.getByTitle('포트폴리오 분석')).toHaveAttribute('href', '/ratios/check');
    expect(screen.getByTitle('시장 분석')).toHaveAttribute('href', '/market/analysis');
    expect(screen.getByTitle('시스템')).toHaveAttribute('href', '/system/settings');

    // 접힌 상태에서도 모자이크 토글 동작
    const maskingButton = screen.getByRole('button', { name: '모자이크 모드' });
    expect(maskingButton).toHaveAttribute('title', '모자이크 모드');
    fireEvent.click(maskingButton);
    expect(maskingButton).toHaveAttribute('aria-pressed', 'true');

    // 접힌 상태에서도 프로필 팝오버 동작
    const profileTrigger = screen.getByRole('button', { name: /프로필 메뉴/i });
    fireEvent.click(profileTrigger);
    expect(screen.getByRole('region', { name: '프로필 메뉴' })).toBeInTheDocument();
    expect(await screen.findByText('admin@example.com')).toBeInTheDocument();

    // 펼치기 클릭 시 localStorage 업데이트
    fireEvent.click(screen.getByLabelText('사이드바 펼치기'));
    expect(window.localStorage.getItem(SIDEBAR_STORAGE_KEY)).toBe('false');
    expect(screen.getByText('대시보드')).toBeInTheDocument();
  });

  it.each(['admin', 'viewer'])(
    '%s 계정에서 사이드바 하단 모자이크 모드 버튼 바로 위에 사용법 안내(/guide) 정적 링크가 펼침/접힘 모두 정상 노출된다',
    async (role) => {
      fakeHttp = installFakeFetch({
        'GET /api/auth/me': {
          authenticated: true,
          email: `${role}@example.com`,
          role,
          auth_method: 'session',
        },
      });

      renderSidebar({ auth: true });
      await screen.findByText(`${role}@example.com`);

      // 펼침 상태 검증
      const expandedGuideLink = screen.getByRole('link', { name: '사용법 안내' });
      const expandedMaskingBtn = screen.getByRole('button', { name: '모자이크 모드' });
      expect(expandedGuideLink).toHaveAttribute('href', '/guide');
      expect(expandedGuideLink).not.toHaveAttribute('data-discover');
      expect(expandedGuideLink.nextElementSibling).toBe(expandedMaskingBtn);
      expect(expandedGuideLink.querySelector('svg')).toBeInTheDocument();
      expect(expandedGuideLink.className).toContain('focus-visible:outline-2');
      expect(expandedGuideLink).not.toHaveAttribute('title');

      // 접힘 상태 검증
      fireEvent.click(screen.getByLabelText('사이드바 접기'));

      const collapsedGuideLink = screen.getByRole('link', { name: '사용법 안내' });
      const collapsedMaskingBtn = screen.getByRole('button', { name: '모자이크 모드' });
      expect(collapsedGuideLink).toHaveAttribute('href', '/guide');
      expect(collapsedGuideLink).toHaveAttribute('title', '사용법 안내');
      expect(collapsedGuideLink.nextElementSibling).toBe(collapsedMaskingBtn);
      expect(collapsedGuideLink.querySelector('svg')).toBeInTheDocument();
      expect(collapsedGuideLink.className).toContain('focus-visible:outline-2');
    }
  );

  it('통합 그룹 하위 URL 직접 진입 시 소속 사이드바 메뉴에만 aria-current="page"가 부여되어야 한다', () => {
    const cases = [
      ['/dashboard', '대시보드'],
      ['/expenses', '지출 관리'],
      ['/performance', '포트폴리오 분석'],
      ['/dividend', '포트폴리오 분석'],
      ['/benchmark', '포트폴리오 분석'],
      ['/benchmark/compare-returns', '시장 분석'],
      ['/simulation/compound-interest', '시뮬레이션'],
      ['/market/exchange-rate', '시장 분석'],
      ['/db/watchlist-sector', '데이터 관리'],
      ['/connection', '시스템'],
      ['/system/logs', '시스템'],
      ['/performance/', '포트폴리오 분석'],
      ['/benchmark/compare-returns/', '시장 분석'],
    ];

    for (const [path, expectedActiveLabel] of cases) {
      const { unmount } = renderSidebar({ initialEntries: [path] });
      const nav = screen.getByRole('navigation', { name: '메인 메뉴' });
      const activeLinks = within(nav)
        .getAllByRole('link')
        .filter((el) => el.getAttribute('aria-current') === 'page');

      expect(activeLinks.map((el) => el.textContent.trim()), `path=${path}`).toEqual([
        expectedActiveLabel,
      ]);
      unmount();
    }
  });
});
