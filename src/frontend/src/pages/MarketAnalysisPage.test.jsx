import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import MarketAnalysisPage from './MarketAnalysisPage';
import { MaskingProvider } from '../contexts/MaskingContext';
import { makeRebalancingSignal } from '../test/fixtures';

// fetch API 모킹
const mockFetch = vi.fn();
global.fetch = mockFetch;

const mockHistoricalData = {
  labels: ["2026-06-01", "2026-06-02", "2026-06-03"],
  prices: [5100.0, 5150.0, 5120.0],
  mdd: [0.0, 0.0, -0.58],
  vix: [15.2, 14.8, 16.1]
};

const mockStatsData = {
  yearly: [
    {
      year: 2026,
      close_price: 5120.0,
      return_rate: 8.5,
      mdd: -3.5
    }
  ],
  monthly: [
    {
      year: 2026,
      month: 6,
      close_price: 5120.0,
      return_rate: 1.2,
      mdd: -1.5
    }
  ]
};

const mockComparisonData = [
  {
    year: 2026,
    kospi: 5.4,
    kosdaq: 3.2,
    sp500: 8.5,
    nasdaq: 12.1
  },
  {
    year: 2025,
    kospi: -2.1,
    kosdaq: 1.5,
    sp500: 15.2,
    nasdaq: 22.0
  }
];

