import { screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import BenchmarkPage from './BenchmarkPage';
import { installFakeFetch } from '../test/fakeHttp';
import { renderWithProviders } from '../test/renderWithProviders';
import { makeBenchmarkResponse } from '../test/fixtures';

describe('BenchmarkPage', () => {
  let fakeHttp;
  const mockBenchmarkData = makeBenchmarkResponse();

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('로딩 중일 때 로딩 스피너와 메시지를 렌더링한다', () => {
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': () => new Promise(() => {}),
    });

    renderWithProviders(<BenchmarkPage />);
    expect(screen.getByText(/성과 데이터를 분석 중입니다/i)).toBeDefined();
  });

  it('에러 발생 시 에러 메시지와 재시도 버튼을 렌더링한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': { status: 500, body: { detail: 'API 연결 실패' } },
    });

    renderWithProviders(<BenchmarkPage />);

    expect(await screen.findByText(/API 연결 실패/i)).toBeDefined();
    const retryButton = screen.getByRole('button', { name: /다시 시도/i });
    expect(retryButton).toBeDefined();

    fakeHttp.use('GET /api/benchmark', mockBenchmarkData);
    fireEvent.click(retryButton);

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 3, name: '벤치마크 초과수익률 (Alpha) 분석' })).toBeInTheDocument();
    });
  });

  it('정상 데이터 로드 시 요약 카드가 제거되고 초과수익률 분석 표와 차트가 순서대로 렌더링된다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': mockBenchmarkData,
    });

    renderWithProviders(<BenchmarkPage />);

    const alphaHeading = await screen.findByRole('heading', { level: 3, name: '벤치마크 초과수익률 (Alpha) 분석' });
    expect(screen.queryByText('내 총자산')).not.toBeInTheDocument();
    expect(screen.queryByText('₩ 160,000,000')).not.toBeInTheDocument();
    expect(screen.queryByText('2,650.42')).not.toBeInTheDocument();

    expect(screen.getByText('vs KOSPI')).toBeInTheDocument();
    expect(screen.getByText('+9.8%p')).toBeInTheDocument();
    expect(screen.getByText('+15.2%')).toBeInTheDocument();

    const chartHeading = screen.getByRole('heading', { level: 2, name: '누적 수익률 비교 추이 (%)' });
    expect(chartHeading).toBeInTheDocument();
    expect(alphaHeading.compareDocumentPosition(chartHeading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText('연간 수익률 비교')).toBeInTheDocument();
  });

  it('초과수익률 분석 표에서 포트폴리오 수익률이 음수일 때 마이너스 부호가 올바르게 렌더링된다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': makeBenchmarkResponse({
        alpha_analysis: [
          {
            benchmark: 'KOSPI',
            ticker: '^KS11',
            benchmark_return: -1.2,
            portfolio_return: -4.5,
            alpha: -3.3,
            judgment: '시장 하회',
          },
        ],
      }),
    });

    renderWithProviders(<BenchmarkPage />);

    expect(await screen.findByText('-4.5%')).toBeInTheDocument();
    expect(screen.queryByText('+-4.5%')).not.toBeInTheDocument();
  });

  it('[연도별 | 월별 | 일별] 탭 전환에 따라 해당 비교 테이블이 올바르게 전환 렌더링된다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': mockBenchmarkData,
    });

    renderWithProviders(<BenchmarkPage />);

    expect(await screen.findByText('연간 수익률 비교')).toBeDefined();
    expect(screen.queryByText('월간 수익률 비교')).toBeNull();
    expect(screen.queryByText('일간 수익률 비교')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: '월별' }));
    expect(screen.getByText('월간 수익률 비교')).toBeDefined();
    expect(screen.getByText('2026-05')).toBeDefined();
    expect(screen.queryByText('연간 수익률 비교')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: '일별' }));
    expect(screen.getByText('일간 수익률 비교')).toBeDefined();
    expect(screen.getAllByText('2026-05-05').length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText('월간 수익률 비교')).toBeNull();
  });

  it('헤더에 벤치마크 비교 타이틀과 기간 탭 버튼 그룹이 렌더링되고 클릭 시 해당 기간으로 재요청한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': mockBenchmarkData,
    });

    renderWithProviders(<BenchmarkPage />);

    expect(await screen.findByRole('heading', { level: 1, name: /벤치마크 비교/i })).toBeDefined();
    expect(screen.getByText('주요 시장 지수 대비 포트폴리오 성과 및 초과수익률(Alpha)을 비교 분석합니다.')).toBeDefined();
    expect(screen.queryByRole('combobox')).toBeNull();

    const ytdTab = screen.getByRole('button', { name: '올해 누적 (YTD)' });
    const oneMonthTab = screen.getByRole('button', { name: '1개월' });
    expect(ytdTab.getAttribute('aria-pressed')).toBe('true');
    expect(oneMonthTab.getAttribute('aria-pressed')).toBe('false');

    fireEvent.click(oneMonthTab);
    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.searchParams.get('period') === '1M')).toBe(true);
    });

    const refreshButton = screen.getByRole('button', { name: '새로고침' });
    const countBeforeRefresh = fakeHttp.requests.length;
    fireEvent.click(refreshButton);
    await waitFor(() => {
      expect(fakeHttp.requests.length).toBeGreaterThan(countBeforeRefresh);
    });
  });

  it('초과수익률 분석 표 상단에 최신 스냅샷 기준일과 수익률 비교 기준일 캡션 및 도움말 팝오버가 동작한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': mockBenchmarkData,
    });

    renderWithProviders(<BenchmarkPage />);

    expect(await screen.findByText(/최신 스냅샷 기준일:/i)).toBeInTheDocument();
    expect(screen.getByText('2026-06-06')).toBeInTheDocument();
    expect(screen.getByText(/수익률 비교 기준일:/i)).toBeInTheDocument();
    expect(screen.getByText('2026-05-05')).toBeInTheDocument();

    const helpButton = screen.getByRole('button', { name: '기준일 안내' });
    expect(screen.queryByText('왜 필요한가요?')).toBeNull();

    fireEvent.click(helpButton);
    expect(screen.getByText('왜 필요한가요?')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '닫기' }));
    expect(screen.queryByText('왜 필요한가요?')).toBeNull();

    fireEvent.click(helpButton);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByText('왜 필요한가요?')).toBeNull();

    fireEvent.click(helpButton);
    fireEvent.mouseDown(document.body);
    expect(screen.queryByText('왜 필요한가요?')).toBeNull();
  });

  it('PageShell·단일 h1 PageHeader와 클린 라이트 토큰 및 Alpha 수치 tabular-nums를 적용한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/benchmark': mockBenchmarkData,
    });

    const { container } = renderWithProviders(<BenchmarkPage />);

    expect(await screen.findByRole('heading', { level: 1, name: '벤치마크 비교' })).toBeInTheDocument();
    expect(container.firstElementChild.className).toContain('max-w-7xl');
    expect(container.firstElementChild.className).toContain('px-6');
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
    expect(container.innerHTML).not.toContain('rounded-[2.5rem]');
    expect(container.innerHTML).not.toContain('shadow-xl');
    const tbody = screen.getAllByRole('table')[0].querySelector('tbody');
    expect(tbody.innerHTML).toContain('tabular-nums');
  });
});
