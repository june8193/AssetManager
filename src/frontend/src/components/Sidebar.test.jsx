import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter, MemoryRouter } from 'react-router-dom';
import { describe, it, expect, afterEach } from 'vitest';
import Sidebar from './Sidebar';
import { MaskingProvider } from '../contexts/MaskingContext';
import { AuthProvider } from '../contexts/AuthContext';
import { installFakeFetch } from '../test/fakeHttp';

/**
 * Sidebar 컴포넌트 테스트
 */
describe('Sidebar Component', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
    fakeHttp = null;
  });

  const renderSidebar = () => {
    return render(
      <BrowserRouter>
        <MaskingProvider>
          <Sidebar />
        </MaskingProvider>
      </BrowserRouter>
    );
  };

  it('사이드바가 정상적으로 렌더링되어야 한다', () => {
    renderSidebar();
    expect(screen.getByText('AssetManager')).toBeInTheDocument();
  });

  it('토글 버튼 클릭 시 사이드바가 접히고 펼쳐져야 한다', () => {
    renderSidebar();
    
    // 초기 상태는 열려 있음 (텍스트가 보임)
    expect(screen.getByText('대시보드')).toBeInTheDocument();
    
    // 토글 버튼 클릭 (접기)
    const toggleButton = screen.getByLabelText('사이드바 접기');
    fireEvent.click(toggleButton);
    
    // 텍스트가 사라졌는지 확인 (컴포넌트 구현상 isOpen이 false면 텍스트가 렌더링되지 않음)
    expect(screen.queryByText('대시보드')).not.toBeInTheDocument();
    
    // 토글 버튼 클릭 (펼치기)
    const openButton = screen.getByLabelText('사이드바 펼치기');
    fireEvent.click(openButton);
    
    // 다시 텍스트가 나타남
    expect(screen.getByText('대시보드')).toBeInTheDocument();
  });

  it('모든 메뉴 항목이 지정된 순서대로 렌더링되어야 한다', () => {
    renderSidebar();
    const expectedMenus = [
      '대시보드',
      '지출 관리',
      '비중 점검',
      '시장분석',
      '리스크 관리',
      '배당 분석',
      '시뮬레이션',
      'DB 관리',
      '서버 점검',
      '업데이트 내역'
    ];

    const nav = screen.getByRole('navigation', { name: '메인 메뉴' });
    const topLevelItems = Array.from(nav.querySelectorAll(':scope > a, :scope > button'));
    const actualMenus = topLevelItems.map(el => el.textContent.trim());

    expect(actualMenus).toEqual(expectedMenus);
    expect(screen.getByRole('link', { name: '업데이트 내역' })).toHaveAttribute('href', '/changelog');
  });

  it('viewer 계정에서도 사이드바 최하단에 업데이트 내역 메뉴가 노출되어야 한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/auth/me': {
        authenticated: true,
        email: 'viewer@example.com',
        role: 'viewer',
        auth_method: 'session',
      },
    });

    render(
      <BrowserRouter>
        <AuthProvider>
          <MaskingProvider>
            <Sidebar />
          </MaskingProvider>
        </AuthProvider>
      </BrowserRouter>
    );

    await waitFor(() => {
      expect(screen.queryByText('DB 관리')).not.toBeInTheDocument();
    });
    expect(screen.queryByText('서버 점검')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: '업데이트 내역' })).toHaveAttribute('href', '/changelog');
  });

  it('시장분석 메뉴 클릭 시 하위 메뉴가 지정된 순서대로 표시되어야 한다', () => {
    renderSidebar();

    // 초기에는 하위 메뉴가 보이지 않음
    expect(screen.queryByText('지수분석')).not.toBeInTheDocument();

    // 시장분석 클릭
    const marketMenu = screen.getByText('시장분석');
    fireEvent.click(marketMenu);

    // 하위 메뉴 순서 검증
    const nav = screen.getByRole('navigation', { name: '메인 메뉴' });
    const subMenuLinks = Array.from(nav.querySelectorAll(':scope > div a'));
    const actualSubMenus = subMenuLinks.map(el => el.textContent.trim());

    expect(actualSubMenus).toEqual([
      '지수분석',
      '환율분석',
      '종목분석',
      '벤치마크 비교',
      '수익률 비교 분석'
    ]);
    expect(screen.getByRole('link', { name: '환율분석' })).toHaveAttribute('href', '/market/exchange-rate');
  });

  it('DB 관리 메뉴 클릭 시 하위 메뉴가 표시되어야 한다', () => {
    renderSidebar();
    
    // 초기에는 하위 메뉴가 보이지 않음
    expect(screen.queryByText('마스터 관리')).not.toBeInTheDocument();
    
    // DB 관리 클릭
    const dbMenu = screen.getByText('DB 관리');
    fireEvent.click(dbMenu);
    
    // 하위 메뉴가 나타남
    expect(screen.getByText('마스터 관리')).toBeInTheDocument();
    expect(screen.getByText('스냅샷 생성')).toBeInTheDocument();
    expect(screen.getByText('관심종목/섹터 관리')).toBeInTheDocument();
  });

  it('사이드바가 접힌 상태에서 DB 관리 클릭 시 사이드바가 펼쳐지고 하위 메뉴가 보여야 한다', () => {
    renderSidebar();
    
    // 사이드바 접기
    const toggleButton = screen.getByLabelText('사이드바 접기');
    fireEvent.click(toggleButton);
    expect(screen.queryByText('대시보드')).not.toBeInTheDocument();
    
    // DB 관리 아이콘 클릭 (title로 찾음)
    const dbMenuIcon = screen.getByTitle('DB 관리');
    fireEvent.click(dbMenuIcon);
    
    // 사이드바가 펼쳐졌는지 확인
    expect(screen.getByText('대시보드')).toBeInTheDocument();
    
    // 하위 메뉴가 나타남
    expect(screen.getByText('마스터 관리')).toBeInTheDocument();
  });

  it('모자이크 모드 버튼 클릭 시 고정 라벨을 유지하고 aria-pressed 상태가 토글되어야 한다', () => {
    renderSidebar();

    const maskingButton = screen.getByRole('button', { name: '모자이크 모드' });
    expect(maskingButton).toHaveAttribute('aria-pressed', 'false');

    fireEvent.click(maskingButton);
    expect(maskingButton).toHaveAttribute('aria-pressed', 'true');

    fireEvent.click(maskingButton);
    expect(maskingButton).toHaveAttribute('aria-pressed', 'false');
  });

  it('사이드바가 펼쳐진 상태에서 하단에 개인정보처리방침·서비스 약관 링크가 표시되고 접히면 숨겨져야 한다', () => {
    renderSidebar();

    expect(screen.getByRole('link', { name: '개인정보처리방침' })).toHaveAttribute('href', '/privacy');
    expect(screen.getByRole('link', { name: '서비스 약관' })).toHaveAttribute('href', '/terms');

    const toggleButton = screen.getByLabelText('사이드바 접기');
    fireEvent.click(toggleButton);

    expect(screen.queryByRole('link', { name: '개인정보처리방침' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: '서비스 약관' })).not.toBeInTheDocument();
  });

  it('사이드바 외곽은 aside 랜드마크이며 하위 메뉴 aria-expanded와 활성 메뉴 aria-current가 상태와 동기화되어야 한다', () => {
    render(
      <MemoryRouter initialEntries={['/market/exchange-rate']}>
        <MaskingProvider>
          <Sidebar />
        </MaskingProvider>
      </MemoryRouter>,
    );

    const aside = screen.getByRole('complementary');
    expect(aside.tagName).toBe('ASIDE');

    // 하위 메뉴 토글: 초기 aria-expanded="false"
    const marketButton = screen.getByRole('button', { name: '시장분석' });
    expect(marketButton).toHaveAttribute('aria-expanded', 'false');
    expect(marketButton).not.toHaveAttribute('aria-controls');

    // 펼치면 aria-expanded="true" 및 aria-controls 연결, 활성 하위 링크에 aria-current="page"
    fireEvent.click(marketButton);
    expect(marketButton).toHaveAttribute('aria-expanded', 'true');
    const controlsId = marketButton.getAttribute('aria-controls');
    expect(controlsId).toBe('sidebar-submenu-market');
    expect(document.getElementById(controlsId)).toBeInTheDocument();

    const activeSubLink = screen.getByRole('link', { name: '환율분석' });
    const inactiveSubLink = screen.getByRole('link', { name: '지수분석' });
    expect(activeSubLink).toHaveAttribute('aria-current', 'page');
    expect(inactiveSubLink).not.toHaveAttribute('aria-current');
    expect(screen.getByRole('link', { name: '대시보드' })).not.toHaveAttribute('aria-current');

    // 펼친 채 사이드바를 접으면 DOM에서 숨겨지므로 aria-expanded="false"로 동기화
    fireEvent.click(screen.getByLabelText('사이드바 접기'));
    expect(screen.getByTitle('시장분석')).toHaveAttribute('aria-expanded', 'false');

    // 다시 펼치면 이전 openMenus 상태에 따라 다시 aria-expanded="true"
    fireEvent.click(screen.getByLabelText('사이드바 펼치기'));
    expect(screen.getByRole('button', { name: '시장분석' })).toHaveAttribute('aria-expanded', 'true');

    // 다시 클릭하면 닫히고 aria-expanded="false"
    fireEvent.click(screen.getByRole('button', { name: '시장분석' }));
    expect(screen.getByRole('button', { name: '시장분석' })).toHaveAttribute('aria-expanded', 'false');
  });

  it('/dashboard 경로에서도 대시보드 링크에 aria-current="page"가 부여되어야 한다', () => {
    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <MaskingProvider>
          <Sidebar />
        </MaskingProvider>
      </MemoryRouter>,
    );

    expect(screen.getByRole('link', { name: '대시보드' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: '지출 관리' })).not.toHaveAttribute('aria-current');
  });
});