import { screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderWithProviders } from '../test/renderWithProviders';
import SnapshotWizardPage from './SnapshotWizardPage';

// window.confirm & alert 스파이 (미호출 검증용)
const confirmSpy = vi.spyOn(window, 'confirm');
const alertSpy = vi.spyOn(window, 'alert');

// fetch 모킹 헬퍼
const mockResponse = (data, status = 200) => ({
  ok: status >= 200 && status < 300,
  status,
  text: () => Promise.resolve(JSON.stringify(data)),
  json: () => Promise.resolve(data),
});

global.fetch = vi.fn();

const renderWithRouter = (ui) => {
  return renderWithProviders(ui);
};

const mockAccounts = [
  { id: 1, name: '증권 계좌 1', provider: '미래에셋', account_type: 'BROKERAGE', is_active: true, user_name: '홍길동', alias: 'KB증권별칭' },
  { id: 2, name: '은행 계좌 1', provider: '국민은행', account_type: 'BANK', is_active: true, user_name: '홍길동', alias: '국민은행별칭' },
];

describe('SnapshotWizardPage (Unified 5-Step: Bank-First Order)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    confirmSpy.mockReturnValue(true);
    alertSpy.mockImplementation(() => {});
    global.fetch.mockImplementation((url) => {
      if (url.includes('/exchange/rates')) {
        return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      }
      if (url.includes('/snapshots/latest')) {
        return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      }
      if (url.includes('/accounts') && !url.includes('/transactions/period')) {
        return Promise.resolve(mockResponse(mockAccounts));
      }
      return Promise.resolve(mockResponse(mockAccounts));
    });
  });

  it('초기 렌더링 시 1단계(기본 정보 및 은행 계좌 선택)가 표시된다', async () => {
    const { container } = renderWithRouter(<SnapshotWizardPage />);

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0]).toHaveTextContent('스냅샷 생성');
    expect(container.firstElementChild.className).toContain('max-w-7xl');
    expect(screen.getByText('기본 정보 및 은행 계좌 선택')).toBeDefined();

    // 계좌 로드 대기
    await waitFor(() => {
      // 은행 계좌가 1단계에 표시되어야 함
      expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined();
      // 증권 계좌는 1단계에 나오지 않아야 함
      expect(screen.queryByText('증권 계좌 1 (KB증권별칭)')).toBeNull();
    });
  });

  it('1단계에서 필수 정보 미입력 시 다음 단계로 이동 불가', async () => {
    const { container } = renderWithRouter(<SnapshotWizardPage />);

    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());

    const dateInput = container.querySelector('input[type="date"]');
    fireEvent.change(dateInput, { target: { value: '' } });

    const nextButton = screen.getByRole('button', { name: /다음/i });
    fireEvent.click(nextButton);

    expect(await screen.findByText('기준 일자를 선택해주세요.')).toBeInTheDocument();
    expect(alertSpy).not.toHaveBeenCalled();
  });

  it('은행 계좌 선택 없이 진행 시 건너뛰기 Confirm 모달이 뜬다', async () => {
    renderWithRouter(<SnapshotWizardPage />);

    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());

    const nextButton = screen.getByRole('button', { name: /다음/i });
    fireEvent.click(nextButton);

    const dialog = await screen.findByTestId('confirm-dialog');
    expect(within(dialog).getByText(/은행 단계를 건너뛰시겠습니까/)).toBeInTheDocument();
    expect(confirmSpy).not.toHaveBeenCalled();
  });

  it('은행 계좌 정산 후 증권 계좌 선택 단계로 이동한다', async () => {
    global.fetch.mockImplementation((url) => {
      if (url.includes('/exchange/rates')) {
        return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      }
      if (url.includes('/snapshots/latest')) {
        return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      }
      if (url.includes('/accounts') && !url.includes('/transactions/period')) {
        return Promise.resolve(mockResponse(mockAccounts));
      }
      if (url.includes('/transactions/period')) {
        return Promise.resolve(mockResponse([
          { id: 101, transaction_date: '2026-05-20', type: 'INTEREST', total_amount: 5000, currency: 'KRW', memo: '기존이자' },
        ]));
      }
      if (url.includes('/calculate')) {
        return Promise.resolve(mockResponse({
          theoretical_krw: 1000000,
          period_deposit: 0,
          period_profit: 0,
          integrity_warnings: [],
        }));
      }
      return Promise.resolve(mockResponse({}));
    });

    renderWithRouter(<SnapshotWizardPage />);

    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());

    // 1단계 입력: 은행 계좌 선택
    fireEvent.click(screen.getByText('은행 계좌 1 (국민은행별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // 2단계: 은행 상세 입력
    await waitFor(() => {
      expect(screen.getByText('은행 상세 정보 입력')).toBeDefined();
    });

    // 기존 트랜잭션이 불러와져 화면에 표시되는지 검증
    await waitFor(() => {
      expect(screen.getByText('기존이자')).toBeDefined();
    });

    // 계산 버튼 클릭
    fireEvent.click(screen.getByText('예상 잔액 계산하기'));

    // 계산결과 검증
    await waitFor(() => {
      expect(screen.getByText('이 결과로 확정')).toBeDefined();
    });

    // 예상 금액 적용
    fireEvent.click(screen.getByText('이 금액 적용하기'));

    // 확정 버튼 클릭
    fireEvent.click(screen.getByText('이 결과로 확정'));

    // 다음 버튼 클릭 (Step 3로 이동)
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // 3단계: 증권 계좌 선택
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: '증권 계좌 선택', level: 2 })).toBeDefined();
      expect(screen.getByText('증권 계좌 1 (KB증권별칭)')).toBeDefined();
    });
  });

  it('통합 저장 프로세스 검증 (은행1 + 증권1 순차 처리 후 저장)', async () => {
    global.fetch.mockImplementation((url) => {
      if (url.includes('/exchange/rates')) return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      if (url.includes('/snapshots/latest')) return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      if (url.includes('/accounts') && !url.includes('/transactions/period')) return Promise.resolve(mockResponse(mockAccounts));
      if (url.includes('/transactions/period')) return Promise.resolve(mockResponse([]));
      if (url.includes('/bank/calculate')) return Promise.resolve(mockResponse({
        theoretical_krw: 2000000,
        total_deposit: 2000000,
        total_withdraw: 100000,
        total_interest: 5000,
        total_tax: 700,
        total_adjustment: 0,
        period_deposit: 1900000,
        period_profit: 0,
        integrity_warnings: [],
      }));
      if (url.includes('/brokerage/calculate')) return Promise.resolve(mockResponse({
        diff_krw: 0,
        diff_usd: 0,
        period_deposit: 0,
        period_profit: 0,
        integrity_warnings: [],
      }));
      if (url.includes('/unified/save')) return Promise.resolve(mockResponse({ status: 'success' }));
      return Promise.resolve(mockResponse({}));
    });

    renderWithRouter(<SnapshotWizardPage />);

    // Step 1: 은행 계좌 선택
    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());
    fireEvent.click(screen.getByText('은행 계좌 1 (국민은행별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // Step 2: 은행 상세 정산
    await waitFor(() => expect(screen.getByText('은행 상세 정보 입력')).toBeDefined());
    fireEvent.click(screen.getByText('예상 잔액 계산하기'));

    await waitFor(() => {
      expect(screen.getByText('이 결과로 확정')).toBeDefined();
      expect(screen.getAllByText('2,000,000원').length).toBeGreaterThan(0);
    });

    fireEvent.click(screen.getByText('이 금액 적용하기'));
    fireEvent.click(screen.getByText('이 결과로 확정'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // Step 3: 증권 계좌 선택
    await waitFor(() => expect(screen.getByRole('heading', { name: '증권 계좌 선택', level: 2 })).toBeDefined());
    fireEvent.click(screen.getByText('증권 계좌 1 (KB증권별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // Step 4: 증권 상세 정산
    await waitFor(() => expect(screen.getByText('증권사 상세 정보 입력')).toBeDefined());
    fireEvent.click(screen.getByText('정산 결과 계산하기'));
    await waitFor(() => expect(screen.getByText('이 결과로 확정')).toBeDefined());
    fireEvent.click(screen.getByText('이 결과로 확정'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // Step 5: 최종 확인 (은행 계좌가 먼저 표시되는지 확인)
    await waitFor(() => expect(screen.getByText('모든 계좌 정산 완료')).toBeDefined());
    const rows = screen.getAllByRole('row');
    expect(rows[1].textContent).toContain('은행 계좌 1');
    expect(rows[2].textContent).toContain('증권 계좌 1');

    const saveButton = screen.getByRole('button', { name: /저장하기/i });
    expect(saveButton).toBeDefined();
    fireEvent.click(saveButton);

    // 저장 성공 후 Toast 노출 검증
    await waitFor(() => {
      expect(screen.getByText('스냅샷이 성공적으로 저장되었습니다.')).toBeInTheDocument();
    });
    expect(alertSpy).not.toHaveBeenCalled();
  });

  it('4단계 증권 상세 입력 단계에서 금액 필드에 숫자를 입력하면 천단위 쉼표가 자동으로 적용된다', async () => {
    global.fetch.mockImplementation((url) => {
      if (url.includes('/exchange/rates')) return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      if (url.includes('/snapshots/latest')) return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      if (url.includes('/accounts') && !url.includes('/transactions/period')) return Promise.resolve(mockResponse(mockAccounts));
      if (url.includes('/transactions/period')) return Promise.resolve(mockResponse([]));
      return Promise.resolve(mockResponse({}));
    });

    renderWithRouter(<SnapshotWizardPage />);

    // 1단계에서 은행 건너뛰기
    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));
    fireEvent.click(within(await screen.findByTestId('confirm-dialog')).getByRole('button', { name: '건너뛰기' }));

    // 3단계(증권 선택)에서 증권 선택 후 다음
    await waitFor(() => expect(screen.getByRole('heading', { name: '증권 계좌 선택', level: 2 })).toBeDefined());
    fireEvent.click(screen.getByText('증권 계좌 1 (KB증권별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // 4단계(증권 상세)
    await waitFor(() => expect(screen.getByText('증권사 상세 정보 입력')).toBeDefined());

    const krwInput = screen.getByLabelText(/원화 잔액/i);
    expect(krwInput).toBeDefined();

    // 1000000 입력 시 1,000,000으로 포맷팅되는지 검증
    fireEvent.change(krwInput, { target: { value: '1000000' } });
    expect(krwInput.value).toBe('1,000,000');
  });

  it('2단계 은행 상세 입력 단계에서 여러 신규 거래를 추가하고 계산 요청할 수 있다', async () => {
    let capturedBody = null;
    global.fetch.mockImplementation((url, opts) => {
      if (url.includes('/exchange/rates')) return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      if (url.includes('/snapshots/latest')) return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      if (url.includes('/accounts') && !url.includes('/transactions/period')) {
        return Promise.resolve(mockResponse(mockAccounts));
      }
      if (url.includes('/transactions/period')) {
        return Promise.resolve(mockResponse([]));
      }
      if (url.includes('/bank/calculate')) {
        capturedBody = JSON.parse(opts.body);
        return Promise.resolve(mockResponse({
          theoretical_krw: 1200000,
          total_deposit: 1000000,
          total_withdraw: 200000,
          total_interest: 5000,
          total_tax: 700,
          total_adjustment: 0,
          period_deposit: 800000,
          period_profit: 4300,
          integrity_warnings: [],
        }));
      }
      return Promise.resolve(mockResponse({}));
    });

    renderWithRouter(<SnapshotWizardPage />);

    // Step 1: 은행 선택
    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());
    fireEvent.click(screen.getByText('은행 계좌 1 (국민은행별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // Step 2: 은행 상세
    await waitFor(() => expect(screen.getByText('은행 상세 정보 입력')).toBeDefined());

    // 거래 추가 버튼 2회 클릭
    const addTxBtn = screen.getByRole('button', { name: /신규 거래 추가/i });
    fireEvent.click(addTxBtn);
    fireEvent.click(addTxBtn);

    // 계산하기 클릭
    fireEvent.click(screen.getByText('예상 잔액 계산하기'));

    await waitFor(() => {
      expect(capturedBody).not.toBeNull();
      expect(capturedBody.account_id).toBe(2);
      expect(capturedBody.new_transactions.length).toBe(2);
    });
  });

  it('은행 상세 입력 단계에서 정산 확정 시 요약 정보와 수정하기 버튼이 나타나고 수정하기 클릭 시 복귀된다', async () => {
    global.fetch.mockImplementation((url) => {
      if (url.includes('/exchange/rates')) return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      if (url.includes('/snapshots/latest')) return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      if (url.includes('/accounts') && !url.includes('/transactions/period')) {
        return Promise.resolve(mockResponse(mockAccounts));
      }
      if (url.includes('/transactions/period')) {
        return Promise.resolve(mockResponse([]));
      }
      if (url.includes('/bank/calculate')) {
        return Promise.resolve(mockResponse({
          theoretical_krw: 500000,
          total_deposit: 500000,
          total_withdraw: 0,
          total_interest: 0,
          total_tax: 0,
          total_adjustment: 0,
          period_deposit: 500000,
          period_profit: 0,
          integrity_warnings: [],
        }));
      }
      return Promise.resolve(mockResponse({}));
    });

    renderWithRouter(<SnapshotWizardPage />);

    // Step 1
    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());
    fireEvent.click(screen.getByText('은행 계좌 1 (국민은행별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // Step 2 (은행 상세)
    await waitFor(() => expect(screen.getByText('은행 상세 정보 입력')).toBeDefined());

    // 계산 실행
    fireEvent.click(screen.getByText('예상 잔액 계산하기'));
    await waitFor(() => expect(screen.getByText('이 결과로 확정')).toBeInTheDocument());

    // 예상 잔액 적용
    fireEvent.click(screen.getByText('이 금액 적용하기'));

    // 확정 클릭
    fireEvent.click(screen.getByText('이 결과로 확정'));

    // 확정 후: 입력 폼 숨겨지고 요약/수정하기 표시
    await waitFor(() => {
      expect(screen.queryByText('예상 잔액 계산하기')).toBeNull();
      expect(screen.getByText('정산 결과 확정 완료')).toBeInTheDocument();
      expect(screen.getByText('수정하기')).toBeInTheDocument();
    });

    // 수정하기 클릭
    fireEvent.click(screen.getByText('수정하기'));

    // 다시 입력 폼 표시
    await waitFor(() => {
      expect(screen.getByText('예상 잔액 계산하기')).toBeInTheDocument();
      expect(screen.queryByText('정산 결과 확정 완료')).toBeNull();
    });
  });

  it('4단계 증권 상세에서 정합성 경고 발생 시 확인 체크박스를 체크해야만 확정 버튼이 활성화된다', async () => {
    global.fetch.mockImplementation((url) => {
      if (url.includes('/exchange/rates')) return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      if (url.includes('/snapshots/latest')) return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      if (url.includes('/accounts') && !url.includes('/transactions/period')) return Promise.resolve(mockResponse(mockAccounts));
      if (url.includes('/transactions/period')) return Promise.resolve(mockResponse([]));
      if (url.includes('/brokerage/calculate')) {
        return Promise.resolve(mockResponse({
          diff_krw: 50000,
          diff_usd: 0,
          period_deposit: 0,
          period_profit: 50000,
          integrity_warnings: ['원화 차액(50,000원)이 감지되었습니다.'],
        }));
      }
      return Promise.resolve(mockResponse({}));
    });

    renderWithRouter(<SnapshotWizardPage />);

    // Step 1 은행 건너뛰기
    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));
    fireEvent.click(within(await screen.findByTestId('confirm-dialog')).getByRole('button', { name: '건너뛰기' }));

    // Step 3 증권 선택
    await waitFor(() => expect(screen.getByRole('heading', { name: '증권 계좌 선택', level: 2 })).toBeDefined());
    fireEvent.click(screen.getByText('증권 계좌 1 (KB증권별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));

    // Step 4 증권 상세
    await waitFor(() => expect(screen.getByText('증권사 상세 정보 입력')).toBeDefined());
    fireEvent.click(screen.getByText('정산 결과 계산하기'));

    // 경고 카드 표시 확인
    await waitFor(() => {
      expect(screen.getByTestId('integrity-warning-card')).toBeInTheDocument();
      expect(screen.getByText(/원화 차액\(50,000원\)이 감지되었습니다/)).toBeInTheDocument();
    });

    const confirmBtn = screen.getByRole('button', { name: /이 결과로 확정/i });
    expect(confirmBtn).toBeDisabled();

    // 체크박스 클릭
    const checkbox = screen.getByTestId('integrity-confirm-checkbox');
    fireEvent.click(checkbox);
    expect(confirmBtn).not.toBeDisabled();

    // 확정 클릭
    fireEvent.click(confirmBtn);
    await waitFor(() => expect(screen.getByText('정산 결과 확정 완료')).toBeInTheDocument());
  });

  it('4단계 증권 상세 진입 시 PageShell(max-w-7xl) 폭을 유지하고 자산 마스터가 드롭다운에 전달된다', async () => {
    const mockAssets = [
      { id: 10, ticker: 'KRW', name: '원화 예수금', category: 'CASH', country: 'KR' },
      { id: 11, ticker: 'USD', name: '달러 예수금', category: 'CASH', country: 'US' },
      { id: 20, ticker: '005930', name: '삼성전자', category: 'EQUITY', country: 'KR' },
    ];
    globalThis.fetch.mockImplementation((url) => {
      if (url.includes('/exchange/rates')) return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      if (url.includes('/snapshots/latest')) return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      if (url.includes('/api/db/assets')) return Promise.resolve(mockResponse(mockAssets));
      if (url.includes('/accounts') && !url.includes('/transactions/period')) return Promise.resolve(mockResponse(mockAccounts));
      if (url.includes('/transactions/period')) return Promise.resolve(mockResponse([]));
      if (url.includes('/cash-balance')) return Promise.resolve(mockResponse({ cash_krw: 1000000, cash_usd: 0 }));
      return Promise.resolve(mockResponse({}));
    });

    renderWithRouter(<SnapshotWizardPage />);

    // 1단계와 4단계 모두 PageShell(max-w-7xl) 일관 폭을 유지한다
    const pageContainer = screen.getByTestId('snapshot-wizard-page');
    expect(pageContainer.className).toContain('max-w-7xl');

    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());
    fireEvent.click(screen.getByRole('button', { name: /다음/i })); // 1 -> 3
    fireEvent.click(within(await screen.findByTestId('confirm-dialog')).getByRole('button', { name: '건너뛰기' }));

    await waitFor(() => expect(screen.getByRole('heading', { name: '증권 계좌 선택', level: 2 })).toBeDefined());
    fireEvent.click(screen.getByText('증권 계좌 1 (KB증권별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i })); // 3 -> 4

    await waitFor(() => expect(screen.getByText('증권사 상세 정보 입력')).toBeDefined());
    expect(screen.getByTestId('snapshot-wizard-page').className).toContain('max-w-7xl');

    // 신규 거래 추가 후 BUY 선택 시 삼성전자 종목 표시 확인
    fireEvent.click(screen.getByRole('button', { name: /신규 거래 추가/i }));
    const typeSelect = screen.getByRole('combobox', { name: '거래 유형' });
    fireEvent.change(typeSelect, { target: { value: 'BUY' } });
    const assetSelect = screen.getByRole('combobox', { name: '종목/자산' });
    expect(assetSelect).toHaveValue('20');
  });

  it('단계 전환 시 진행바 aria-current="step"이 갱신되고 새 단계 제목(tabindex="-1")으로 포커스가 이동한다', async () => {
    globalThis.fetch.mockImplementation((url) => {
      if (url.includes('/exchange/rates')) return Promise.resolve(mockResponse([{ date: '2026-08-17', rate: 1350.0 }]));
      if (url.includes('/snapshots/latest')) return Promise.resolve(mockResponse({ latest_date: '2026-08-01' }));
      if (url.includes('/accounts') && !url.includes('/transactions/period')) return Promise.resolve(mockResponse(mockAccounts));
      if (url.includes('/transactions/period')) return Promise.resolve(mockResponse([]));
      if (url.includes('/brokerage/calculate')) {
        return Promise.resolve(mockResponse({
          diff_krw: 0,
          diff_usd: 0,
          period_deposit: 0,
          period_profit: 0,
          integrity_warnings: [],
        }));
      }
      return Promise.resolve(mockResponse({}));
    });

    renderWithRouter(<SnapshotWizardPage />);

    // 초기 1단계에서는 제목으로 자동 포커스하지 않고 진행바 1단계만 활성
    await waitFor(() => expect(screen.getByText('은행 계좌 1 (국민은행별칭)')).toBeDefined());
    const nav = screen.getByRole('navigation', { name: '스냅샷 생성 단계' });
    expect(nav.querySelectorAll('ol > li[aria-current="step"]')).toHaveLength(1);
    expect(nav.querySelectorAll('ol > li')[0]).toHaveAttribute('aria-current', 'step');
    expect(document.activeElement).not.toBe(
      screen.getByRole('heading', { name: '기본 정보 및 은행 계좌 선택', level: 2 })
    );

    // 1 -> 3 이동
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));
    fireEvent.click(within(await screen.findByTestId('confirm-dialog')).getByRole('button', { name: '건너뛰기' }));
    const step3Heading = await screen.findByRole('heading', { name: '증권 계좌 선택', level: 2 });
    expect(step3Heading).toHaveAttribute('tabindex', '-1');
    expect(document.activeElement).toBe(step3Heading);
    expect(nav.querySelectorAll('ol > li')[2]).toHaveAttribute('aria-current', 'step');

    // 3 -> 4 이동
    fireEvent.click(screen.getByText('증권 계좌 1 (KB증권별칭)'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));
    const step4Heading = await screen.findByRole('heading', { name: '증권사 상세 정보 입력', level: 2 });
    expect(step4Heading).toHaveAttribute('tabindex', '-1');
    expect(document.activeElement).toBe(step4Heading);
    expect(nav.querySelectorAll('ol > li')[3]).toHaveAttribute('aria-current', 'step');

    // 4 -> 5 이동
    fireEvent.click(screen.getByText('정산 결과 계산하기'));
    await waitFor(() => expect(screen.getByText('이 결과로 확정')).toBeInTheDocument());
    fireEvent.click(screen.getByText('이 결과로 확정'));
    fireEvent.click(screen.getByRole('button', { name: /다음/i }));
    const step5Heading = await screen.findByRole('heading', { name: '모든 계좌 정산 완료', level: 2 });
    expect(step5Heading).toHaveAttribute('tabindex', '-1');
    expect(document.activeElement).toBe(step5Heading);
    expect(nav.querySelectorAll('ol > li')[4]).toHaveAttribute('aria-current', 'step');

    // 5 -> 4 이전 이동 시에도 4단계 제목으로 포커스 복귀
    fireEvent.click(screen.getByRole('button', { name: /이전/i }));
    const backStep4Heading = await screen.findByRole('heading', { name: '증권사 상세 정보 입력', level: 2 });
    expect(document.activeElement).toBe(backStep4Heading);
    expect(nav.querySelectorAll('ol > li')[3]).toHaveAttribute('aria-current', 'step');
  });
});
