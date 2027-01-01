import { fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import GuideApp from './GuideApp.jsx';

describe('GuideApp 공식 사용 매뉴얼', () => {
  it('상단 고정 네비게이션, 히어로 칩 4종, 모자이크 OFF/ON 마스킹 토글 및 스크롤 시 TOP 버튼이 동작한다', async () => {
    const user = userEvent.setup();
    render(<GuideApp />);

    // 상단 브랜드 및 핵심 링크
    const header = screen.getByRole('banner');
    expect(within(header).getByText('AssetManager · 공식 매뉴얼')).toBeInTheDocument();
    expect(within(header).getByRole('link', { name: '앱 열기' })).toHaveAttribute('href', '/');

    for (const navLabel of ['시작하기', '기능 사용법', '계산 방식', '관리자 가이드', 'FAQ']) {
      expect(within(header).getAllByRole('link', { name: navLabel }).length).toBeGreaterThanOrEqual(1);
    }

    // 히어로 핵심 칩 4종 및 모자이크 OFF -> ON -> OFF 토글 검증
    const heroSection = screen.getByRole('region', { name: /AssetManager 공식 매뉴얼/ });
    for (const chip of [
      '가족 전용 화이트리스트',
      '금액 마스킹 지원',
      '모바일 읽기 전용 보호',
      '코드 기준 수식 문서화',
    ]) {
      expect(within(heroSection).getByText(chip)).toBeInTheDocument();
    }

    const maskButton = within(heroSection).getByRole('button', { name: /모자이크 OFF/i });
    expect(maskButton).toHaveAttribute('aria-pressed', 'false');
    expect(within(heroSection).getByText('1억 2,400만원')).toBeInTheDocument();

    await user.click(maskButton);
    expect(within(heroSection).getByRole('button', { name: /모자이크 ON/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(within(heroSection).queryByText('1억 2,400만원')).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(/모자이크.*켜졌/);

    await user.click(within(heroSection).getByRole('button', { name: /모자이크 ON/i }));
    expect(within(heroSection).getByText('1억 2,400만원')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(/모자이크.*해제/);

    // 스크롤 전에는 TOP 버튼이 보이지 않고, 스크롤 후 나타나 클릭 시 최상단 이동
    const topBtn = screen.getByRole('button', { name: '맨 위로 이동' });
    expect(topBtn).toHaveAttribute('data-visible', 'false');

    Object.defineProperty(window, 'scrollY', { value: 420, writable: true, configurable: true });
    fireEvent.scroll(window);
    expect(topBtn).toHaveAttribute('data-visible', 'true');

    window.scrollTo = vi.fn();
    await user.click(topBtn);
    expect(window.scrollTo).toHaveBeenCalledWith({ top: 0, behavior: 'smooth' });
  });

  it('시작하기 섹션에서 3단계 온보딩, 카카오톡 인앱 브라우저 주의 안내 및 iOS/Android PWA 설치 탭이 전환된다', async () => {
    const user = userEvent.setup();
    render(<GuideApp />);

    const section = screen.getByRole('region', { name: '1분 시작하기' });
    expect(within(section).getByText('Google 로그인')).toBeInTheDocument();
    expect(within(section).getByText('홈 화면에 추가')).toBeInTheDocument();
    expect(within(section).getByText('권한별 둘러보기')).toBeInTheDocument();
    expect(within(section).getByText(/카카오톡 인앱 브라우저/)).toBeInTheDocument();

    const iosTab = within(section).getByRole('tab', { name: 'iPhone (Safari)' });
    const androidTab = within(section).getByRole('tab', { name: 'Android (Chrome)' });
    expect(iosTab).toHaveAttribute('aria-selected', 'true');
    expect(androidTab).toHaveAttribute('aria-selected', 'false');
    expect(within(section).getByText(/Safari.*공유 버튼/)).toBeInTheDocument();

    await user.click(androidTab);
    expect(iosTab).toHaveAttribute('aria-selected', 'false');
    expect(androidTab).toHaveAttribute('aria-selected', 'true');
    expect(within(section).getByText(/Chrome.*홈 화면에 추가/)).toBeInTheDocument();
  });

  it('6개 핵심 기능 쇼케이스 탭 전환과 AI 비서 연동(MCP) 예시 질문 복사 및 폴백 토스트가 동작한다', async () => {
    const user = userEvent.setup();
    render(<GuideApp />);

    const section = screen.getByRole('region', { name: '핵심 기능 사용법' });
    const tabLabels = [
      '대시보드·자산',
      '가계부·지출',
      '포트폴리오·리밸런싱·시뮬레이션',
      '시장·환율·종목 분석',
      '스냅샷·자산 기록 관리',
      'AI 비서 연동 (MCP)',
    ];

    for (const label of tabLabels) {
      expect(within(section).getByRole('tab', { name: label })).toBeInTheDocument();
    }

    // 기본 탭: 대시보드·자산 (실제 WebP 스크린샷 즉시 로딩 및 명시적 크기/alt 검증)
    expect(within(section).getByRole('tab', { name: '대시보드·자산' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    const dashboardPanel = within(section).getByRole('tabpanel', { name: '대시보드·자산' });
    const dashboardImg = within(dashboardPanel).getByRole('img');
    expect(dashboardImg).toHaveAttribute('src', '/guide-shots/dashboard-mobile.webp');
    expect(dashboardImg.getAttribute('alt')).toMatch(/[가-힣]/);
    expect((dashboardImg.getAttribute('alt') || '').length).toBeGreaterThanOrEqual(10);
    expect(Number(dashboardImg.getAttribute('width'))).toBeGreaterThan(0);
    expect(Number(dashboardImg.getAttribute('height'))).toBeGreaterThan(0);
    expect(dashboardImg).toHaveAttribute('loading', 'eager');
    expect(dashboardImg).not.toHaveAttribute('fetchpriority', 'low');

    // 나머지 4개 앱 기능 탭: 실제 WebP 스크린샷 + loading="lazy" + fetchpriority="low" 검증
    const lazyTabs = [
      { tab: '가계부·지출', src: '/guide-shots/expenses-desktop.webp' },
      { tab: '포트폴리오·리밸런싱·시뮬레이션', src: '/guide-shots/portfolio-desktop.webp' },
      { tab: '시장·환율·종목 분석', src: '/guide-shots/market-desktop.webp' },
      { tab: '스냅샷·자산 기록 관리', src: '/guide-shots/snapshots-desktop.webp' },
    ];
    for (const item of lazyTabs) {
      await user.click(within(section).getByRole('tab', { name: item.tab }));
      const panel = within(section).getByRole('tabpanel', { name: item.tab });
      const img = within(panel).getByRole('img');
      expect(img).toHaveAttribute('src', item.src);
      expect(img.getAttribute('alt')).toMatch(/[가-힣]/);
      expect((img.getAttribute('alt') || '').length).toBeGreaterThanOrEqual(10);
      expect(Number(img.getAttribute('width'))).toBeGreaterThan(0);
      expect(Number(img.getAttribute('height'))).toBeGreaterThan(0);
      expect(img).toHaveAttribute('loading', 'lazy');
      expect(img).toHaveAttribute('fetchpriority', 'low');
    }

    // 임시 목업 안내 텍스트가 더 이상 노출되지 않아야 함
    expect(within(section).queryByText(/임시 목업/)).not.toBeInTheDocument();
    expect(within(section).queryByText(/가상 미리보기/)).not.toBeInTheDocument();

    // PC 전용 관리 화면 탭 헤딩 확인
    await user.click(within(section).getByRole('tab', { name: '스냅샷·자산 기록 관리' }));
    const snapshotsPanel = within(section).getByRole('tabpanel', { name: '스냅샷·자산 기록 관리' });
    expect(
      within(snapshotsPanel).getByRole('heading', { name: /월말 스냅샷 마법사/ }),
    ).toBeInTheDocument();

    // AI 비서 연동(MCP) 탭 전환 및 클립보드 성공 시나리오 (요약 카드 + 질문 복사 카드 유지)
    await user.click(within(section).getByRole('tab', { name: 'AI 비서 연동 (MCP)' }));
    expect(within(section).getByText(/MCP OAuth 연결 흐름/)).toBeInTheDocument();
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: writeTextMock },
      configurable: true,
    });

    const copyButtons = within(section).getAllByRole('button', { name: /복사/ });
    expect(copyButtons.length).toBeGreaterThanOrEqual(2);
    await user.click(copyButtons[0]);

    expect(writeTextMock).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('status')).toHaveTextContent(/복사됐어요/);

    // 클립보드 제한 환경 폴백 실패 안내 검증
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockRejectedValue(new Error('denied')) },
      configurable: true,
    });
    const origExecCommand = document.execCommand;
    document.execCommand = undefined;
    try {
      await user.click(copyButtons[1]);
      expect(screen.getByRole('status')).toHaveTextContent(/직접 복사/);
    } finally {
      document.execCommand = origExecCommand;
    }
  });

  it('계산 방식 & 지표 사전에 코드 기준 10개 수식이 수록되고 카테고리 필터·키워드 검색·빈 결과·아코디언이 동작한다', async () => {
    const user = userEvent.setup();
    render(<GuideApp />);

    const section = screen.getByRole('region', { name: '계산 방식 & 지표 사전' });

    // 5개 카테고리 필터 버튼
    for (const cat of ['전체', '변동성·리스크', '시뮬레이션', '동적 리밸런싱', '수익률·벤치마크']) {
      expect(within(section).getByRole('button', { name: new RegExp(`^${cat}`) })).toBeInTheDocument();
    }

    // 기본 전체 10개 항목 존재
    const expectedTitles = [
      '포트폴리오 내재 변동성',
      '평소 하루 평균 출렁임 (일간 변동성)',
      '시장 대비 변동성 배수',
      '흔들림 기여도 (위험 기여 점유율)',
      '액셀·완충 자산 분류',
      'MDD(최대 낙폭) & 방어력',
      '거치식·적립식 자산배분 백테스트',
      '복리 시뮬레이션 기본 파라미터 추정',
      '공포 단계 및 알림 상태 머신',
      '기간 수익률 (직전 기말 종가 기준)',
    ];
    for (const title of expectedTitles) {
      expect(within(section).getByText(title)).toBeInTheDocument();
    }

    // 동적 리밸런싱 필터 -> 1개 항목 및 코드 기준 상수/상태 머신/이벤트명 확인
    await user.click(within(section).getByRole('button', { name: /^동적 리밸런싱/ }));
    expect(within(section).getByText('공포 단계 및 알림 상태 머신')).toBeInTheDocument();
    expect(within(section).queryByText('포트폴리오 내재 변동성')).not.toBeInTheDocument();

    const rebalancingSummary = within(section).getByText('공포 단계 및 알림 상태 머신').closest('summary');
    await user.click(rebalancingSummary);
    expect(within(section).getByText(/BASE_STOCK_RATIO = 70\.0%/)).toBeInTheDocument();
    expect(within(section).getByText(/RECOVERY_READY/)).toBeInTheDocument();
    expect(within(section).getByText(/FEAR_INITIAL/)).toBeInTheDocument();
    expect(within(section).getAllByText(/FEAR_CONFIRMED/).length).toBeGreaterThanOrEqual(2);
    expect(within(section).getByText(/RECOVERY_TRIGGERED/)).toBeInTheDocument();

    // 전체 복귀 후 키워드 검색 -> 기간 수익률 필터링 및 기간 상수 확인
    await user.click(within(section).getByRole('button', { name: /^전체/ }));
    const searchInput = within(section).getByRole('searchbox', { name: '계산 방식 검색' });
    await user.type(searchInput, '직전 기말');
    expect(within(section).getByText('기간 수익률 (직전 기말 종가 기준)')).toBeInTheDocument();
    expect(within(section).queryByText('MDD(최대 낙폭) & 방어력')).not.toBeInTheDocument();
    expect(within(section).getByText(/1W=7/)).toBeInTheDocument();

    // 일치 결과 없음 안내 및 검색 초기화
    await user.clear(searchInput);
    await user.type(searchInput, '존재하지않는수식키워드');
    expect(within(section).getByText(/일치하는 계산 방식이 없어요/)).toBeInTheDocument();

    await user.click(within(section).getByRole('button', { name: '검색·필터 초기화' }));
    expect(within(section).getByText('포트폴리오 내재 변동성')).toBeInTheDocument();
    expect(within(section).getByText('기간 수익률 (직전 기말 종가 기준)')).toBeInTheDocument();
  });

  it('관리자 운영 가이드 4개 체크리스트, 소소한 편의 기능 4종, FAQ 5개 이상 아코디언이 동작한다', async () => {
    const user = userEvent.setup();
    render(<GuideApp />);

    // 관리자 가이드 4개 접이식 체크리스트
    const adminSection = screen.getByRole('region', { name: '관리자(Admin) 운영 가이드' });
    const adminTitles = [
      '월말 스냅샷 마법사 & 정합성 체크',
      '가계부 파일 업로드 & 자동 분류 규칙',
      '키움증권 연동·시세 갱신·관심종목',
      'DB 백업·SQL 탐색기·시스템 설정',
    ];
    for (const title of adminTitles) {
      expect(within(adminSection).getByText(title)).toBeInTheDocument();
    }
    const adminDetails = adminSection.querySelectorAll('details');
    expect(adminDetails.length).toBe(4);
    expect(adminDetails[0]).not.toHaveAttribute('open');
    await user.click(adminDetails[0].querySelector('summary'));
    expect(adminDetails[0]).toHaveAttribute('open');

    // 소소한 편의 기능 4종
    const convenienceSection = screen.getByRole('region', { name: '알아두면 편한 소소한 기능' });
    for (const feat of [
      '금액 마스킹 / 모자이크',
      '모바일 읽기 전용 보호',
      '역할별 권한 분리',
      'PWA 업데이트 안내',
    ]) {
      expect(within(convenienceSection).getByText(feat)).toBeInTheDocument();
    }

    // FAQ 아코디언 5개 이상
    const faqSection = screen.getByRole('region', { name: '자주 묻는 질문 (FAQ)' });
    const faqDetails = faqSection.querySelectorAll('details');
    expect(faqDetails.length).toBeGreaterThanOrEqual(5);
    expect(faqDetails[0]).not.toHaveAttribute('open');
    await user.click(faqDetails[0].querySelector('summary'));
    expect(faqDetails[0]).toHaveAttribute('open');

    // 공개 페이지 프라이버시 기본 확인 (이메일 주소·계좌번호 패턴 미포함)
    const bodyText = document.body.textContent || '';
    expect(bodyText).not.toMatch(/[a-zA-Z0-9._%+-]+@(?:gmail|naver|daum|kakao|hanmail)\.[a-z]{2,}/i);
    expect(bodyText).not.toMatch(/\b\d{3,4}-\d{2,4}-\d{4,6}\b/);
  });

  it('스크롤 위치에 따라 상단 네비게이션의 활성 섹션(aria-current)이 자동 동기화된다', () => {
    render(<GuideApp />);

    const header = screen.getByRole('banner');
    const desktopNav = within(header).getByRole('navigation', { name: '매뉴얼 주요 섹션' });
    const sectionTops = {
      'getting-started': -900,
      features: -400,
      formulas: 80,
      admin: 700,
      faq: 1300,
    };
    const restoreFns = Object.entries(sectionTops).map(([id, top]) => {
      const el = document.getElementById(id);
      const orig = el.getBoundingClientRect;
      el.getBoundingClientRect = () => ({ top, bottom: top + 400, left: 0, right: 800, width: 800, height: 400 });
      return () => {
        el.getBoundingClientRect = orig;
      };
    });

    const origScrollHeight = Object.getOwnPropertyDescriptor(document.documentElement, 'scrollHeight');
    const origInnerHeight = Object.getOwnPropertyDescriptor(window, 'innerHeight');
    const origScrollY = Object.getOwnPropertyDescriptor(window, 'scrollY');

    Object.defineProperty(document.documentElement, 'scrollHeight', { value: 3000, configurable: true });
    Object.defineProperty(window, 'innerHeight', { value: 800, configurable: true });
    Object.defineProperty(window, 'scrollY', { value: 1200, writable: true, configurable: true });

    try {
      fireEvent.scroll(window);
      expect(within(desktopNav).getByRole('link', { name: '계산 방식' })).toHaveAttribute(
        'aria-current',
        'location',
      );
      expect(within(desktopNav).getByRole('link', { name: '시작하기' })).not.toHaveAttribute(
        'aria-current',
      );

      // 페이지 최하단 도달 시 짧은 FAQ 섹션도 정상 활성화
      Object.defineProperty(window, 'scrollY', { value: 2200, writable: true, configurable: true });
      fireEvent.scroll(window);
      expect(within(desktopNav).getByRole('link', { name: 'FAQ' })).toHaveAttribute(
        'aria-current',
        'location',
      );
    } finally {
      for (const restore of restoreFns) restore();
      if (origScrollHeight) Object.defineProperty(document.documentElement, 'scrollHeight', origScrollHeight);
      if (origInnerHeight) Object.defineProperty(window, 'innerHeight', origInnerHeight);
      if (origScrollY) Object.defineProperty(window, 'scrollY', origScrollY);
    }
  });
});
