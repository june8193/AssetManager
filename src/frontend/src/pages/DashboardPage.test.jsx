import { screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import DashboardPage from './DashboardPage';
import { installFakeFetch } from '../test/fakeHttp';
import { renderWithProviders } from '../test/renderWithProviders';
import {
  makeDashboardSummary,
  makeYearlyStats,
  makeMonthlyStats,
  makeDailyStats,
  makeDashboardSnapshots,
  makeTaskStatus,
} from '../test/fixtures';

describe('DashboardPage', () => {
  let fakeHttp;

  const baseSummary = makeDashboardSummary({
    accounts: [
      { id: 1, name: '테스트 계좌', provider: '테스트', total_valuation_krw: 1000000, assets: [] },
    ],
    categories: [
      {
        category: '주식',
        value_krw: 1000000,
        sub_categories: [
          { category: '국내주식', value_krw: 600000 },
          { category: '해외주식', value_krw: 400000 },
        ],
      },
    ],
    total_valuation_krw: 1000000,
    exchange_rate: { rate: 1300, date: '2024-03-20', created_at: '2024-03-20T10:00:00Z' },
    total_contribution: 800000,
    initial_base_asset: 100000,
    total_profit: 100000,
    cumulative_roi: 11.11,
    contribution_ratio: 90.0,
    profit_ratio: 10.0,
  });

  const baseYearly = makeYearlyStats([
    { year: 2024, assets: 1000000, contribution: 800000, increase: 200000, profit: 100000, roi: 11.11 },
  ]);
  const baseMonthly = makeMonthlyStats([
    { month: '2024-03', assets: 1000000, contribution: 100000, increase: 50000, profit: 30000, roi: 3.0 },
    { month: '2024-02', assets: 950000, contribution: 200000, increase: 50000, profit: 20000, roi: 2.0 },
  ]);
  const baseDaily = makeDailyStats([
    { date: '2024-03-20', assets: 1000000, contribution: 0, increase: 10000, profit: 10000, roi: 1.0 },
  ]);

  const installDashboardRoutes = ({
    summary = baseSummary,
    yearly = baseYearly,
    monthly = baseMonthly,
    daily = baseDaily,
    snapshots = makeDashboardSnapshots({ history: [], accounts: [] }),
  } = {}) => {
    fakeHttp = installFakeFetch({
      'GET /api/dashboard/summary': summary,
      'GET /api/dashboard/yearly': yearly,
      'GET /api/dashboard/monthly': monthly,
      'GET /api/dashboard/daily': daily,
      'GET /api/dashboard/snapshots': snapshots,
      'POST /api/dashboard/refresh': { status: 'success', message: '완료' },
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
    });
  };

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('새로고침 버튼이 정상적으로 렌더링되고 클릭 시 /api/dashboard/refresh를 호출한다', async () => {
    installDashboardRoutes();
    renderWithProviders(<DashboardPage />);

    const refreshButton = await screen.findByRole('button', { name: /새로고침/i });
    expect(refreshButton.textContent).toContain('새로고침');
    expect(screen.queryByRole('main')).not.toBeInTheDocument();

    fireEvent.click(refreshButton);
    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.method === 'POST' && r.pathname === '/api/dashboard/refresh')).toBe(true);
    });
  });

  it('로딩 중일 때 로딩 메시지를 표시한다', () => {
    fakeHttp = installFakeFetch({
      'GET /api/dashboard/summary': () => new Promise(() => {}),
      'GET /api/dashboard/yearly': () => new Promise(() => {}),
      'GET /api/dashboard/monthly': () => new Promise(() => {}),
      'GET /api/dashboard/daily': () => new Promise(() => {}),
      'GET /api/dashboard/snapshots': () => new Promise(() => {}),
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
    });

    renderWithProviders(<DashboardPage />);
    expect(screen.getByText(/자산 데이터를 분석 중입니다/i)).toBeDefined();
  });

  it('에러 발생 시 에러 메시지를 표시한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/dashboard/summary': { status: 500, body: { detail: '데이터 로딩 실패' } },
      'GET /api/dashboard/yearly': baseYearly,
      'GET /api/dashboard/monthly': baseMonthly,
      'GET /api/dashboard/daily': baseDaily,
      'GET /api/dashboard/snapshots': makeDashboardSnapshots({ history: [], accounts: [] }),
      'GET /api/v1/system/tasks/status': makeTaskStatus(),
    });

    renderWithProviders(<DashboardPage />);
    expect(await screen.findByText(/데이터 로딩 실패/i)).toBeDefined();
  });

  it('자산 비중의 대분류를 클릭하면 중분류 세부 항목이 노출된다', async () => {
    installDashboardRoutes();
    renderWithProviders(<DashboardPage />);

    const stockEl = await screen.findByText('주식');
    expect(screen.queryByText('국내주식')).toBeNull();

    fireEvent.click(stockEl);

    expect(screen.getByText('국내주식')).toBeDefined();
    expect(screen.getByText('해외주식')).toBeDefined();
    expect(screen.getByText('60.0%')).toBeDefined();
  });

  it('계좌 확장 후 자산 목록을 정렬할 수 있고 원본 assets 배열을 변이하지 않는다', async () => {
    const originalAssets = [
      { ticker: 'B', name: '자산B', category: '주식', valuation_krw: 1000, quantity: 1, price: 1000, country: 'KR' },
      { ticker: 'A', name: '자산A', category: '현금', valuation_krw: 2000, quantity: 1, price: 2000, country: 'KR' },
    ];
    installDashboardRoutes({
      summary: {
        ...baseSummary,
        accounts: [
          {
            id: 1,
            name: '테스트 계좌',
            provider: '테스트',
            total_valuation_krw: 3000,
            assets: originalAssets,
          },
        ],
      },
    });

    renderWithProviders(<DashboardPage />);
    const accountHeader = await screen.findByText('테스트 계좌');
    fireEvent.click(accountHeader);

    const assetNames = screen.getAllByText(/자산[AB]/).map((el) => el.textContent);
    expect(assetNames[0]).toBe('자산A');
    expect(assetNames[1]).toBe('자산B');
    expect(originalAssets.map((a) => a.ticker)).toEqual(['B', 'A']);

    const sortSelect = screen.getByRole('combobox');
    fireEvent.change(sortSelect, { target: { value: 'category' } });

    const sortedAssetNames = screen.getAllByText(/자산[AB]/).map((el) => el.textContent);
    expect(sortedAssetNames[0]).toBe('자산B');
    expect(sortedAssetNames[1]).toBe('자산A');
    expect(originalAssets.map((a) => a.ticker)).toEqual(['B', 'A']);
  });

  it('누적 투자 원금, 누적 투자 수익, 누적 수익률 및 프로그레스 바가 정상적으로 렌더링된다', async () => {
    installDashboardRoutes();
    renderWithProviders(<DashboardPage />);

    expect(await screen.findByText('총 투자 원금')).toBeDefined();
    expect(screen.getByText('900,000')).toBeDefined();
    expect(screen.getByText('누적 투자 수익')).toBeDefined();
    expect(screen.getAllByText('+100,000').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('누적 수익률')).toBeDefined();
    expect(screen.getAllByText('+11.11%').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('투자 원금 90.0%')).toBeDefined();
    expect(screen.getByText('투자 수익 10.0%')).toBeDefined();
  });

  it('연도별/월별/일별 탭이 렌더링되고 탭 전환 시 해당 기간의 테이블만 표시된다', async () => {
    installDashboardRoutes();
    renderWithProviders(<DashboardPage />);

    const yearlyTab = await screen.findByRole('button', { name: '연도별' });
    const monthlyTab = screen.getByRole('button', { name: '월별' });
    const dailyTab = screen.getByRole('button', { name: '일별' });

    expect(yearlyTab).toBeDefined();
    expect(screen.getByText('연도별 현황')).toBeInTheDocument();
    expect(screen.queryByText('월별 현황')).not.toBeInTheDocument();
    expect(screen.queryByText('일자별 현황')).not.toBeInTheDocument();
    expect(screen.getByText('2024')).toBeInTheDocument();

    fireEvent.click(monthlyTab);
    expect(screen.getByText('월별 현황')).toBeInTheDocument();
    expect(screen.queryByText('연도별 현황')).not.toBeInTheDocument();
    expect(screen.getByText('2024-03')).toBeInTheDocument();
    expect(screen.getByText('2024-02')).toBeInTheDocument();

    fireEvent.click(dailyTab);
    expect(screen.getByText('일자별 현황')).toBeInTheDocument();
    expect(screen.queryByText('연도별 현황')).not.toBeInTheDocument();
    expect(screen.getAllByText('2024-03-20').length).toBeGreaterThanOrEqual(1);
  });

  it('데스크탑 대시보드 섹션이 총 평가 자산 → 자산 비중 → 자산 추이 → 계좌별 현황 → 연도별 현황 순서로 렌더링된다', async () => {
    installDashboardRoutes({
      snapshots: makeDashboardSnapshots({
        history: [
          {
            date: '2024-03-19',
            total: 950000,
            acc_1: 950000,
            index: 1000.0,
            index_change_pct: 0.0,
            index_cum_return_pct: 0.0,
          },
          {
            date: '2024-03-20',
            total: 1000000,
            acc_1: 1000000,
            index: 1052.63,
            index_change_pct: 5.26,
            index_cum_return_pct: 5.26,
          },
        ],
        accounts: [{ id: 1, name: '테스트 계좌' }],
      }),
    });

    renderWithProviders(<DashboardPage />);

    const orderedHeadings = [
      await screen.findByText('총 평가 자산'),
      screen.getByText('자산 비중'),
      screen.getByText('자산 추이'),
      screen.getByText('계좌별 현황'),
      screen.getByText('연도별 현황'),
    ];

    for (let i = 0; i < orderedHeadings.length - 1; i += 1) {
      const relation = orderedHeadings[i].compareDocumentPosition(orderedHeadings[i + 1]);
      expect(relation & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });
});
