import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import MobileRiskChartsCard from './MobileRiskChartsCard';

const makeAssets = (count) => {
  const list = [
    {
      ticker: 'CASH',
      name: '원화 현금',
      is_cash: true,
      weight: 10,
      annualized_volatility: 0,
      volatility_share: 0,
    },
  ];
  for (let i = 1; i <= count; i++) {
    list.push({
      ticker: `TICK${i}`,
      name: `종목${i}`,
      is_cash: false,
      weight: 90 / count,
      annualized_volatility: 15 + i,
      volatility_share: 20 - i * 0.5,
    });
  }
  return list;
};

const mockBenchmarks = {
  sp500: { annualized_volatility: 14.5 },
  nasdaq: { annualized_volatility: 20.1 },
  kospi: { annualized_volatility: 17.2 },
};

const mockDrawdown = {
  dates: ['2026-10-01', '2026-10-15', '2026-11-01'],
  benchmarks: {
    sp500: [0, -2.5, -1.0],
    nasdaq: [0, -4.1, -2.2],
    kospi: [0, -3.2, -2.8],
  },
  portfolio_current: [0, -2.0, -0.8],
};

describe('MobileRiskChartsCard', () => {
  it('기본으로 변동성 vs 기여도 탭이 활성화되고, MDD 방어력 탭으로 전환되어야 한다', () => {
    render(
      <MobileRiskChartsCard
        assets={makeAssets(5)}
        benchmarks={mockBenchmarks}
        drawdownComparison={mockDrawdown}
      />
    );

    const barTab = screen.getByRole('tab', { name: /변동성 vs 기여도/i });
    const mddTab = screen.getByRole('tab', { name: /MDD 방어력/i });

    expect(barTab).toHaveAttribute('aria-selected', 'true');
    expect(mddTab).toHaveAttribute('aria-selected', 'false');
    expect(screen.getByTestId('mobile-volatility-bar-chart')).toBeInTheDocument();
    expect(screen.queryByTestId('mobile-mdd-line-chart')).not.toBeInTheDocument();

    fireEvent.click(mddTab);

    expect(barTab).toHaveAttribute('aria-selected', 'false');
    expect(mddTab).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByTestId('mobile-volatility-bar-chart')).not.toBeInTheDocument();
    expect(screen.getByTestId('mobile-mdd-line-chart')).toBeInTheDocument();
  });

  it('접기/펼치기 버튼 클릭 시 차트 패널이 숨겨지고 다시 표시되어야 한다', () => {
    render(
      <MobileRiskChartsCard
        assets={makeAssets(5)}
        benchmarks={mockBenchmarks}
        drawdownComparison={mockDrawdown}
      />
    );

    expect(screen.getByTestId('mobile-risk-chart-panel')).toBeInTheDocument();

    const collapseBtn = screen.getByRole('button', { name: /차트 접기/i });
    fireEvent.click(collapseBtn);

    expect(screen.queryByTestId('mobile-risk-chart-panel')).not.toBeInTheDocument();
    const expandBtn = screen.getByRole('button', { name: /차트 펼치기/i });
    fireEvent.click(expandBtn);

    expect(screen.getByTestId('mobile-risk-chart-panel')).toBeInTheDocument();
  });

  it('비현금 보유 종목이 8개 이하일 때 전체 보기 토글 버튼이 노출되지 않아야 한다', () => {
    render(
      <MobileRiskChartsCard
        assets={makeAssets(8)}
        benchmarks={mockBenchmarks}
        drawdownComparison={mockDrawdown}
      />
    );

    expect(screen.queryByTestId('risk-bar-toggle-all')).not.toBeInTheDocument();
    expect(screen.getByTestId('mobile-volatility-bar-chart')).toHaveAttribute('data-visible-count', '8');
  });

  it('비현금 보유 종목이 10개 이상일 때 기본 상위 8개만 표시하고 전체 보기 토글 시 전체가 표시되어야 한다', () => {
    render(
      <MobileRiskChartsCard
        assets={makeAssets(10)}
        benchmarks={mockBenchmarks}
        drawdownComparison={mockDrawdown}
      />
    );

    const chart = screen.getByTestId('mobile-volatility-bar-chart');
    expect(chart).toHaveAttribute('data-visible-count', '8');

    const toggleBtn = screen.getByTestId('risk-bar-toggle-all');
    expect(toggleBtn).toHaveTextContent(/전체 보기/i);

    fireEvent.click(toggleBtn);
    expect(screen.getByTestId('mobile-volatility-bar-chart')).toHaveAttribute('data-visible-count', '10');
    expect(toggleBtn).toHaveTextContent(/상위 8개만 보기/i);

    fireEvent.click(toggleBtn);
    expect(screen.getByTestId('mobile-volatility-bar-chart')).toHaveAttribute('data-visible-count', '8');
  });

  it('변동성 vs 기여도 차트에서 플로팅 툴팁 없이 막대 끝에 자체 변동성과 기여도 수치가 직접 표기되어야 한다', () => {
    const assets = [
      {
        ticker: 'NVDA',
        name: '엔비디아',
        is_cash: false,
        weight: 50,
        annualized_volatility: 42.3,
        volatility_share: 65.4,
      },
      {
        ticker: 'AAPL',
        name: '애플',
        is_cash: false,
        weight: 50,
        annualized_volatility: 21.8,
        volatility_share: 34.6,
      },
    ];

    const { container } = render(
      <MobileRiskChartsCard
        assets={assets}
        benchmarks={mockBenchmarks}
        drawdownComparison={mockDrawdown}
      />
    );

    const chart = screen.getByTestId('mobile-volatility-bar-chart');
    expect(container.querySelector('.recharts-tooltip-wrapper')).not.toBeInTheDocument();
    expect(chart).toHaveTextContent('42.3%');
    expect(chart).toHaveTextContent('65.4%');
    expect(chart).toHaveTextContent('21.8%');
    expect(chart).toHaveTextContent('34.6%');
    expect(chart).toHaveTextContent('S&P 14.5%');
    expect(chart).toHaveTextContent('NDX 20.1%');
  });

  it('MDD 방어력 차트에서 플로팅 툴팁이 제거되고 상단 고정 요약 바에 최신 일자 기준 낙폭이 표시되어야 한다', () => {
    const { container } = render(
      <MobileRiskChartsCard
        assets={makeAssets(3)}
        benchmarks={mockBenchmarks}
        drawdownComparison={mockDrawdown}
      />
    );

    fireEvent.click(screen.getByRole('tab', { name: /MDD 방어력/i }));

    expect(container.querySelector('.recharts-tooltip-wrapper')).not.toBeInTheDocument();

    const summaryBar = screen.getByTestId('mobile-mdd-summary-bar');
    expect(summaryBar).toHaveTextContent('2026-11-01');
    expect(summaryBar).toHaveTextContent('내 포트폴리오');
    expect(summaryBar).toHaveTextContent('-0.80%');
    expect(summaryBar).toHaveTextContent('S&P 500');
    expect(summaryBar).toHaveTextContent('-1.00%');
    expect(summaryBar).toHaveTextContent('NASDAQ');
    expect(summaryBar).toHaveTextContent('-2.20%');
    expect(summaryBar).toHaveTextContent('KOSPI');
    expect(summaryBar).toHaveTextContent('-2.80%');
  });

  it('MDD 시점 탐색 컨트롤 조작 시 선택 날짜와 상단 요약 바 수치가 갱신되고 데이터 변경 시 최신 일자로 초기화되어야 한다', () => {
    const { rerender } = render(
      <MobileRiskChartsCard
        assets={makeAssets(3)}
        benchmarks={mockBenchmarks}
        drawdownComparison={mockDrawdown}
      />
    );

    fireEvent.click(screen.getByRole('tab', { name: /MDD 방어력/i }));

    const slider = screen.getByRole('slider', { name: /MDD 시점 탐색/i });
    expect(slider).toHaveAttribute('min', '0');
    expect(slider).toHaveAttribute('max', '2');
    expect(slider).toHaveValue('2');
    expect(slider).toHaveAttribute('aria-valuetext', '2026-11-01');

    fireEvent.change(slider, { target: { value: '1' } });

    const summaryBar = screen.getByTestId('mobile-mdd-summary-bar');
    expect(summaryBar).toHaveTextContent('2026-10-15');
    expect(summaryBar).toHaveTextContent('-2.00%');
    expect(summaryBar).toHaveTextContent('-2.50%');
    expect(summaryBar).toHaveTextContent('-4.10%');
    expect(summaryBar).toHaveTextContent('-3.20%');
    expect(slider).toHaveAttribute('aria-valuetext', '2026-10-15');

    const updatedDrawdown = {
      dates: ['2026-11-10', '2026-12-01'],
      benchmarks: {
        sp500: [-0.5, -0.2],
        nasdaq: [-1.1, -0.4],
        kospi: [-0.9, -0.7],
      },
      portfolio_current: [-0.3, -0.1],
    };

    rerender(
      <MobileRiskChartsCard
        assets={makeAssets(3)}
        benchmarks={mockBenchmarks}
        drawdownComparison={updatedDrawdown}
      />
    );

    expect(summaryBar).toHaveTextContent('2026-12-01');
    expect(summaryBar).toHaveTextContent('-0.10%');
    expect(screen.getByRole('slider', { name: /MDD 시점 탐색/i })).toHaveValue('1');
  });
});
