import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { MaskingProvider } from '../contexts/MaskingContext';
import PerformanceAnalysisPage from './PerformanceAnalysisPage';

const makeMockVolatilityResponse = (period = '1Y', overrides = {}) => ({
  period,
  as_of_date: '2026-11-22',
  total_valuation_krw: 100000000,
  portfolio: {
    annualized_volatility: 14.82,
    daily_volatility_pct: 0.93,
    daily_volatility_krw: 930000,
    sp500_ratio: 1.09,
    nasdaq_ratio: 0.77,
    kospi_ratio: 0.56,
    ...(overrides.portfolio || {}),
  },
  benchmarks: {
    sp500: { ticker: '^GSPC', name: 'S&P 500', annualized_volatility: 13.61, max_mdd: -8.4 },
    nasdaq: { ticker: '^IXIC', name: 'NASDAQ', annualized_volatility: 19.31, max_mdd: -13.2 },
    kospi: { ticker: '^KS11', name: 'KOSPI', annualized_volatility: 26.4, max_mdd: -18.5 },
  },
  assets: [
    {
      ticker: 'CASH',
      name: '현금 (원화·달러 예수금)',
      category_label: '현금',
      is_cash: true,
      is_added: false,
      valuation_krw: 20000000,
      weight: 20.0,
      annualized_volatility: 0.0,
      component_volatility: 0.0,
      volatility_share: 0.0,
    },
    {
      ticker: 'NVDA',
      name: 'NVIDIA',
      category_label: '알파(성장)',
      is_cash: false,
      is_added: false,
      valuation_krw: 30000000,
      weight: 30.0,
      annualized_volatility: 42.5,
      component_volatility: 8.82,
      volatility_share: 59.51,
    },
    {
      ticker: '005930',
      name: '삼성전자',
      category_label: '코어(지수)',
      is_cash: false,
      is_added: false,
      valuation_krw: 30000000,
      weight: 30.0,
      annualized_volatility: 24.1,
      component_volatility: 4.5,
      volatility_share: 30.36,
    },
    {
      ticker: 'TLT',
      name: 'iShares 20+ Year Treasury',
      category_label: '미국장기채',
      is_cash: false,
      is_added: false,
      valuation_krw: 20000000,
      weight: 20.0,
      annualized_volatility: 12.0,
      component_volatility: 1.5,
      volatility_share: 10.13,
    },
  ],
  covariance_matrix: [
    [0, 0, 0, 0],
    [0, 1806.25, 400, 50],
    [0, 400, 580.81, 30],
    [0, 50, 30, 144],
  ],
  drawdown_comparison: {
    dates: ['2026-11-20', '2026-11-21'],
    benchmarks: { sp500: [0, -0.5], nasdaq: [0, -0.8], kospi: [0, -1.1] },
    portfolio_current: [0, -0.6],
    asset_daily_returns: { CASH: [0, 0], NVDA: [0, -0.01], '005930': [0, -0.005], TLT: [0, 0.002] },
  },
});

const renderPage = () =>
  render(
    <MaskingProvider>
      <PerformanceAnalysisPage />
    </MaskingProvider>
  );

