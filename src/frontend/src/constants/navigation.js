/**
 * PC 웹 네비게이션 정보 구조(IA) 단일 진실 공급원
 *
 * 사이드바 섹션·메뉴, 상단 Sub-Nav 탭, 라우트별 document.title 매핑을 한곳에서 관리하여
 * URL·활성 상태·탭 명칭이 서로 어긋나지 않도록 보장합니다.
 */
export const DESKTOP_NAV_SECTIONS = [
  {
    id: 'assets-household',
    label: '자산 · 가계',
    items: [
      {
        id: 'dashboard',
        label: '대시보드',
        path: '/',
        matchPaths: ['/', '/dashboard'],
      },
      {
        id: 'expenses',
        label: '지출 관리',
        path: '/expenses',
      },
    ],
  },
  {
    id: 'portfolio',
    label: '포트폴리오',
    items: [
      {
        id: 'portfolio-analysis',
        label: '포트폴리오 분석',
        path: '/ratios/check',
        tabs: [
          { label: '비중 점검', to: '/ratios/check', end: true },
          { label: '리스크 관리', to: '/performance', end: true },
          { label: '배당 분석', to: '/dividend', end: true },
          { label: '벤치마크 비교', to: '/benchmark', end: true },
        ],
      },
      {
        id: 'simulation',
        label: '시뮬레이션',
        path: '/simulation/asset-allocation',
        tabs: [
          { label: '자산배분', to: '/simulation/asset-allocation', end: true },
          { label: '복리 계산기', to: '/simulation/compound-interest', end: true },
        ],
      },
    ],
  },
  {
    id: 'market',
    label: '시장',
    items: [
      {
        id: 'market-analysis',
        label: '시장 분석',
        path: '/market/analysis',
        tabs: [
          { label: '지수', to: '/market/analysis', end: true },
          { label: '환율', to: '/market/exchange-rate', end: true },
          { label: '종목', to: '/market/stock-analysis', end: true },
          { label: '섹터·수익률 비교', to: '/benchmark/compare-returns', end: true },
        ],
      },
    ],
  },
  {
    id: 'admin',
    label: '관리',
    adminOnly: true,
    items: [
      {
        id: 'data-management',
        label: '데이터 관리',
        path: '/db',
        tabs: [
          { label: '마스터 관리', to: '/db', end: true },
          { label: '스냅샷 생성', to: '/db/snapshots/new', end: true },
          { label: '관심종목·섹터', to: '/db/watchlist-sector', end: true },
        ],
      },
      {
        id: 'system',
        label: '시스템',
        path: '/system/settings',
        tabs: [
          { label: '환경 설정', to: '/system/settings', end: true },
          { label: 'API 연결', to: '/connection', end: true },
          { label: 'DB 탐색기', to: '/system/db-explorer', end: true },
          { label: '시스템 로그', to: '/system/logs', end: true },
        ],
      },
    ],
  },
];

const EXTRA_ROUTE_TITLES = {
  '/dashboard': '대시보드',
  '/changelog': '업데이트 내역',
  '/m/changelog': '업데이트 내역',
  '/privacy': '개인정보처리방침',
  '/terms': '서비스 약관',
};

/**
 * 경로의 후행 슬래시를 정규화합니다 (루트 `'/'`는 유지).
 *
 * @param {string} pathname
 * @returns {string}
 */
export function normalizePathname(pathname) {
  if (!pathname) return '';
  if (pathname.length > 1) {
    return pathname.replace(/\/+$/, '') || '/';
  }
  return pathname;
}

/**
 * 주어진 경로가 특정 메뉴 항목(또는 하위 탭)에 해당하는지 판별합니다.
 *
 * @param {{ path: string, matchPaths?: string[], tabs?: Array<{ to: string }> }} item
 * @param {string} pathname
 * @returns {boolean}
 */
export function isNavItemActive(item, pathname) {
  const normalized = normalizePathname(pathname);
  if (!item || !normalized) return false;
  if (item.tabs?.length) {
    return item.tabs.some((tab) => tab.to === normalized);
  }
  if (item.matchPaths?.length) {
    return item.matchPaths.includes(normalized);
  }
  return item.path === normalized;
}

/**
 * 현재 경로가 소속된 데스크톱 네비게이션 메뉴 항목을 반환합니다.
 * 섹션의 `adminOnly` 플래그를 병합하여 단일 진실 공급원을 유지합니다.
 *
 * @param {string} pathname
 * @returns {Object|null}
 */
export function findNavItemByPath(pathname) {
  for (const section of DESKTOP_NAV_SECTIONS) {
    for (const item of section.items) {
      if (isNavItemActive(item, pathname)) {
        return {
          ...item,
          adminOnly: Boolean(item.adminOnly || section.adminOnly),
        };
      }
    }
  }
  return null;
}

/**
 * 네비게이션 정의와 보조 경로로부터 경로별 `document.title` 매핑을 생성합니다.
 *
 * @returns {Record<string, string>}
 */
export function buildTitleMap() {
  const titleMap = { ...EXTRA_ROUTE_TITLES };

  for (const section of DESKTOP_NAV_SECTIONS) {
    for (const item of section.items) {
      if (item.tabs?.length) {
        for (const tab of item.tabs) {
          titleMap[tab.to] = tab.label;
        }
      } else {
        titleMap[item.path] = item.label;
      }
    }
  }

  return titleMap;
}