describe('MarketAnalysisPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    
    // 기본 API 호출 응답 모킹
    mockFetch.mockImplementation((url) => {
      if (url.includes('/api/market/analysis/historical')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(mockHistoricalData),
        });
      }
      if (url.includes('/api/market/analysis/stats')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(mockStatsData),
        });
      }
      if (url.includes('/api/market/analysis/comparison')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(mockComparisonData),
        });
      }
      if (url.includes('/api/market/rebalancing-signal')) {
        return Promise.resolve({
          ok: true,
          json: () => Promise.resolve(makeRebalancingSignal()),
        });
      }
      return Promise.reject(new Error('Unknown API endpoint'));
    });
  });

  it('기본적으로 "지수별 상세 분석" 탭과 기본 차트/테이블이 정상적으로 로드되는지 확인한다', async () => {
    render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    // 타이틀 확인
    expect(screen.getByText('지수분석')).toBeDefined();

    // 탭 이름 확인
    expect(screen.getByText('지수별 상세 분석')).toBeDefined();
    expect(screen.getByText('4대 지수 연간 수익률 비교')).toBeDefined();

    // 로딩이 끝날 때까지 대기
    await waitFor(() => {
      expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
    });

    // 기본 지수 KOSPI, KOSDAQ, S&P 500, NASDAQ 버튼이 있는지 확인
    expect(screen.getByRole('button', { name: /S&P 500/i })).toBeDefined();
    expect(screen.getByRole('button', { name: /KOSPI/i })).toBeDefined();

    // 지수 데이터 테이블 렌더링 검증 (기본 월별 탭 상태 검증)
    expect(screen.getByText(/2026년 6월/)).toBeDefined();
    expect(screen.getByText('+1.20%')).toBeDefined();
    expect(screen.getByText('-1.50%')).toBeDefined();
  });

  it('탭을 클릭하면 "4대 지수 연간 수익률 비교" 화면으로 전환된다', async () => {
    render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    const compTab = screen.getByText('4대 지수 연간 수익률 비교');
    fireEvent.click(compTab);

    // 테이블 헤더 및 데이터 렌더링 검증
    await waitFor(() => {
      expect(screen.getByText('연도별 지수 수익률 비교')).toBeDefined();
      expect(screen.getByText('2025')).toBeDefined();
      // KOSPI 2025년 수익률 -2.10% 확인
      expect(screen.getByText('-2.10%')).toBeDefined();
      // S&P 500 2025년 수익률 +15.20% 확인
      expect(screen.getByText('+15.20%')).toBeDefined();
    });
  });

  it('MDD 차트 하단에 VIX 변동성 지수(S&P 500) 차트와 최근 VIX 수치가 렌더링된다', async () => {
    render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    await waitFor(() => {
      expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
    });

    // VIX 변동성 지수 타이틀 렌더링 확인
    expect(screen.getByText(/VIX 변동성 지수 \(S&P 500\)/)).toBeDefined();

    // 최근 VIX 값 렌더링 확인 (mockHistoricalData의 마지막 값: 16.1 -> 16.10)
    expect(screen.getByText('16.10')).toBeDefined();
  });

  it('VIX 수치에 따라 4단계 상태 배지(안정/주의/경고/위기)가 올바른 텍스트와 색상으로 렌더링된다', async () => {
    // 1) 20 미만: 안정 (#10B981) - mockHistoricalData.vix[2] = 16.1
    const { unmount } = render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    await waitFor(() => {
      expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
    });

    const stableBadge = screen.getByTestId('vix-status-badge');
    expect(stableBadge).toBeDefined();
    expect(stableBadge.textContent).toBe('안정');
    unmount();

    // 2) 20 이상 30 미만: 주의 (#F59E0B)
    const mockHistoricalForVix = (vixValues) => {
      mockFetch.mockImplementation((url) => {
        if (url.includes('/api/market/analysis/historical')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve({ ...mockHistoricalData, vix: vixValues }),
          });
        }
        if (url.includes('/api/market/analysis/stats')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockStatsData) });
        }
        if (url.includes('/api/market/rebalancing-signal')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(makeRebalancingSignal()),
          });
        }
        return Promise.reject(new Error('Unknown API endpoint'));
      });
    };

    mockHistoricalForVix([20.0, 22.5, 25.4]);

    const renderCaution = render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('25.40')).toBeDefined();
    });
    const cautionBadge = screen.getByTestId('vix-status-badge');
    expect(cautionBadge.textContent).toBe('주의');
    renderCaution.unmount();

    // 3) 30 이상 40 미만: 경고 (#EF4444)
    mockHistoricalForVix([25.0, 31.0, 35.8]);

    const renderWarning = render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('35.80')).toBeDefined();
    });
    const warningBadge = screen.getByTestId('vix-status-badge');
    expect(warningBadge.textContent).toBe('경고');
    renderWarning.unmount();

    // 4) 40 이상: 위기 (#991B1B)
    mockHistoricalForVix([35.0, 42.0, 48.5]);

    const renderCrisis = render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('48.50')).toBeDefined();
    });
    const crisisBadge = screen.getByTestId('vix-status-badge');
    expect(crisisBadge.textContent).toBe('위기');
    renderCrisis.unmount();
  });

  it('VIX 차트에 20(주의), 30(경고), 40(위기) 기준선(ReferenceLine) 라벨이 렌더링된다', async () => {
    render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    await waitFor(() => {
      expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
    });

    // ReferenceLine 라벨 텍스트 존재 확인
    expect(screen.getByText(/주의 20/)).toBeDefined();
    expect(screen.getByText(/경고 30/)).toBeDefined();
    expect(screen.getByText(/위기 40/)).toBeDefined();
  });

  describe('getVixStatus 헬퍼 함수 경계값 검증', () => {
    it('null, undefined, NaN 입력 시 null을 반환한다', async () => {
      const { getVixStatus } = await import('./MarketAnalysisPage');
      expect(getVixStatus(null)).toBeNull();
      expect(getVixStatus(undefined)).toBeNull();
      expect(getVixStatus(NaN)).toBeNull();
    });

    it('20 미만은 안정 상태(Green #10B981)를 반환한다', async () => {
      const { getVixStatus } = await import('./MarketAnalysisPage');
      const status = getVixStatus(19.99);
      expect(status.level).toBe('stable');
      expect(status.label).toBe('안정');
      expect(status.color).toBe('#10B981');
    });

    it('20 이상 30 미만은 주의 상태(Amber #F59E0B)를 반환한다', async () => {
      const { getVixStatus } = await import('./MarketAnalysisPage');
      const status20 = getVixStatus(20.0);
      expect(status20.level).toBe('caution');
      expect(status20.label).toBe('주의');
      expect(status20.color).toBe('#F59E0B');

      const status29 = getVixStatus(29.99);
      expect(status29.level).toBe('caution');
      expect(status29.label).toBe('주의');
    });

    it('30 이상 40 미만은 경고 상태(Red #EF4444)를 반환한다', async () => {
      const { getVixStatus } = await import('./MarketAnalysisPage');
      const status30 = getVixStatus(30.0);
      expect(status30.level).toBe('warning');
      expect(status30.label).toBe('경고');
      expect(status30.color).toBe('#EF4444');

      const status39 = getVixStatus(39.99);
      expect(status39.level).toBe('warning');
      expect(status39.label).toBe('경고');
    });

    it('40 이상은 위기 상태(Deep Crimson #991B1B)를 반환한다', async () => {
      const { getVixStatus } = await import('./MarketAnalysisPage');
      const status40 = getVixStatus(40.0);
      expect(status40.level).toBe('crisis');
      expect(status40.label).toBe('위기');
      expect(status40.color).toBe('#991B1B');

      const status80 = getVixStatus(80.5);
      expect(status80.level).toBe('crisis');
      expect(status80.label).toBe('위기');
    });
  });

  describe('VIX Info 안내 팝오버 인터랙션 검증', () => {
    it('VIX 차트 타이틀 옆에 Info 안내 아이콘 버튼이 렌더링된다', async () => {
      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      const infoButton = screen.getByTestId('vix-info-button');
      expect(infoButton).toBeDefined();
      expect(infoButton.getAttribute('aria-label')).toBe('VIX 지표 안내');
    });

    it('Info 아이콘 마우스 호버 시 VIX 개념 및 4단계 기준선 안내 팝오버가 표시되고 마우스 아웃 시 닫힌다', async () => {
      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      const infoContainer = screen.getByTestId('vix-info-container');
      
      // 초기에는 팝오버가 보이지 않음
      expect(screen.queryByTestId('vix-info-popover')).toBeNull();

      // 마우스 진입 시 팝오버 표시
      fireEvent.mouseEnter(infoContainer);
      const popover = screen.getByTestId('vix-info-popover');
      expect(popover).toBeDefined();
      
      // VIX 개념 및 기준선 텍스트 검증
      expect(screen.getByText(/CBOE S&P 500 변동성 지수/)).toBeDefined();
      expect(screen.getByText(/안정 \(20 미만\)/)).toBeDefined();
      expect(screen.getByText(/주의 \(20 ~ 30\)/)).toBeDefined();
      expect(screen.getByText(/경고 \(30 ~ 40\)/)).toBeDefined();
      expect(screen.getByText(/위기 \(40 이상\)/)).toBeDefined();

      // 마우스 벗어날 시 팝오버 닫힘
      fireEvent.mouseLeave(infoContainer);
      await waitFor(() => {
        expect(screen.queryByTestId('vix-info-popover')).toBeNull();
      });
    });

    it('Info 아이콘 클릭 시 팝오버가 토글되고 외부 클릭 시 자연스럽게 닫힌다', async () => {
      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      const infoButton = screen.getByTestId('vix-info-button');

      // 클릭 시 팝오버 열림
      fireEvent.click(infoButton);
      expect(screen.getByTestId('vix-info-popover')).toBeDefined();

      // 다시 클릭 시 팝오버 닫힘 (토글)
      fireEvent.click(infoButton);
      await waitFor(() => {
        expect(screen.queryByTestId('vix-info-popover')).toBeNull();
      });

      // 다시 열기
      fireEvent.click(infoButton);
      expect(screen.getByTestId('vix-info-popover')).toBeDefined();

      // 외부(문서 바깥 영역) 클릭 시 닫힘
      fireEvent.mouseDown(document.body);
      await waitFor(() => {
        expect(screen.queryByTestId('vix-info-popover')).toBeNull();
      });
    });
  });

  describe('통합 차트 및 상관관계 인사이트', () => {
    it('지수 종가, MDD, VIX가 1개의 통합 차트 컨테이너 내 3단 밀착 서브플롯으로 렌더링된다', async () => {
      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      // 통합 차트 컨테이너 존재 검증
      expect(screen.getByTestId('integrated-market-chart')).toBeDefined();

      // 상단 요약 바에 3대 지표가 모여있는지 검증
      expect(screen.getByText(/최근 종가/)).toBeDefined();
      expect(screen.getByText(/최근 MDD/)).toBeDefined();
      expect(screen.getByText(/최근 VIX/)).toBeDefined();
    });

    it('선택된 기간 내 최대 공포(VIX 최고치)와 최대 낙폭(MDD 바닥) 상관관계 인사이트 칩이 올바르게 렌더링된다', async () => {
      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      // 상관관계 인사이트 컨테이너 존재 검증
      const statsContainer = screen.getByTestId('correlation-stats-container');
      expect(statsContainer).toBeDefined();

      // mockHistoricalData 기준:
      // vix: [15.2, 14.8, 16.1] -> 최대 VIX는 2026-06-03의 16.10, 당시 MDD는 -0.58%
      // mdd: [0.0, 0.0, -0.58] -> 최대 낙폭(MDD 바닥)은 2026-06-03의 -0.58%, 당시 VIX는 16.10
      expect(screen.getByTestId('max-vix-chip')).toBeDefined();
      expect(screen.getByTestId('worst-mdd-chip')).toBeDefined();
      expect(screen.getByText(/기간 내 최대 공포 \(VIX 최고치\)/)).toBeDefined();
      expect(screen.getByText(/기간 내 최대 낙폭 \(MDD 바닥\)/)).toBeDefined();
    });
  });

  describe('비교 탭 지연 로딩(Lazy Loading) 및 상태 캐싱 검증', () => {
    it('최초 마운트 시에는 individual 관련 API만 호출되고 comparison API는 호출되지 않는다', async () => {
      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      // historical과 stats API는 호출되었는지 확인
      const historicalCalls = mockFetch.mock.calls.filter(call => call[0].includes('/api/market/analysis/historical'));
      const statsCalls = mockFetch.mock.calls.filter(call => call[0].includes('/api/market/analysis/stats'));
      expect(historicalCalls.length).toBeGreaterThanOrEqual(1);
      expect(statsCalls.length).toBeGreaterThanOrEqual(1);

      // comparison API는 호출되지 않아야 함
      const comparisonCalls = mockFetch.mock.calls.filter(call => call[0].includes('/api/market/analysis/comparison'));
      expect(comparisonCalls.length).toBe(0);
    });

    it('비교 탭을 처음 클릭할 때 comparison API가 1회 호출되고, 탭을 왕복 전환해도 중복 재호출되지 않는다', async () => {
      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      // 마운트 직후 comparison 호출 0회 확인
      let comparisonCalls = mockFetch.mock.calls.filter(call => call[0].includes('/api/market/analysis/comparison'));
      expect(comparisonCalls.length).toBe(0);

      // 1) "4대 지수 연간 수익률 비교" 탭 클릭
      fireEvent.click(screen.getByText('4대 지수 연간 수익률 비교'));

      // 비교 테이블 로드 완료 확인
      await waitFor(() => {
        expect(screen.getByText('연도별 지수 수익률 비교')).toBeDefined();
      });

      comparisonCalls = mockFetch.mock.calls.filter(call => call[0].includes('/api/market/analysis/comparison'));
      expect(comparisonCalls.length).toBe(1);

      // 2) "지수별 상세 분석" 탭으로 복귀
      fireEvent.click(screen.getByText('지수별 상세 분석'));
      await waitFor(() => {
        expect(screen.getByTestId('integrated-market-chart')).toBeDefined();
      });

      // 3) 다시 "4대 지수 연간 수익률 비교" 탭으로 전환
      fireEvent.click(screen.getByText('4대 지수 연간 수익률 비교'));
      await waitFor(() => {
        expect(screen.getByText('연도별 지수 수익률 비교')).toBeDefined();
      });

      // 캐싱되어 추가 API 호출이 없어야 함 (호출 횟수 여전히 1)
      comparisonCalls = mockFetch.mock.calls.filter(call => call[0].includes('/api/market/analysis/comparison'));
      expect(comparisonCalls.length).toBe(1);
    });

    it('비교 탭 클릭 후 데이터 요청 중에는 로딩 인디케이터가 표시된다', async () => {
      let resolveComparison;
      mockFetch.mockImplementation((url) => {
        if (url.includes('/api/market/analysis/historical')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(mockHistoricalData),
          });
        }
        if (url.includes('/api/market/analysis/stats')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(mockStatsData),
          });
        }
        if (url.includes('/api/market/analysis/comparison')) {
          return new Promise((resolve) => {
            resolveComparison = resolve;
          });
        }
        if (url.includes('/api/market/rebalancing-signal')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(makeRebalancingSignal()),
          });
        }
        return Promise.reject(new Error('Unknown API endpoint'));
      });

      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      // 비교 탭 클릭
      fireEvent.click(screen.getByText('4대 지수 연간 수익률 비교'));

      // 로딩 화면 표시 검증
      expect(screen.getByText(/금융 데이터를 분석 중입니다/)).toBeDefined();

      // 응답 해결
      resolveComparison({
        ok: true,
        json: () => Promise.resolve(mockComparisonData),
      });

      // 로딩 종료 및 데이터 표시 검증
      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
        expect(screen.getByText('연도별 지수 수익률 비교')).toBeDefined();
      });
    });

    it('비교 데이터 로드 실패 시 에러 UI가 표시되고 "다시 시도" 버튼을 누르면 재호출한다', async () => {
      let failComparison = true;
      mockFetch.mockImplementation((url) => {
        if (url.includes('/api/market/analysis/historical')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(mockHistoricalData),
          });
        }
        if (url.includes('/api/market/analysis/stats')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(mockStatsData),
          });
        }
        if (url.includes('/api/market/analysis/comparison')) {
          if (failComparison) {
            return Promise.resolve({
              ok: false,
              status: 500,
            });
          }
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(mockComparisonData),
          });
        }
        if (url.includes('/api/market/rebalancing-signal')) {
          return Promise.resolve({
            ok: true,
            json: () => Promise.resolve(makeRebalancingSignal()),
          });
        }
        return Promise.reject(new Error('Unknown API endpoint'));
      });

      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      await waitFor(() => {
        expect(screen.queryByText(/금융 데이터를 분석 중입니다/)).toBeNull();
      });

      // 비교 탭 클릭 -> 실패 응답
      fireEvent.click(screen.getByText('4대 지수 연간 수익률 비교'));

      // 에러 UI 및 다시 시도 버튼 검증
      await waitFor(() => {
        expect(screen.getByText('오류가 발생했습니다')).toBeDefined();
        expect(screen.getByRole('button', { name: /다시 시도/ })).toBeDefined();
      });

      // 재시도 시 성공하도록 변경 후 클릭
      failComparison = false;
      fireEvent.click(screen.getByRole('button', { name: /다시 시도/ }));

      // 성공 후 비교 테이블 렌더링 확인
      await waitFor(() => {
        expect(screen.queryByText('오류가 발생했습니다')).toBeNull();
        expect(screen.getByText('연도별 지수 수익률 비교')).toBeDefined();
      });
    });
  });

  describe('동적 리밸런싱 신호 상태 카드', () => {
    it('현재 판정 국면 배지, S&P 500 종가·ATH·MDD, VIX·최근 N거래일 최고 VIX, 연속 일수, 참고 주식 비중을 표시한다', async () => {
      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      const card = await screen.findByTestId('rebalancing-signal-card');
      await waitFor(() => {
        expect(within(card).getByTestId('signal-phase-badge').textContent).toBe(
          '공포 1단계 관찰 중 (조정장)'
        );
      });

      expect(within(card).getByText('2026-06-03')).toBeDefined();
      expect(within(card).getByText('5,120.50')).toBeDefined();
      expect(within(card).getByText('5,800.00')).toBeDefined();
      expect(within(card).getByText('-11.72%')).toBeDefined();
      expect(within(card).getByText('24.30')).toBeDefined();
      expect(within(card).getByText(/최근 20거래일 최고/)).toBeDefined();
      expect(within(card).getByText('26.80')).toBeDefined();
      expect(within(card).getByTestId('signal-progress-value').textContent).toBe('2 / 3거래일');
      expect(within(card).getByText('72.45%')).toBeDefined();
      expect(within(card).getByText(/목표 80%/)).toBeDefined();
    });

    it('알림 ON/OFF, 검사 시각, 공포 1~3단계 임계값과 확정 일수, 환원 기준표를 표시한다', async () => {
      const customSignal = makeRebalancingSignal({
        recovery_consecutive_days: 4,
        thresholds: {
          enabled: false,
          check_time: '08:15',
          vix_lookback_days: 20,
          confirm_days: 3,
          initial_alert_cooldown_days: 5,
          recovery_mdd_threshold: -2.0,
          recovery_vix_threshold: 20.0,
          recovery_confirm_days: 20,
          stages: [
            { stage: 1, name: '조정장', mdd_threshold: -9.5, vix_threshold: 20.0, target_stock_ratio: 80.0 },
            { stage: 2, name: '약세장', mdd_threshold: -19.0, vix_threshold: 30.0, target_stock_ratio: 90.0 },
            { stage: 3, name: '패닉/위기', mdd_threshold: -29.0, vix_threshold: 40.0, target_stock_ratio: 95.0 },
          ],
        },
      });
      mockFetch.mockImplementation((url) => {
        if (url.includes('/api/market/analysis/historical')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHistoricalData) });
        }
        if (url.includes('/api/market/analysis/stats')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockStatsData) });
        }
        if (url.includes('/api/market/rebalancing-signal')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(customSignal) });
        }
        return Promise.reject(new Error('Unknown API endpoint'));
      });

      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      const card = await screen.findByTestId('rebalancing-signal-card');
      await waitFor(() => {
        expect(within(card).getByTestId('signal-alert-enabled-badge').textContent).toBe('알림 OFF');
      });

      expect(within(card).getByText(/08:15/)).toBeDefined();
      expect(within(card).getByText(/3거래일 확정/)).toBeDefined();

      const table = within(card).getByRole('table', { name: /공포 1~3단계 기준표/ });
      expect(within(table).getByText('조정장')).toBeDefined();
      expect(within(table).getByText('≤ -9.5%')).toBeDefined();
      expect(within(table).getByText('≥ 20.0')).toBeDefined();
      expect(within(table).getByText('80%')).toBeDefined();
      expect(within(table).getByText('약세장')).toBeDefined();
      expect(within(table).getByText('≤ -19.0%')).toBeDefined();
      expect(within(table).getByText('≥ 30.0')).toBeDefined();
      expect(within(table).getByText('90%')).toBeDefined();
      expect(within(table).getByText('패닉/위기')).toBeDefined();
      expect(within(table).getByText('≤ -29.0%')).toBeDefined();
      expect(within(table).getByText('≥ 40.0')).toBeDefined();
      expect(within(table).getByText('95%')).toBeDefined();

      const recoveryRow = within(card).getByTestId('signal-recovery-criteria');
      expect(within(recoveryRow).getByText(/MDD > -2\.0%/)).toBeDefined();
      expect(within(recoveryRow).getByText(/VIX < 20\.0/)).toBeDefined();
      expect(within(recoveryRow).getByText(/연속 20거래일 안착/)).toBeDefined();
      expect(within(recoveryRow).getByText(/70%/)).toBeDefined();
      expect(within(recoveryRow).getByText(/4 \/ 20거래일/)).toBeDefined();
    });

    it('신호 API 로딩 상태를 표시한 뒤 완료되면 지표가 렌더링된다', async () => {
      let resolveSignal;
      mockFetch.mockImplementation((url) => {
        if (url.includes('/api/market/analysis/historical')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHistoricalData) });
        }
        if (url.includes('/api/market/analysis/stats')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockStatsData) });
        }
        if (url.includes('/api/market/rebalancing-signal')) {
          return new Promise((resolve) => {
            resolveSignal = resolve;
          });
        }
        return Promise.reject(new Error('Unknown API endpoint'));
      });

      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      const card = await screen.findByTestId('rebalancing-signal-card');
      expect(within(card).getByText(/신호 상태를 불러오는 중/)).toBeDefined();

      resolveSignal({
        ok: true,
        json: () => Promise.resolve(makeRebalancingSignal({ phase: 'NORMAL', phase_label: '평시', raw_stage: 0, target_stock_ratio: 70.0, consecutive_days: { '1': 0, '2': 0, '3': 0 } })),
      });

      await waitFor(() => {
        expect(within(card).queryByText(/신호 상태를 불러오는 중/)).toBeNull();
        expect(within(card).getByTestId('signal-phase-badge').textContent).toBe('평시');
      });
    });

    it('신호 API 오류 시에도 차트 영역을 막지 않고 오류 메시지와 재시도 버튼을 표시한다', async () => {
      let failSignal = true;
      mockFetch.mockImplementation((url) => {
        if (url.includes('/api/market/analysis/historical')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHistoricalData) });
        }
        if (url.includes('/api/market/analysis/stats')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockStatsData) });
        }
        if (url.includes('/api/market/rebalancing-signal')) {
          if (failSignal) {
            return Promise.resolve({ ok: false, status: 500 });
          }
          return Promise.resolve({
            ok: true,
            json: () =>
              Promise.resolve(
                makeRebalancingSignal({
                  phase: 'FEAR_CONFIRMED',
                  phase_label: '공포 2단계 확정 (약세장)',
                  raw_stage: 2,
                  confirmed_stage: 2,
                  target_stock_ratio: 90.0,
                  consecutive_days: { '1': 5, '2': 3, '3': 0 },
                })
              ),
          });
        }
        return Promise.reject(new Error('Unknown API endpoint'));
      });

      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      const card = await screen.findByTestId('rebalancing-signal-card');
      await waitFor(() => {
        expect(within(card).getByTestId('signal-error-state')).toBeDefined();
      });

      // 기존 통합 차트는 정상적으로 렌더링되어야 함
      expect(screen.getByTestId('integrated-market-chart')).toBeDefined();

      // 재시도 시 정상 복구
      failSignal = false;
      fireEvent.click(within(card).getByRole('button', { name: /다시 시도/ }));

      await waitFor(() => {
        expect(within(card).queryByTestId('signal-error-state')).toBeNull();
        expect(within(card).getByTestId('signal-phase-badge').textContent).toBe(
          '공포 2단계 확정 (약세장)'
        );
      });
    });

    it('포트폴리오 참고 주식 비중이 null이거나 환원 안착 진행 중일 때 깨짐 없이 표시한다', async () => {
      mockFetch.mockImplementation((url) => {
        if (url.includes('/api/market/analysis/historical')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHistoricalData) });
        }
        if (url.includes('/api/market/analysis/stats')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockStatsData) });
        }
        if (url.includes('/api/market/rebalancing-signal')) {
          return Promise.resolve({
            ok: true,
            json: () =>
              Promise.resolve(
                makeRebalancingSignal({
                  phase: 'RECOVERY_WATCH',
                  phase_label: '환원 안착 진행 중 (12/20)',
                  raw_stage: 0,
                  confirmed_stage: 1,
                  target_stock_ratio: 80.0,
                  recovery_consecutive_days: 12,
                  portfolio_stock_ratio: null,
                  consecutive_days: { '1': 0, '2': 0, '3': 0 },
                })
              ),
          });
        }
        return Promise.reject(new Error('Unknown API endpoint'));
      });

      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      const card = await screen.findByTestId('rebalancing-signal-card');
      await waitFor(() => {
        expect(within(card).getByTestId('signal-phase-badge').textContent).toBe(
          '환원 안착 진행 중 (12/20)'
        );
      });

      expect(within(card).getByTestId('signal-progress-value').textContent).toBe('12 / 20거래일');
      expect(within(card).getByTestId('signal-portfolio-ratio').textContent).toBe('-');
      expect(within(card).getByText(/조회 불가/)).toBeDefined();
    });

    it('소수 목표 주식 비중(82.5%)을 반올림 없이 보존하고 FEAR_HOLD 국면에서는 환원 안착 진행으로 표시한다', async () => {
      mockFetch.mockImplementation((url) => {
        if (url.includes('/api/market/analysis/historical')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockHistoricalData) });
        }
        if (url.includes('/api/market/analysis/stats')) {
          return Promise.resolve({ ok: true, json: () => Promise.resolve(mockStatsData) });
        }
        if (url.includes('/api/market/rebalancing-signal')) {
          return Promise.resolve({
            ok: true,
            json: () =>
              Promise.resolve(
                makeRebalancingSignal({
                  phase: 'FEAR_HOLD',
                  phase_label: '공포 1단계 유지 중 (조정장)',
                  raw_stage: 0,
                  confirmed_stage: 1,
                  target_stock_ratio: 82.5,
                  recovery_consecutive_days: 0,
                  consecutive_days: { '1': 0, '2': 0, '3': 0 },
                  thresholds: {
                    enabled: true,
                    check_time: '07:30',
                    vix_lookback_days: 20,
                    confirm_days: 3,
                    initial_alert_cooldown_days: 5,
                    recovery_mdd_threshold: -2.0,
                    recovery_vix_threshold: 20.0,
                    recovery_confirm_days: 20,
                    stages: [
                      { stage: 1, name: '조정장', mdd_threshold: -9.5, vix_threshold: 20.0, target_stock_ratio: 82.5 },
                      { stage: 2, name: '약세장', mdd_threshold: -19.0, vix_threshold: 30.0, target_stock_ratio: 90.0 },
                      { stage: 3, name: '패닉/위기', mdd_threshold: -29.0, vix_threshold: 40.0, target_stock_ratio: 95.0 },
                    ],
                  },
                })
              ),
          });
        }
        return Promise.reject(new Error('Unknown API endpoint'));
      });

      render(
        <MaskingProvider>
          <MarketAnalysisPage />
        </MaskingProvider>
      );

      const card = await screen.findByTestId('rebalancing-signal-card');
      await waitFor(() => {
        expect(within(card).getByTestId('signal-phase-badge').textContent).toBe(
          '공포 1단계 유지 중 (조정장)'
        );
      });

      // FEAR_HOLD에서는 확정 유지 중인 사이클을 미확정 0/3으로 오인하지 않도록 환원 안착 기준으로 표시
      expect(within(card).getByText('환원 안착 연속')).toBeDefined();
      expect(within(card).getByTestId('signal-progress-value').textContent).toBe('0 / 20거래일');
      // 소수 목표 주식 비중(82.5%) 보존 확인
      expect(within(card).getByText(/목표 82\.5%/)).toBeDefined();
      const table = within(card).getByRole('table', { name: /공포 1~3단계 기준표/ });
      expect(within(table).getByText('82.5%')).toBeDefined();
    });
  });

  it('PageShell·단일 h1 PageHeader와 클린 라이트 토큰 및 RebalancingSignalCard 보존을 만족한다', async () => {
    const { container } = render(
      <MaskingProvider>
        <MarketAnalysisPage />
      </MaskingProvider>
    );

    await screen.findByTestId('rebalancing-signal-card');
    expect(container.firstElementChild.className).toContain('max-w-7xl');
    expect(container.firstElementChild.className).toContain('px-6');
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
    expect(screen.getByRole('heading', { level: 1, name: '지수분석' })).toBeDefined();
    expect(container.innerHTML).not.toContain('rounded-[2rem]');
    expect(container.innerHTML).not.toContain('rounded-[2.5rem]');
    expect(container.innerHTML).not.toContain('shadow-xl');
  });
});



