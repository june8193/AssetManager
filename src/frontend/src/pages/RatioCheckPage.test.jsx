import React from 'react';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach, vi } from 'vitest';
import RatioCheckPage, { renderCustomizedLabel } from './RatioCheckPage';
import { installFakeFetch } from '../test/fakeHttp';
import { renderWithProviders } from '../test/renderWithProviders';
import { makeRatioTargets, makeRatioHierarchy } from '../test/fixtures';

describe('RatioCheckPage', () => {
  let fakeHttp;
  const mockTargets = makeRatioTargets();
  const mockHierarchy = makeRatioHierarchy();

  const installRatioRoutes = ({
    targets = mockTargets,
    hierarchy = mockHierarchy,
  } = {}) => {
    fakeHttp = installFakeFetch({
      'GET /api/ratios/targets': targets,
      'GET /api/ratios/hierarchy': hierarchy,
      'POST /api/ratios/targets': { message: '저장 완료' },
    });
  };

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('로딩 중일 때 로딩 스피너/메시지를 표시한다', () => {
    fakeHttp = installFakeFetch({
      'GET /api/ratios/targets': () => new Promise(() => {}),
      'GET /api/ratios/hierarchy': () => new Promise(() => {}),
    });

    renderWithProviders(<RatioCheckPage />);
    expect(screen.getByText(/자산 비중 데이터를 불러오는 중/i)).toBeDefined();
  });

  it('에러 발생 시 에러 메시지를 표시한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/ratios/targets': mockTargets,
      'GET /api/ratios/hierarchy': { status: 500, body: { detail: 'API 에러 발생' } },
    });

    renderWithProviders(<RatioCheckPage />);
    expect(await screen.findByText(/API 에러 발생/i)).toBeDefined();
  });

  it('초기 렌더링 시 대분류 항목 및 비중이 올바르게 나타난다', async () => {
    installRatioRoutes();
    renderWithProviders(<RatioCheckPage />);

    expect(await screen.findByText('주식')).toBeDefined();
    expect(screen.getByText('자산 비중 점검')).toBeDefined();
    expect(screen.getByText('현금')).toBeDefined();
    expect(screen.getAllByText('50.0%').length).toBeGreaterThanOrEqual(2);
  });

  it('대분류 클릭 시 중분류 단계로 드릴다운되고 Breadcrumb이 업데이트된다', async () => {
    installRatioRoutes();
    renderWithProviders(<RatioCheckPage />);

    fireEvent.click(await screen.findByText('주식'));

    expect(screen.getByText('국내주식')).toBeDefined();
    expect(screen.getByText('해외주식')).toBeDefined();
    expect(screen.getByTestId('breadcrumb-major').textContent).toBe('주식');
  });

  it('중분류 클릭 시 종목 단계로 드릴다운되고 아코디언으로 계좌 정보가 토글된다', async () => {
    installRatioRoutes();
    renderWithProviders(<RatioCheckPage />);

    fireEvent.click(await screen.findByText('주식'));
    fireEvent.click(screen.getByText('해외주식'));

    expect(screen.getByText(/애플/i)).toBeDefined();
    expect(screen.getByText(/AAPL/i)).toBeDefined();
    expect(screen.queryByText(/6066-7729/i)).toBeNull();

    fireEvent.click(screen.getByText(/애플/i));
    expect(screen.getByText(/6066-7729/i)).toBeDefined();
    expect(screen.getByText(/880-8864-2912-0/i)).toBeDefined();

    fireEvent.click(screen.getByText(/애플/i));
    expect(screen.queryByText(/6066-7729/i)).toBeNull();

    fireEvent.click(screen.getByText(/애플/i));
    fireEvent.click(screen.getByTestId('breadcrumb-major'));
    fireEvent.click(screen.getByText('해외주식'));
    expect(screen.queryByText(/6066-7729/i)).toBeNull();
  });

  it('소분류 단계에서 여러 개의 자산을 클릭하면 동시에 모두 펼쳐지고 Breadcrumb 클릭 시 최상위로 복구된다', async () => {
    installRatioRoutes({
      hierarchy: [
        {
          category_name: '주식',
          category_type: 'major',
          current_value: 50000000,
          current_ratio: 100.0,
          children: [
            {
              category_name: '해외주식',
              category_type: 'sub',
              current_value: 50000000,
              current_ratio: 100.0,
              children: [
                {
                  name: '애플',
                  ticker: 'AAPL',
                  valuation_krw: 30000000,
                  current_ratio: 60.0,
                  accounts: [
                    { account_id: 3, account_name: '6066-7729', provider: '키움', alias: '연금', quantity: 50, valuation_krw: 30000000 },
                  ],
                },
                {
                  name: '마이크로소프트',
                  ticker: 'MSFT',
                  valuation_krw: 20000000,
                  current_ratio: 40.0,
                  accounts: [
                    { account_id: 4, account_name: '1234-5678', provider: '미래', alias: '일반', quantity: 20, valuation_krw: 20000000 },
                  ],
                },
              ],
            },
          ],
        },
      ],
    });

    renderWithProviders(<RatioCheckPage />);

    fireEvent.click(await screen.findByText('주식'));
    fireEvent.click(screen.getByText('해외주식'));

    fireEvent.click(screen.getByText(/애플/i));
    fireEvent.click(screen.getByText(/마이크로소프트/i));
    expect(screen.getByText(/6066-7729/i)).toBeDefined();
    expect(screen.getByText(/1234-5678/i)).toBeDefined();

    fireEvent.click(screen.getByText('포트폴리오'));
    expect(screen.getByText('주식')).toBeDefined();
  });

  it('renderCustomizedLabel 함수가 비중 1% 이상만 렌더링한다', () => {
    const { rerender } = renderWithProviders(
      <svg>
        {renderCustomizedLabel({ cx: 200, cy: 200, midAngle: 45, outerRadius: 100, fill: '#6366f1', percent: 0.528, name: '주식' })}
      </svg>
    );
    expect(screen.getByText('주식')).toBeDefined();
    expect(screen.getByText('52.8%')).toBeDefined();

    rerender(
      <svg>
        {renderCustomizedLabel({ cx: 200, cy: 200, midAngle: 45, outerRadius: 100, fill: '#6366f1', percent: 0.005, name: '소액자산' })}
      </svg>
    );
    expect(screen.queryByText('소액자산')).toBeNull();
  });

  it('소분류 단계에서 계좌 정보가 원본 배열을 변이하지 않고 평가액 내림차순으로 정렬된다', async () => {
    const originalAccounts = [
      { account_id: 3, account_name: '소액계좌', provider: '키움', alias: '연금', quantity: 10, valuation_krw: 10000000 },
      { account_id: 4, account_name: '고액계좌', provider: '미래', alias: '개인', quantity: 40, valuation_krw: 40000000 },
    ];
    installRatioRoutes({
      hierarchy: [
        {
          category_name: '주식',
          category_type: 'major',
          current_value: 50000000,
          children: [
            {
              category_name: '해외주식',
              category_type: 'sub',
              current_value: 50000000,
              children: [
                {
                  name: '애플',
                  ticker: 'AAPL',
                  valuation_krw: 50000000,
                  accounts: originalAccounts,
                },
              ],
            },
          ],
        },
      ],
    });

    renderWithProviders(<RatioCheckPage />);

    fireEvent.click(await screen.findByText('주식'));
    fireEvent.click(screen.getByText('해외주식'));
    fireEvent.click(screen.getByText(/애플/i));

    const elementHigh = screen.getByText('고액계좌(개인)');
    const elementLow = screen.getByText('소액계좌(연금)');
    expect(elementHigh.compareDocumentPosition(elementLow) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(originalAccounts.map((a) => a.account_id)).toEqual([3, 4]);
  });

  it('투자 계산기 탭에서 비중 계산, 자동채우기, 저장 요청이 정상 작동한다', async () => {
    installRatioRoutes();
    renderWithProviders(<RatioCheckPage />);

    fireEvent.click(await screen.findByText('투자 계산기'));

    expect(screen.getByText('포트폴리오 추가 투자금 입력')).toBeDefined();
    expect(screen.getByText('전체 자산 목표 비중 설정')).toBeDefined();
    expect(screen.getByText(/현재 자산 비중/i)).toBeDefined();
    expect(screen.getByText(/목표 자산 비중/i)).toBeDefined();

    fireEvent.change(screen.getByTestId('additional-cash-input'), { target: { value: '50000000' } });

    const inputs = screen.getAllByRole('spinbutton');
    fireEvent.change(inputs[1], { target: { value: '70' } });
    const saveButton = screen.getByRole('button', { name: /목표 비중 저장/i });
    expect(saveButton.disabled).toBe(true);
    expect(screen.getByText(/비중 합계가 정확히 100%여야 저장이 활성화됩니다/i)).toBeDefined();

    const autoFillButtons = screen.getAllByText('자동채우기');
    fireEvent.click(autoFillButtons[1]);
    expect(saveButton.disabled).toBe(false);

    fireEvent.change(inputs[1], { target: { value: '60' } });
    fireEvent.change(inputs[2], { target: { value: '40' } });

    expect(screen.getByText(/추가 매수: \+40,000,000원/i)).toBeDefined();
    expect(screen.getByText(/추가 매수: \+10,000,000원/i)).toBeDefined();

    const alertSpy = vi.spyOn(window, 'alert');
    fireEvent.click(saveButton);
    await waitFor(() => {
      const postReq = fakeHttp.requests.find((r) => r.method === 'POST' && r.pathname === '/api/ratios/targets');
      expect(postReq).toBeDefined();
      expect(postReq.body).toEqual(
        expect.arrayContaining([
          expect.objectContaining({ category_name: '주식', category_type: 'major', target_percentage: 60 }),
          expect.objectContaining({ category_name: '현금', category_type: 'major', target_percentage: 40 }),
        ])
      );
      expect(screen.getByText('목표 비중이 성공적으로 저장되었습니다.')).toBeInTheDocument();
    });
    expect(alertSpy).not.toHaveBeenCalled();
  });

  it('하위 레벨 진입 시 고대비 멀티컬러 팔레트가 적용되어 서로 다른 색상이 지정된다', async () => {
    installRatioRoutes();
    renderWithProviders(<RatioCheckPage />);

    fireEvent.click(await screen.findByText('주식'));

    const rowColors = screen.getAllByTestId('ratio-row');
    const firstColor = rowColors[0].querySelector('span').style.backgroundColor;
    const secondColor = rowColors[1].querySelector('span').style.backgroundColor;

    expect(firstColor).not.toBe('');
    expect(firstColor).not.toBe(secondColor);
  });

  it('PageShell·단일 h1 PageHeader와 클린 라이트 요약 카드 및 tabular-nums를 적용한다', async () => {
    installRatioRoutes();
    const { container } = renderWithProviders(<RatioCheckPage />);

    await waitFor(() => {
      expect(screen.getByRole('heading', { level: 1, name: '자산 비중 점검' })).toBeInTheDocument();
    });

    expect(container.firstElementChild.className).toContain('max-w-7xl');
    expect(container.firstElementChild.className).toContain('px-6');
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
    expect(container.innerHTML).not.toContain('bg-gradient-to-br from-slate-900');
    expect(container.innerHTML).not.toContain('blur-2xl');
    const ratioRows = await screen.findAllByTestId('ratio-row');
    expect(ratioRows[0].innerHTML).toContain('tabular-nums');
  });
});
