import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within, act } from '@testing-library/react';
import { MaskingProvider } from '../../contexts/MaskingContext';
import MobileRiskSection from './MobileRiskSection';

const makeMockVolatilityResponse = (period = '1Y') => ({
  period,
  as_of_date: '2026-11-22',
  total_valuation_krw: 100000000,
  portfolio: {
    annualized_volatility: period === '1M' ? 18.4 : 14.82,
    daily_volatility_pct: period === '1M' ? 1.16 : 0.93,
    daily_volatility_krw: period === '1M' ? 1160000 : 930000,
    sp500_ratio: period === '1M' ? 1.35 : 1.09,
    nasdaq_ratio: 0.77,
    kospi_ratio: 0.56,
  },
  benchmarks: {
    sp500: { ticker: '^GSPC', name: 'S&P 500', annualized_volatility: 13.61, max_mdd: -8.4 },
    nasdaq: { ticker: '^IXIC', name: 'NASDAQ', annualized_volatility: 19.31, max_mdd: -13.2 },
    kospi: { ticker: '^KS11', name: 'KOSPI', annualized_volatility: 26.4, max_mdd: -18.5 },
  },
  assets: [
    {
      ticker: 'CASH',
      name: '원화·달러 현금',
      category_label: '현금',
      is_cash: true,
      valuation_krw: 20000000,
      weight: 20.0,
      annualized_volatility: 0.0,
      volatility_share: 0.0,
    },
    {
      ticker: 'NVDA',
      name: 'NVIDIA',
      category_label: '알파(성장)',
      is_cash: false,
      valuation_krw: 15000000,
      weight: 15.0,
      annualized_volatility: 42.5,
      volatility_share: 59.51,
    },
    {
      ticker: '005930',
      name: '삼성전자',
      category_label: '코어(지수)',
      is_cash: false,
      valuation_krw: 45000000,
      weight: 45.0,
      annualized_volatility: 24.1,
      volatility_share: 30.36,
    },
    {
      ticker: 'TLT',
      name: '미국 장기채',
      category_label: '채권',
      is_cash: false,
      valuation_krw: 20000000,
      weight: 20.0,
      annualized_volatility: 12.0,
      volatility_share: 10.13,
    },
  ],
  drawdown_comparison: {
    dates: ['2026-11-20', '2026-11-21'],
    benchmarks: { sp500: [0, -0.5], nasdaq: [0, -0.8], kospi: [0, -1.1] },
    portfolio_current: [0, -0.6],
  },
});

const renderSection = (props = {}) =>
  render(
    <MaskingProvider>
      <MobileRiskSection {...props} />
    </MaskingProvider>
  );