describe('PerformanceAnalysisPage - 포트폴리오 내재 변동성 진단 UI', () => {
  let fetchMock;

  beforeEach(() => {
    localStorage.clear();
    fetchMock = vi.fn((url) => {
      if (url.includes('/api/v1/risk/volatility')) {
        const is1M = url.includes('period=1M');
        const is3M = url.includes('period=3M');
        const period = is1M ? '1M' : is3M ? '3M' : '1Y';
        const base = makeMockVolatilityResponse(period);
        if (is1M) {
          base.portfolio = {
            ...base.portfolio,
            annualized_volatility: 18.4,
            daily_volatility_pct: 1.16,
            sp500_ratio: 1.35,
          };
        }
        if (url.includes('extra_tickers=AAPL')) {
          base.assets.push({
            ticker: 'AAPL',
            name: 'Apple Inc.',
            category_label: '미보유 편입',
            is_cash: false,
            is_added: true,
            valuation_krw: 0,
            weight: 0,
            annualized_volatility: 26.5,
            component_volatility: 0,
            volatility_share: 0,
          });
          base.covariance_matrix = base.covariance_matrix.map((row) => [...row, 120]);
          base.covariance_matrix.push([0, 120, 100, 20, 702.25]);
          base.drawdown_comparison.asset_daily_returns.AAPL = [0, -0.008];
        }
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(base),
        });
      }
      if (url.includes('/api/watchlist?country=KR')) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve([
              { id: 1, stock_code: '000660', stock_name: 'SK하이닉스', country: 'KR' },
            ]),
        });
      }
      if (url.includes('/api/watchlist?country=US')) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve([
              { id: 2, stock_code: 'AAPL', stock_name: 'Apple Inc.', country: 'US' },
            ]),
        });
      }
      if (url.includes('/api/stocks/search')) {
        return Promise.resolve({
          ok: true,
          json: () =>
            Promise.resolve([
              { stock_code: 'MSFT', stock_name: 'Microsoft Corp.', market: 'NASDAQ' },
            ]),
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    vi.stubGlobal('fetch', fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('구버전 샤프·소티노 UI 없이 내재 변동성 3열 KPI, 스펙트럼 게이지, 가이드 배너, 종목 테이블을 렌더링한다', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('포트폴리오 내재 변동성')).toBeInTheDocument();
    });

    // 구버전 레거시 UI 미존재 확인
    expect(screen.queryByText(/샤프 지수/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/소티노 지수/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/무위험 수익률/i)).not.toBeInTheDocument();

    // 3열 KPI 확인
    expect(screen.getByText('14.82%')).toBeInTheDocument();
    expect(screen.getByText('±0.93%')).toBeInTheDocument();
    expect(screen.getByText(/930,000/)).toBeInTheDocument();
    expect(screen.getByText(/S&P 500의 1\.09배/)).toBeInTheDocument();
    expect(screen.getByText('시장 유사')).toBeInTheDocument();

    // 벤치마크 스펙트럼 게이지 라벨 확인
    expect(screen.getAllByText('S&P 500').length).toBeGreaterThan(0);
    expect(screen.getAllByText('NASDAQ').length).toBeGreaterThan(0);
    expect(screen.getAllByText('KOSPI').length).toBeGreaterThan(0);

    // 액셀 자산 및 완충 자산 가이드 배너 확인
    expect(screen.getByText('액셀 자산')).toBeInTheDocument();
    expect(screen.queryByText('액셀 Top 3')).not.toBeInTheDocument();
    expect(screen.getByText('완충 자산')).toBeInTheDocument();

    // 종목별 변동성·기여도 테이블 데이터 확인
    expect(screen.getAllByText('NVIDIA').length).toBeGreaterThan(0);
    expect(screen.getAllByText('삼성전자').length).toBeGreaterThan(0);
    expect(screen.getAllByText('현금 (원화·달러 예수금)').length).toBeGreaterThan(0);
    expect(screen.getByText('59.51%')).toBeInTheDocument();
  });

  it('상단 기간 전환 버튼 클릭 시 해당 period로 API를 재호출하고 KPI를 갱신한다', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '1개월' }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/risk/volatility?period=1M'), expect.any(Object));
      expect(screen.getByText('18.40%')).toBeInTheDocument();
      expect(screen.getByText(/S&P 500의 1\.35배/)).toBeInTheDocument();
      expect(screen.getByText('공격적 (시장 상회)')).toBeInTheDocument();
    });
  });

  it('금액 마스킹 활성화 시 일평균 원화 체감 폭과 종목 평가액이 ***로 마스킹된다', async () => {
    localStorage.setItem('isMasked', 'true');
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    expect(screen.queryByText(/930,000/)).not.toBeInTheDocument();
    expect(screen.queryByText(/30,000,000/)).not.toBeInTheDocument();
    expect(screen.getAllByText(/\*\*\*/).length).toBeGreaterThan(0);
  });

  it('시각화 차트 카드에서 2종 차트 탭 전환과 차트 접기/펼치기 토글이 정상 동작한다', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    // 기본 활성 탭: 종목별 자체 변동성 vs 기여도
    const barTab = screen.getByRole('button', { name: '종목별 자체 변동성 vs 기여도' });
    const mddTab = screen.getByRole('button', { name: '벤치마크 대비 낙폭(MDD) 방어력' });
    expect(barTab).toBeInTheDocument();
    expect(mddTab).toBeInTheDocument();

    // S&P 500, NASDAQ 기준선 및 차트 영역 표시 확인
    expect(screen.getByTestId('risk-chart-panel')).toBeInTheDocument();
    expect(screen.getByTestId('volatility-bar-chart')).toBeInTheDocument();

    // MDD 방어력 탭으로 전환
    fireEvent.click(mddTab);
    expect(screen.queryByTestId('volatility-bar-chart')).not.toBeInTheDocument();
    expect(screen.getByTestId('mdd-line-chart')).toBeInTheDocument();

    // 차트 접기 / 차트 펼치기 토글
    const collapseBtn = screen.getByRole('button', { name: /차트 접기/ });
    fireEvent.click(collapseBtn);
    expect(screen.queryByTestId('risk-chart-panel')).not.toBeInTheDocument();

    const expandBtn = screen.getByRole('button', { name: /차트 펼치기/ });
    fireEvent.click(expandBtn);
    expect(screen.getByTestId('risk-chart-panel')).toBeInTheDocument();
  });

  it('매매 시뮬레이터 조작 시 서버 재요청 없이 즉시 변동성·현금 자동 정산·스펙트럼 마커가 갱신되고 현금 부족 경고를 표시한다', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    const initialFetchCount = fetchMock.mock.calls.length;

    // NVIDIA 행 찾기 및 전량매도 클릭
    const nvdaRow = screen.getByTestId('sim-row-NVDA');
    const sellAllBtn = nvdaRow.querySelector('button[data-action="sell-all"]');
    fireEvent.click(sellAllBtn);

    // 서버 재요청이 없어야 함
    expect(fetchMock.mock.calls.length).toBe(initialFetchCount);

    // 현금 자동 정산: 기존 현금 20,000,000 + NVIDIA 매도 30,000,000 = 50,000,000
    const cashRow = screen.getByTestId('sim-row-CASH');
    expect(cashRow).toHaveTextContent('50,000,000');

    // 변동성 증감 %p 배지 및 스펙트럼 게이지 '조정 후' 마커 표시 확인
    expect(screen.getByTestId('sim-delta-badge')).toHaveTextContent(/%p/);
    expect(screen.getByText(/조정 후/)).toBeInTheDocument();

    // NVIDIA 금액 직접 입력으로 현금 초과 매수 (기존 30,000,000 -> 60,000,000 = +30,000,000, 현금 20,000,000 초과 => -10,000,000 부족)
    const nvdaInput = screen.getByLabelText('NVIDIA 시뮬레이션 금액 입력');
    fireEvent.change(nvdaInput, { target: { value: '60000000' } });

    expect(screen.getByTestId('cash-shortage-badge')).toBeInTheDocument();
    expect(screen.getByTestId('cash-shortage-badge')).toHaveTextContent(/10,000,000/);

    // 빠른 매매 버튼(+500) 클릭 시 5,000,000원 증가 -> 부족 금액 15,000,000원
    const plus500Btn = nvdaRow.querySelector('button[data-action="add-500"]');
    fireEvent.click(plus500Btn);
    expect(screen.getByTestId('cash-shortage-badge')).toHaveTextContent(/15,000,000/);
  });

  it('여유자금 추가/인출 및 시뮬레이션 초기화가 동작하고 정렬 시에도 현금 행이 최상단에 고정된다', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    const cashRow = screen.getByTestId('sim-row-CASH');
    expect(cashRow).toHaveTextContent('20,000,000');

    // 여유자금 +500만, +1,000만, 0원 버튼 검증
    fireEvent.click(screen.getByRole('button', { name: '+500만' }));
    expect(screen.getByTestId('sim-row-CASH')).toHaveTextContent('25,000,000');

    fireEvent.click(screen.getByRole('button', { name: '+1,000만' }));
    expect(screen.getByTestId('sim-row-CASH')).toHaveTextContent('35,000,000');

    fireEvent.click(screen.getByRole('button', { name: '0원' }));
    expect(screen.getByTestId('sim-row-CASH')).toHaveTextContent('20,000,000');

    // 여유자금 직접 입력 (-5,000,000 인출) + NVIDIA 전량매도 후 초기화
    const extraCashInput = screen.getByLabelText('여유자금 추가/인출');
    fireEvent.change(extraCashInput, { target: { value: '-5000000' } });
    expect(screen.getByTestId('sim-row-CASH')).toHaveTextContent('15,000,000');

    const nvdaRow = screen.getByTestId('sim-row-NVDA');
    fireEvent.click(nvdaRow.querySelector('button[data-action="sell-all"]'));
    expect(screen.getByTestId('sim-row-CASH')).toHaveTextContent('45,000,000');

    // 시뮬레이션 초기화
    fireEvent.click(screen.getByRole('button', { name: /시뮬레이션 초기화/ }));
    expect(screen.getByTestId('sim-row-CASH')).toHaveTextContent('20,000,000');
    expect(screen.queryByTestId('sim-delta-badge')).not.toBeInTheDocument();

    // 정렬 시 현금 행 최상단 고정 확인 (자체 변동성순 오름차순/내림차순 모두)
    const volSortBtn = screen.getByRole('button', { name: '자체 변동성' });
    fireEvent.click(volSortBtn);
    let rows = screen.getAllByTestId(/^sim-row-/);
    expect(rows[0]).toHaveAttribute('data-testid', 'sim-row-CASH');

    fireEvent.click(volSortBtn);
    rows = screen.getAllByTestId(/^sim-row-/);
    expect(rows[0]).toHaveAttribute('data-testid', 'sim-row-CASH');

    const amountSortBtn = screen.getByRole('button', { name: '보유 금액' });
    fireEvent.click(amountSortBtn);
    rows = screen.getAllByTestId(/^sim-row-/);
    expect(rows[0]).toHaveAttribute('data-testid', 'sim-row-CASH');
  });

  it('미보유/관심종목 편입 테스트에서 관심종목·종목검색을 통해 신규 티커를 추가하고 매수 시뮬레이션 및 초기화할 수 있다', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    // 편입 테스트 모달 열기
    fireEvent.click(screen.getByRole('button', { name: /\+ 미보유\/관심종목 편입 테스트/ }));

    // 관심종목(KR/US) 로드 확인
    await waitFor(() => {
      expect(screen.getByText('SK하이닉스')).toBeInTheDocument();
      expect(screen.getByText('Apple Inc.')).toBeInTheDocument();
    });

    // 국내/미국 종목 검색 확인
    const searchInput = screen.getByPlaceholderText(/종목명 또는 티커 검색/);
    fireEvent.change(searchInput, { target: { value: 'MSFT' } });
    fireEvent.click(screen.getByRole('button', { name: '검색' }));

    await waitFor(() => {
      expect(screen.getByText('Microsoft Corp.')).toBeInTheDocument();
    });

    // 관심종목 AAPL 선택 -> extra_tickers=AAPL로 API 호출
    fireEvent.click(screen.getByRole('button', { name: /Apple Inc\./ }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('extra_tickers=AAPL'), expect.any(Object));
      expect(screen.getByTestId('sim-row-AAPL')).toBeInTheDocument();
    });

    // 편입된 AAPL에 +500 매수 시뮬레이션 -> 현금 20,000,000 -> 15,000,000 감소
    const aaplRow = screen.getByTestId('sim-row-AAPL');
    fireEvent.click(aaplRow.querySelector('button[data-action="add-500"]'));
    expect(screen.getByTestId('sim-row-CASH')).toHaveTextContent('15,000,000');

    // 시뮬레이션 초기화 시 편입 종목(AAPL)도 원상 복구
    fireEvent.click(screen.getByRole('button', { name: /시뮬레이션 초기화/ }));
    await waitFor(() => {
      expect(screen.queryByTestId('sim-row-AAPL')).not.toBeInTheDocument();
    });
  });

  it('8개 지표 옆 ⓘ 트리거로 팝오버를 열고 닫으며 개념·계산식만 클립보드에 복사할 수 있다', async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: writeTextMock },
      configurable: true,
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    const visibleMetricLabels = [
      /포트폴리오 내재 변동성 설명 보기/i,
      /평소 하루 평균 출렁임 설명 보기/i,
      /시장 대비 변동성 배수 설명 보기/i,
      /시장 지수 변동성.*설명 보기/i,
      /액셀 자산 · 완충 자산 분류 기준 설명 보기/i,
      /종목 자체 변동성 설명 보기/i,
      /흔들림 기여도.*설명 보기/i,
    ];

    for (const label of visibleMetricLabels) {
      expect(screen.getByRole('button', { name: label })).toBeInTheDocument();
    }

    // 팝오버 열기 -> ESC 닫기
    const kpiTrigger = screen.getByRole('button', { name: /포트폴리오 내재 변동성 설명 보기/i });
    fireEvent.click(kpiTrigger);
    expect(screen.getByRole('dialog', { name: '포트폴리오 내재 변동성' })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: '포트폴리오 내재 변동성' })).not.toBeInTheDocument();

    // MDD 탭 전환 후 mdd_defense 트리거 확인 및 복사 검증
    fireEvent.click(screen.getByRole('button', { name: /벤치마크 대비 낙폭\(MDD\) 방어력/ }));
    const mddTrigger = screen.getByRole('button', { name: /MDD 방어력 설명 보기/i });
    fireEvent.click(mddTrigger);

    const mddDialog = screen.getByRole('dialog', { name: 'MDD 방어력' });
    expect(mddDialog).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /설명 복사/i }));
    await waitFor(() => {
      expect(writeTextMock).toHaveBeenCalledTimes(1);
    });

    const copiedText = writeTextMock.mock.calls[0][0];
    expect(copiedText).toContain('[MDD 방어력]');
    expect(copiedText).toContain('개념:');
    expect(copiedText).toContain('계산 방법:');
    expect(copiedText).not.toContain('14.82');
    expect(copiedText).not.toContain('930,000');
    expect(screen.getByRole('button', { name: /복사됨/i })).toBeInTheDocument();

    // 외부 클릭(네이티브 popover light-dismiss)으로 닫힘
    fireEvent.pointerDown(document.body);
    fireEvent.pointerUp(document.body);
    expect(screen.queryByRole('dialog', { name: 'MDD 방어력' })).not.toBeInTheDocument();
  });

  it('액셀 자산과 완충 자산 카드에 Top 3 제한 없이 전체 종목과 대칭 헤더·칩 라벨을 표시한다', async () => {
    fetchMock.mockImplementationOnce(() => {
      const base = makeMockVolatilityResponse('1Y');
      base.assets = [
        ...base.assets,
        {
          ticker: 'META',
          name: 'Meta Platforms',
          category_label: '알파(성장)',
          is_cash: false,
          is_added: false,
          valuation_krw: 10000000,
          weight: 10.0,
          annualized_volatility: 35.0,
          component_volatility: 2.0,
          volatility_share: 15.0,
        },
        {
          ticker: 'GOOGL',
          name: 'Alphabet',
          category_label: '알파(성장)',
          is_cash: false,
          is_added: false,
          valuation_krw: 10000000,
          weight: 10.0,
          annualized_volatility: 28.0,
          component_volatility: 1.5,
          volatility_share: 12.0,
        },
      ];
      return Promise.resolve({ ok: true, json: () => Promise.resolve(base) });
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByText('액셀 자산')).toBeInTheDocument();
    });

    const accelCard = screen.getByTestId('risk-card-accel');
    const bufferCard = screen.getByTestId('risk-card-buffer');

    // 액셀 자산 4개 모두 표시 (Top 3 제한 없음) + 대칭 헤더 요약 (비중 30+30+10+10=80.0%, 기여도 59.51+30.36+15.0+12.0=116.87 -> 116.9%)
    expect(accelCard).toHaveTextContent('4개');
    expect(accelCard).toHaveTextContent('총 비중 80.0% · 기여도 116.9%');
    expect(accelCard).toHaveTextContent('NVIDIA');
    expect(accelCard).toHaveTextContent('삼성전자');
    expect(accelCard).toHaveTextContent('Meta Platforms');
    expect(accelCard).toHaveTextContent('Alphabet');
    expect(accelCard).toHaveTextContent('기여도 59.5% · 비중 30.0%');
    expect(accelCard).toHaveTextContent('기여도 12.0% · 비중 10.0%');

    // 완충 자산 2개 표시 (CASH 20% + TLT 20% = 40.0%, 기여도 0 + 10.13 = 10.1%)
    expect(bufferCard).toHaveTextContent('2개');
    expect(bufferCard).toHaveTextContent('총 비중 40.0% · 기여도 10.1%');
    expect(bufferCard).toHaveTextContent('현금 (원화·달러 예수금)');
    expect(bufferCard).toHaveTextContent('기여도 0.0% · 비중 20.0%');
    expect(bufferCard).toHaveTextContent('iShares 20+ Year Treasury');
    expect(bufferCard).toHaveTextContent('기여도 10.1% · 비중 20.0%');
  });

  it('실시간 매매 시뮬레이터에서 종목 금액 변경 시 액셀/완충 자산 분류·종목 수·총 비중·기여도가 실시간 재계산된다', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId('risk-card-accel')).toBeInTheDocument();
    });

    const accelCard = screen.getByTestId('risk-card-accel');
    const bufferCard = screen.getByTestId('risk-card-buffer');

    // 초기 상태: 액셀 2개 (NVDA 30% + 삼성전자 30% = 60.0%), 완충 2개 (CASH 20% + TLT 20% = 40.0%)
    expect(accelCard).toHaveTextContent('2개');
    expect(accelCard).toHaveTextContent('총 비중 60.0%');
    expect(bufferCard).toHaveTextContent('2개');
    expect(bufferCard).toHaveTextContent('총 비중 40.0%');

    // NVIDIA 전량매도 -> 액셀 1개(삼성전자 비중 30.0%), 완충 2개(CASH 50% + TLT 20% = 총 비중 70.0%)
    const nvdaRow = screen.getByTestId('sim-row-NVDA');
    fireEvent.click(nvdaRow.querySelector('button[data-action="sell-all"]'));

    expect(accelCard).toHaveTextContent('1개');
    expect(accelCard).not.toHaveTextContent('NVIDIA');
    expect(accelCard).toHaveTextContent('총 비중 30.0%');
    expect(bufferCard).toHaveTextContent('총 비중 70.0%');
    expect(bufferCard).toHaveTextContent('현금 (원화·달러 예수금)');
    expect(bufferCard).toHaveTextContent('기여도 0.0% · 비중 50.0%');
  });

  it('액셀·완충 공통 정렬 토글(기여도순/비중순) 전환 및 시뮬레이션 연동 시 두 카드 정렬·칩 지표 순서·현금 위치가 동기화된다', async () => {
    fetchMock.mockImplementationOnce(() => {
      const base = makeMockVolatilityResponse('1Y');
      base.assets = [
        {
          ticker: 'CASH',
          name: '현금 (원화·달러 예수금)',
          category_label: '현금',
          is_cash: true,
          valuation_krw: 20000000,
          weight: 20.0,
          annualized_volatility: 0,
          component_volatility: 0,
          volatility_share: 0,
        },
        {
          ticker: 'NVDA',
          name: 'NVIDIA',
          category_label: '알파(성장)',
          is_cash: false,
          valuation_krw: 15000000,
          weight: 15.0,
          annualized_volatility: 42.5,
          component_volatility: 8.82,
          volatility_share: 59.51,
        },
        {
          ticker: '005930',
          name: '삼성전자',
          category_label: '알파(성장)',
          is_cash: false,
          valuation_krw: 45000000,
          weight: 45.0,
          annualized_volatility: 24.1,
          component_volatility: 4.5,
          volatility_share: 30.36,
        },
        {
          ticker: 'TLT',
          name: 'iShares 20+ Year Treasury',
          category_label: '완충',
          is_cash: false,
          valuation_krw: 15000000,
          weight: 15.0,
          annualized_volatility: 12.0,
          component_volatility: 1.2,
          volatility_share: 8.13,
        },
        {
          ticker: 'SGOV',
          name: 'iShares 0-3 Month Treasury',
          category_label: '완충',
          is_cash: false,
          valuation_krw: 5000000,
          weight: 5.0,
          annualized_volatility: 1.2,
          component_volatility: 0.3,
          volatility_share: 2.0,
        },
      ];
      base.covariance_matrix = [
        [0, 0, 0, 0, 0],
        [0, 1806.25, 400, 50, 5],
        [0, 400, 580.81, 30, 3],
        [0, 50, 30, 144, 2],
        [0, 5, 3, 2, 1.44],
      ];
      return Promise.resolve({ ok: true, json: () => Promise.resolve(base) });
    });

    renderPage();

    await waitFor(() => {
      expect(screen.getByTestId('risk-accel-buffer-sort-toggle')).toBeInTheDocument();
    });

    const toggle = screen.getByTestId('risk-accel-buffer-sort-toggle');
    const accelCard = screen.getByTestId('risk-card-accel');
    const bufferCard = screen.getByTestId('risk-card-buffer');
    const getChipTickers = (card) =>
      Array.from(card.querySelectorAll('[data-chip-ticker]')).map((el) => el.dataset.chipTicker);

    // 기본(기여도순): 액셀 [NVDA, 005930], 완충 [TLT, SGOV, CASH]
    expect(within(toggle).getByRole('button', { name: '기여도순' })).toHaveAttribute(
      'aria-pressed',
      'true'
    );
    expect(getChipTickers(accelCard)).toEqual(['NVDA', '005930']);
    expect(getChipTickers(bufferCard)).toEqual(['TLT', 'SGOV', 'CASH']);
    expect(accelCard).toHaveTextContent('기여도 59.5% · 비중 15.0%');
    expect(bufferCard).toHaveTextContent('기여도 0.0% · 비중 20.0%');

    // 비중순 전환: 액셀 [005930, NVDA], 완충 [CASH, TLT, SGOV]
    fireEvent.click(within(toggle).getByRole('button', { name: '비중순' }));
    expect(within(toggle).getByRole('button', { name: '비중순' })).toHaveAttribute(
      'aria-pressed',
      'true'
    );
    expect(getChipTickers(accelCard)).toEqual(['005930', 'NVDA']);
    expect(getChipTickers(bufferCard)).toEqual(['CASH', 'TLT', 'SGOV']);
    expect(accelCard).toHaveTextContent('비중 45.0% · 기여도 30.4%');
    expect(bufferCard).toHaveTextContent('비중 20.0% · 기여도 0.0%');

    // 시뮬레이터에서 NVDA 전량 매도 -> 현금 비중 35%로 증가, 비중순에서 CASH 1위 유지
    const nvdaRow = screen.getByTestId('sim-row-NVDA');
    fireEvent.click(nvdaRow.querySelector('button[data-action="sell-all"]'));
    expect(getChipTickers(accelCard)).toEqual(['005930']);
    expect(getChipTickers(bufferCard)).toEqual(['CASH', 'TLT', 'SGOV']);
    expect(bufferCard).toHaveTextContent('비중 35.0% · 기여도 0.0%');

    // 다시 기여도순 전환 -> CASH 기여도 0.0%로 완충 끝으로 이동
    fireEvent.click(within(toggle).getByRole('button', { name: '기여도순' }));
    expect(getChipTickers(bufferCard)).toEqual(['TLT', 'SGOV', 'CASH']);
  });

  it('변동성 위치 스펙트럼에서 상단 0% ~ N%를 제거하고 하단 양끝 눈금, 3대 지수 색상 매칭·배수 카드 및 시뮬레이션 조정 후 마커 배수를 표시한다', async () => {
    renderPage();

    await waitFor(() => {
      expect(screen.getByText('3대 시장 지수 대비 변동성 위치 스펙트럼')).toBeInTheDocument();
    });

    // 우측 상단 0% ~ N% 제거 및 하단 양끝 눈금(0% (현금), 31%) 표시
    expect(screen.queryByText('0% ~ 31%')).not.toBeInTheDocument();
    const spectrumCard = screen.getByTestId('pc-volatility-spectrum');
    expect(spectrumCard).toHaveTextContent('0% (현금)');
    expect(spectrumCard).toHaveTextContent('31%');

    // 내 포트폴리오 마커에 %와 S&P 500 기준 배수 병기
    expect(spectrumCard).toHaveTextContent('내 포트폴리오 14.82% (1.09배)');

    // 3대 지수 점과 하단 3열 카드 1:1 색상 매칭 및 % + 배수 표기
    const expectedBenchmarks = [
      { key: 'sp500', label: 'S&P 500', color: '#00A870', vol: '13.61%', ratio: '1.00배' },
      { key: 'nasdaq', label: 'NASDAQ', color: '#D97706', vol: '19.31%', ratio: '1.42배' },
      { key: 'kospi', label: 'KOSPI', color: '#EC4899', vol: '26.40%', ratio: '1.94배' },
    ];

    expectedBenchmarks.forEach(({ key, label, color, vol, ratio }) => {
      const dot = screen.getByTestId(`pc-spectrum-dot-${key}`);
      const card = screen.getByTestId(`pc-spectrum-card-${key}`);
      expect(dot.className).toContain(color);
      expect(card.className).toContain(color);
      expect(card).toHaveTextContent(label);
      expect(card).toHaveTextContent(vol);
      expect(card).toHaveTextContent(ratio);
    });

    // NVIDIA 전량 매도 시뮬레이션 시 '조정 후' 마커에 갱신된 변동성과 배수 실시간 반영
    const nvdaRow = screen.getByTestId('sim-row-NVDA');
    fireEvent.click(nvdaRow.querySelector('button[data-action="sell-all"]'));
    expect(spectrumCard).toHaveTextContent('조정 후 7.85% (0.58배)');
  });

  it('PageShell 패딩·최대 폭 복구, 단일 h1 PageHeader, 종목 테이블 sticky 헤더 및 수치 tabular-nums가 적용된다', async () => {
    const { container } = renderPage();

    await waitFor(() => {
      expect(screen.getByTestId('sim-row-NVDA')).toBeInTheDocument();
    });

    expect(container.firstElementChild.className).toContain('max-w-7xl');
    expect(container.firstElementChild.className).toContain('px-6');
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
    expect(screen.getByRole('heading', { level: 1, name: '리스크 관리' })).toBeInTheDocument();

    const table = screen.getByTestId('sim-row-NVDA').closest('table');
    const thead = table.querySelector('thead');
    expect(thead.className).toContain('sticky');
    expect(thead.className).toContain('top-0');
    expect(screen.getByText('14.82%').className).toContain('tabular-nums');
    expect(within(screen.getByTestId('sim-row-NVDA')).getByText('30.0%').className).toContain('tabular-nums');
  });
});