describe('MobileRiskSection', () => {
  let fetchMock;

  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    fetchMock = vi.fn((url) => {
      const urlStr = String(url);
      const period = urlStr.includes('period=1M')
        ? '1M'
        : urlStr.includes('period=3M')
        ? '3M'
        : '1Y';
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(makeMockVolatilityResponse(period)),
      });
    });
    global.fetch = fetchMock;
  });

  it('마운트 시 기본 1Y 기간으로 API를 호출하고 로딩 스켈레톤을 표시한 뒤 리스크 진단 지표를 렌더링해야 한다', async () => {
    renderSection();

    expect(screen.getByText(/리스크 데이터를 불러오는 중/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/risk/volatility?period=1Y'), expect.any(Object));
    expect(screen.getByText('시장 유사')).toBeInTheDocument();
    expect(screen.getByText('±0.93%')).toBeInTheDocument();
    expect(screen.getByText(/930,000/)).toBeInTheDocument();
    expect(screen.getByText(/S&P 500의 1\.09배/)).toBeInTheDocument();
    expect(screen.getByText('액셀 자산')).toBeInTheDocument();
    expect(screen.queryByText('액셀 Top 3')).not.toBeInTheDocument();
    expect(screen.getByText('완충 자산')).toBeInTheDocument();

    // Read-Only 확인: 입력 폼/저장 버튼 없음
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.queryByRole('spinbutton')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /저장/i })).not.toBeInTheDocument();
  });

  it('기간 전환 버튼(1개월, 3개월) 클릭 시 해당 기간으로 재조회해야 한다', async () => {
    renderSection();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '1개월' }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/risk/volatility?period=1M'), expect.any(Object));
      expect(screen.getByText('18.40%')).toBeInTheDocument();
      expect(screen.getByText('공격적 (시장 상회)')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '3개월' }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/risk/volatility?period=3M'), expect.any(Object));
    });
  });

  it('금액 마스킹 활성화 시 하루 평균 원화 출렁임과 종목 보유금액이 마스킹되어야 한다', async () => {
    localStorage.setItem('isMasked', 'true');
    renderSection();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    expect(screen.queryByText(/930,000/)).not.toBeInTheDocument();
    expect(screen.queryByText(/45,000,000/)).not.toBeInTheDocument();
    const maskedEls = screen.getAllByText(/\*\*\*/);
    expect(maskedEls.length).toBeGreaterThanOrEqual(4);
  });

  it('종목 정렬 기준 변경 시 현금은 최상단에 고정되고 비현금 종목만 정렬되어야 한다', async () => {
    renderSection();

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });

    // 기본(기여도순): CASH -> NVDA(59.51%) -> 005930(30.36%) -> TLT(10.13%)
    let rows = screen.getAllByTestId(/^mobile-risk-asset-/);
    expect(rows.map((r) => r.dataset.ticker)).toEqual(['CASH', 'NVDA', '005930', 'TLT']);

    // 보유금액순 클릭: CASH -> 005930(45M) -> TLT(20M) -> NVDA(15M)
    fireEvent.click(screen.getByRole('button', { name: '보유금액순' }));
    rows = screen.getAllByTestId(/^mobile-risk-asset-/);
    expect(rows.map((r) => r.dataset.ticker)).toEqual(['CASH', '005930', 'TLT', 'NVDA']);

    // 자체 변동성순 클릭: CASH -> NVDA(42.5) -> 005930(24.1) -> TLT(12.0)
    fireEvent.click(screen.getByRole('button', { name: '자체 변동성순' }));
    rows = screen.getAllByTestId(/^mobile-risk-asset-/);
    expect(rows.map((r) => r.dataset.ticker)).toEqual(['CASH', 'NVDA', '005930', 'TLT']);
  });

  it('API 요청 실패 시 에러 카드가 노출되고 다시 시도 클릭 시 재조회해야 한다', async () => {
    fetchMock.mockRejectedValueOnce(new Error('Network Error'));
    renderSection();

    await waitFor(() => {
      expect(screen.getByText(/내재 변동성 데이터를 불러오는 데 실패했습니다/i)).toBeInTheDocument();
    });

    const retryBtn = screen.getByRole('button', { name: /다시 시도/i });
    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(screen.getByText('14.82%')).toBeInTheDocument();
    });
  });

  it('8개 지표 옆 ⓘ 트리거를 탭하면 바텀시트가 열리고 닫기·딤드·ESC로 닫히며 설명 복사가 동작해야 한다', async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: writeTextMock },
      configurable: true,
    });

    renderSection();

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

    // 바텀시트 열기 -> 닫기 버튼으로 닫기
    fireEvent.click(screen.getByRole('button', { name: /포트폴리오 내재 변동성 설명 보기/i }));
    expect(screen.getByRole('dialog', { name: '포트폴리오 내재 변동성' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '닫기' }));
    expect(screen.queryByRole('dialog', { name: '포트폴리오 내재 변동성' })).not.toBeInTheDocument();

    // 바깥 클릭 폴백으로 닫기
    fireEvent.click(screen.getByRole('button', { name: /평소 하루 평균 출렁임 설명 보기/i }));
    const dailyVolDialog = screen.getByRole('dialog', { name: '평소 하루 평균 출렁임' });
    expect(dailyVolDialog.tagName).toBe('DIALOG');
    vi.spyOn(dailyVolDialog, 'getBoundingClientRect').mockReturnValue({
      left: 0,
      right: 390,
      top: 500,
      bottom: 844,
      width: 390,
      height: 344,
      x: 0,
      y: 500,
      toJSON: () => ({}),
    });
    fireEvent.pointerDown(dailyVolDialog, { clientX: 100, clientY: 100 });
    fireEvent.pointerUp(dailyVolDialog, { clientX: 100, clientY: 100 });
    expect(screen.queryByRole('dialog', { name: '평소 하루 평균 출렁임' })).not.toBeInTheDocument();

    // MDD 탭 전환 -> mdd_defense 바텀시트 열기 -> 설명 복사 -> 네이티브 close 닫기
    fireEvent.click(screen.getByRole('tab', { name: /MDD 방어력/i }));
    fireEvent.click(screen.getByRole('button', { name: /MDD 방어력 설명 보기/i }));
    const mddDialog = screen.getByRole('dialog', { name: 'MDD 방어력' });
    expect(mddDialog.tagName).toBe('DIALOG');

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

    act(() => {
      mddDialog.close();
    });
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
          valuation_krw: 10000000,
          weight: 10.0,
          annualized_volatility: 35.0,
          volatility_share: 15.0,
        },
        {
          ticker: 'GOOGL',
          name: 'Alphabet',
          category_label: '알파(성장)',
          is_cash: false,
          valuation_krw: 10000000,
          weight: 10.0,
          annualized_volatility: 28.0,
          volatility_share: 12.0,
        },
      ];
      return Promise.resolve({ ok: true, json: () => Promise.resolve(base) });
    });

    renderSection();

    await waitFor(() => {
      expect(screen.getByText('액셀 자산')).toBeInTheDocument();
    });

    const accelCard = screen.getByTestId('mobile-risk-card-accel');
    const bufferCard = screen.getByTestId('mobile-risk-card-buffer');

    // 액셀 자산 4개 모두 표시 (Top 3 제한 없음) + 대칭 헤더 요약 (비중 15+45+10+10=80.0%, 기여도 59.51+30.36+15.0+12.0=116.87 -> 116.9%)
    expect(accelCard).toHaveTextContent('4개');
    expect(accelCard).toHaveTextContent('총 비중 80.0% · 기여도 116.9%');
    expect(accelCard).toHaveTextContent('NVIDIA');
    expect(accelCard).toHaveTextContent('삼성전자');
    expect(accelCard).toHaveTextContent('Meta Platforms');
    expect(accelCard).toHaveTextContent('Alphabet');
    expect(accelCard).toHaveTextContent('기여도 59.5% · 비중 15.0%');
    expect(accelCard).toHaveTextContent('기여도 12.0% · 비중 10.0%');

    // 완충 자산 2개 표시 (CASH 20% + TLT 20% = 40.0%, 기여도 0 + 10.13 = 10.1%)
    expect(bufferCard).toHaveTextContent('2개');
    expect(bufferCard).toHaveTextContent('총 비중 40.0% · 기여도 10.1%');
    expect(bufferCard).toHaveTextContent('원화·달러 현금');
    expect(bufferCard).toHaveTextContent('기여도 0.0% · 비중 20.0%');
    expect(bufferCard).toHaveTextContent('미국 장기채');
    expect(bufferCard).toHaveTextContent('기여도 10.1% · 비중 20.0%');
  });

  it('액셀·완충 공통 정렬 토글(기여도순/비중순) 전환 시 두 카드 정렬·칩 지표 순서·현금 위치가 동기화되고 하단 리스트 현금 고정은 유지된다', async () => {
    fetchMock.mockImplementationOnce(() => {
      const base = makeMockVolatilityResponse('1Y');
      base.assets = [
        {
          ticker: 'CASH',
          name: '원화·달러 현금',
          category_label: '현금',
          is_cash: true,
          valuation_krw: 20000000,
          weight: 20.0,
          annualized_volatility: 0,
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
          volatility_share: 30.36,
        },
        {
          ticker: 'TLT',
          name: '미국 장기채',
          category_label: '완충',
          is_cash: false,
          valuation_krw: 15000000,
          weight: 15.0,
          annualized_volatility: 12.0,
          volatility_share: 8.13,
        },
        {
          ticker: 'SGOV',
          name: '초단기 국채',
          category_label: '완충',
          is_cash: false,
          valuation_krw: 5000000,
          weight: 5.0,
          annualized_volatility: 1.2,
          volatility_share: 2.0,
        },
      ];
      return Promise.resolve({ ok: true, json: () => Promise.resolve(base) });
    });

    const { container } = renderSection();

    await waitFor(() => {
      expect(screen.getByTestId('mobile-accel-buffer-sort-toggle')).toBeInTheDocument();
    });

    const toggle = screen.getByTestId('mobile-accel-buffer-sort-toggle');
    const accelCard = screen.getByTestId('mobile-risk-card-accel');
    const bufferCard = screen.getByTestId('mobile-risk-card-buffer');

    const getChipTickers = (card) =>
      Array.from(card.querySelectorAll('[data-chip-ticker]')).map((el) => el.dataset.chipTicker);

    // 기본(기여도순): 액셀 [NVDA, 005930], 완충 [TLT, SGOV, CASH] (현금 고정 없음)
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

    // 하단 종목별 변동성 & 기여도 리스트는 여전히 CASH 최상단 고정
    const bottomRows = Array.from(container.querySelectorAll('[data-ticker]'));
    expect(bottomRows[0].dataset.ticker).toBe('CASH');
  });

  it('변동성 위치 스펙트럼에서 상단 0% ~ N%를 제거하고 하단 양끝 눈금, 핀 배수 병기, 3대 지수 색상 매칭·배수 카드를 표시한다', async () => {
    renderSection();

    await waitFor(() => {
      expect(screen.getByText('시장 지수 대비 변동성 위치')).toBeInTheDocument();
    });

    // 우측 상단 0% ~ N% 문구 제거 및 하단 양끝 눈금(0%, 31%) 표시
    expect(screen.queryByText('0% ~ 31%')).not.toBeInTheDocument();
    const spectrumCard = screen.getByTestId('mobile-volatility-spectrum');
    expect(spectrumCard).toHaveTextContent('0%');
    expect(spectrumCard).toHaveTextContent('31%');

    // 내 포폴 핀에 %와 S&P 500 기준 배수 병기
    expect(spectrumCard).toHaveTextContent('내 포폴 14.82% (1.09배)');

    // 3대 지수 점과 하단 3열 카드 1:1 색상 매칭 및 % + 배수 표기
    const expectedBenchmarks = [
      { key: 'sp500', label: 'S&P 500', color: '#00A870', vol: '13.61%', ratio: '1.00배' },
      { key: 'nasdaq', label: 'NASDAQ', color: '#D97706', vol: '19.31%', ratio: '1.42배' },
      { key: 'kospi', label: 'KOSPI', color: '#EC4899', vol: '26.40%', ratio: '1.94배' },
    ];

    expectedBenchmarks.forEach(({ key, label, color, vol, ratio }) => {
      const dot = screen.getByTestId(`mobile-spectrum-dot-${key}`);
      const card = screen.getByTestId(`mobile-spectrum-card-${key}`);
      expect(dot.className).toContain(color);
      expect(card.className).toContain(color);
      expect(card).toHaveTextContent(label);
      expect(card).toHaveTextContent(vol);
      expect(card).toHaveTextContent(ratio);
    });
  });
});
