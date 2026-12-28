import React from 'react';
import { screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import ExpensesPage from './ExpensesPage';
import { installFakeFetch } from '../test/fakeHttp';
import { renderWithProviders } from '../test/renderWithProviders';

const mockCategories = [
  { id: 1, name: '식비/카페', color: '#FF6B6B' },
  { id: 2, name: '쇼핑', color: '#4ECDC4' },
  { id: 3, name: '생활/기타', color: '#95A5A6' },
  { id: 4, name: '구독료', color: '#8B5CF6' },
];

const mockPaymentMethods = [
  { id: 1, owner: '장준', institution: '현대카드', alias: '장준 현대카드' },
  { id: 2, owner: '장준', institution: '카카오뱅크', alias: '장준 카카오뱅크' },
  { id: 3, owner: '성은', institution: '지역화폐', alias: '성은 지역화폐' },
];

const mockStats = {
  year_month: '2026-08',
  start_month: '2026-08',
  end_month: '2026-08',
  period_months: 1,
  period_total: 100000,
  monthly_average: 100000,
  prev_period_total: 80000,
  prev_period_change_amount: 20000,
  prev_period_change_rate: 25.0,
  current_total: 100000,
  prev_total: 80000,
  mom_change_amount: 20000,
  mom_change_rate: 25.0,
  excluded_total: 60000,
  monthly_trends: [
    { year_month: '2026-06', total_amount: 70000 },
    { year_month: '2026-07', total_amount: 80000 },
    { year_month: '2026-08', total_amount: 100000 },
  ],
  category_breakdown: [
    { category_id: 1, category_name: '식비/카페', color: '#FF6B6B', amount: 40000, percentage: 40.0 },
    { category_id: 2, category_name: '쇼핑', color: '#4ECDC4', amount: 30000, percentage: 30.0 },
    { category_id: 4, category_name: '구독료', color: '#8B5CF6', amount: 30000, percentage: 30.0 },
  ],
  payment_method_breakdown: [
    { payment_method_id: 1, alias: '장준 현대카드', institution: '현대카드', owner: '장준', amount: 60000, percentage: 60.0 },
    { payment_method_id: 3, alias: '성은 지역화폐', institution: '지역화폐', owner: '성은', amount: 40000, percentage: 40.0 },
  ],
};

const mockExpenses = [
  {
    id: 101,
    transaction_date: '2026-08-15T12:30:00',
    year_month: '2026-08',
    merchant: '스타벅스 강남점',
    amount: 10000,
    payment_method_id: 1,
    payment_method_alias: '장준 현대카드',
    owner: '장준',
    institution: '현대카드',
    category_id: 1,
    category_name: '식비/카페',
    is_excluded: false,
    memo: '아이스 아메리카노',
  },
  {
    id: 102,
    transaction_date: '2026-08-20T18:00:00',
    year_month: '2026-08',
    merchant: '쿠팡 로켓배송',
    amount: 50000,
    payment_method_id: 1,
    payment_method_alias: '장준 현대카드',
    owner: '장준',
    institution: '현대카드',
    category_id: 2,
    category_name: '쇼핑',
    is_excluded: false,
    memo: '생필품 구매',
  },
  {
    id: 103,
    transaction_date: '2026-08-25T09:00:00',
    year_month: '2026-08',
    merchant: '현대카드 결제대금',
    amount: 60000,
    payment_method_id: 2,
    payment_method_alias: '장준 카카오뱅크',
    owner: '장준',
    institution: '카카오뱅크',
    category_id: null,
    category_name: '미분류',
    is_excluded: true,
    memo: '카드대금 출금',
  },
];

const renderComponent = () => renderWithProviders(<ExpensesPage />);

describe('ExpensesPage 컴포넌트 테스트', () => {
  let fakeHttp;

  beforeEach(() => {
    vi.clearAllMocks();
    fakeHttp = installFakeFetch({
      'GET /api/expenses/stats': mockStats,
      'GET /api/expenses': mockExpenses,
      'GET /api/expenses/categories': mockCategories,
      'GET /api/expenses/payment-methods': mockPaymentMethods,
      'GET /api/expenses/rules': [],
      'PATCH /api/expenses/101': (req) => ({ ...mockExpenses[0], ...req.body }),
      'DELETE /api/expenses/101': { status: 204, body: null },
      'POST /api/expenses/bulk-delete': { status: 'success', deleted_count: 2 },
      'DELETE /api/expenses/clear': { status: 'success', deleted_count: 3 },
    });
  });

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('기본 UI 요소(제목, 소유주 탭, 모달 오픈 액션 버튼)가 정상 렌더링되어야 한다', async () => {
    const { container } = renderComponent();

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0]).toHaveTextContent('지출 관리');
    expect(container.firstElementChild.className).toContain('max-w-7xl');
    expect(screen.getByRole('button', { name: /^전체$/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^장준$/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^성은$/ })).toBeInTheDocument();

    expect(screen.getByRole('button', { name: /명세서 업로드/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /결제수단 관리/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /카테고리 관리/i })).toBeInTheDocument();

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses/stats')).toBe(true);
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses')).toBe(true);
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses/categories')).toBe(true);
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses/payment-methods')).toBe(true);
    });

    const ledgerHead = container.querySelector('table thead');
    expect(ledgerHead?.className).toContain('sticky');
    expect(ledgerHead?.className).toContain('top-0');
    const amountCell = (await screen.findByText(/10,000/)).closest('td');
    expect(amountCell?.className).toContain('tabular-nums');
    expect(container.innerHTML).not.toContain('dark:hover:border-slate-600');
  });

  it('KPI 카드와 통계 요약이 정상 표시되어야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('당월 총지출')).toBeInTheDocument();
      expect(screen.getByText('전월 대비 (MoM)')).toBeInTheDocument();
      expect(screen.getByText('통계 제외 총액')).toBeInTheDocument();
    });

    // 당월 총지출: 100,000원 확인
    expect(screen.getAllByText(/100,000/).length).toBeGreaterThanOrEqual(1);
    // 전월 대비 증감율: +25.0%
    expect(screen.getByText(/\+25\.0%/)).toBeInTheDocument();
    // 통계 제외 총액: 60,000원 확인
    expect(screen.getAllByText(/60,000/).length).toBeGreaterThanOrEqual(1);
  });

  it('소유주 탭 클릭 시 해당 소유주 파라미터로 통계 및 거래 내역을 다시 조회해야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(fakeHttp.requests.filter((r) => r.pathname === '/api/expenses/stats')).toHaveLength(1);
    });

    // '장준' 탭 클릭
    const jjButton = screen.getByRole('button', { name: /^장준$/ });
    fireEvent.click(jjButton);

    await waitFor(() => {
      expect(
        fakeHttp.requests.some((r) => r.pathname === '/api/expenses/stats' && r.searchParams.get('owner') === '장준')
      ).toBe(true);
      expect(
        fakeHttp.requests.some((r) => r.pathname === '/api/expenses' && r.searchParams.get('owner') === '장준')
      ).toBe(true);
    });

    // '성은' 탭 클릭
    const seButton = screen.getByRole('button', { name: /^성은$/ });
    fireEvent.click(seButton);

    await waitFor(() => {
      expect(
        fakeHttp.requests.some((r) => r.pathname === '/api/expenses/stats' && r.searchParams.get('owner') === '성은')
      ).toBe(true);
      expect(
        fakeHttp.requests.some((r) => r.pathname === '/api/expenses' && r.searchParams.get('owner') === '성은')
      ).toBe(true);
    });
  });

  it('거래 원장 테이블에 데이터가 렌더링되고 인라인 카테고리 수정이 동작해야 한다', async () => {

    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      expect(screen.getByText('쿠팡 로켓배송')).toBeInTheDocument();
    });

    // 첫 번째 행의 카테고리 셀렉트박스 찾기
    const selects = screen.getAllByRole('combobox');
    // 테이블 내 행의 카테고리 셀렉트
    const categorySelect = selects.find((sel) => sel.value === '1');
    expect(categorySelect).toBeDefined();

    // 카테고리를 '쇼핑'(id: 2)으로 변경
    fireEvent.change(categorySelect, { target: { value: '2' } });

    await waitFor(() => {
      const patchReq = fakeHttp.requests.find((r) => r.method === 'PATCH' && r.pathname === '/api/expenses/101');
      expect(patchReq?.body).toEqual({ category_id: 2 });
    });
  });

  it('인라인 통계 제외 체크박스 토글 시 updateExpense가 호출되어야 한다', async () => {

    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
    });

    // 첫 번째 거래의 통계 제외 체크박스 토글
    const excludeCheckboxes = screen.getAllByTitle('통계에서 제외');
    const firstExcludeCheckbox = excludeCheckboxes[0];
    expect(firstExcludeCheckbox.checked).toBe(false);

    fireEvent.click(firstExcludeCheckbox);

    await waitFor(() => {
      const patchReq = fakeHttp.requests.find((r) => r.method === 'PATCH' && r.pathname === '/api/expenses/101');
      expect(patchReq?.body).toEqual({ is_excluded: true });
    });
  });

  it('거래 삭제 버튼 클릭 및 확인 시 deleteExpense가 호출되고 목록에서 제거되어야 한다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');

    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
    });

    // 삭제 버튼들 중 첫 번째 클릭
    const deleteButtons = screen.getAllByTitle('삭제');
    fireEvent.click(deleteButtons[0]);

    const dialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: '삭제' }));

    expect(confirmSpy).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.method === 'DELETE' && r.pathname === '/api/expenses/101')).toBe(true);
    });
  });

  it('모달 오픈 액션 버튼 클릭 시 모달이 정상적으로 열려야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses/stats')).toBe(true);
    });

    // 명세서 업로드 버튼 클릭
    const uploadBtn = screen.getByRole('button', { name: /명세서 업로드/i });
    fireEvent.click(uploadBtn);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /명세서 업로드 및 검토/i })).toBeInTheDocument();
    });

    // 결제수단 관리 버튼 클릭
    const pmBtn = screen.getByRole('button', { name: /결제수단 관리/i });
    fireEvent.click(pmBtn);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: '결제수단 관리' })).toBeInTheDocument();
    });

    // 카테고리 관리 버튼 클릭
    const catBtn = screen.getByRole('button', { name: /카테고리 관리/i });
    fireEvent.click(catBtn);
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: '지출 카테고리 관리' })).toBeInTheDocument();
    });
  });

  it('통계 제외 거래(is_excluded=True)는 원장 테이블에서 카테고리 셀렉트가 disabled 처리되어야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      expect(screen.getByText('현대카드 결제대금')).toBeInTheDocument();
    });

    const selects = screen.getAllByRole('combobox');
    // 테이블 내의 통계 제외 거래(현대카드 결제대금) 카테고리 셀렉트 찾기
    // id: 103 거래는 is_excluded: true, category_id: null
    const excludedSelect = selects.find((sel) => sel.value === '' && sel.disabled);
    expect(excludedSelect).toBeDefined();
    expect(excludedSelect).toBeDisabled();

    // 정상 유효 지출(스타벅스 강남점, id: 101)의 셀렉트는 enabled 상태여야 함
    const includedSelect = selects.find((sel) => sel.value === '1');
    expect(includedSelect).toBeDefined();
    expect(includedSelect).not.toBeDisabled();
  });

  it('2차 카테고리 열 및 필터가 제거되고 단일 카테고리 필터 선택 시 해당 category_id로 거래 내역을 조회해야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses')).toBe(true);
    });

    // 테이블 헤더에서 '2차 카테고리' 열이 제거되었는지 확인
    expect(screen.queryByText('2차 카테고리')).toBeNull();

    // 2차 카테고리 필터 셀렉트박스가 존재하지 않아야 함
    const selects = screen.getAllByRole('combobox');
    const hasSubCatFilter = selects.some((sel) =>
      Array.from(sel.options).some((opt) => opt.text.includes('2차 카테고리'))
    );
    expect(hasSubCatFilter).toBe(false);

    // 단일 카테고리 필터 셀렉트박스 찾기
    const catFilterSelect = selects.find((sel) =>
      Array.from(sel.options).some((opt) => opt.text === '카테고리 전체')
    );
    expect(catFilterSelect).toBeDefined();

    // '식비/카페'(id: 1) 선택
    fireEvent.change(catFilterSelect, { target: { value: '1' } });

    await waitFor(() => {
      expect(
        fakeHttp.requests.some((r) => r.pathname === '/api/expenses' && r.searchParams.get('category_id') === '1')
      ).toBe(true);
    });
  });

  it('대시보드 상단에 2차 카테고리(지출 특성) 요약 배너가 노출되지 않고, 단일 카테고리(구독료 등) 비중이 정상 렌더링되어야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      // 상단 지출 특성 요약 배너는 제거되어 보이지 않아야 함
      expect(screen.queryByText(/지출 특성 요약/i)).toBeNull();
      // 카테고리별 비중에 '식비/카페', '쇼핑' 등이 정상 노출됨
      expect(screen.getByText('카테고리별 비중')).toBeInTheDocument();
      expect(screen.getAllByText('식비/카페').length).toBeGreaterThanOrEqual(1);
    });
  });

  it('신규 월평균 지출 KPI 카드가 정상 렌더링되어야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('월평균 지출')).toBeInTheDocument();
      expect(screen.getByText(/선택 기간 균등 환산 기준/i)).toBeInTheDocument();
    });
  });

  it('기간 선택기(ExpensePeriodSelector)에서 3개월 프리셋 클릭 시 start_month와 end_month 파라미터로 통계와 목록을 재조회해야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/expenses/stats')).toBe(true);
    });

    // 3개월 프리셋 버튼 클릭
    const btn3M = screen.getByRole('button', { name: /^3개월$/ });
    fireEvent.click(btn3M);

    await waitFor(() => {
      expect(
        fakeHttp.requests.some(
          (r) =>
            r.pathname === '/api/expenses/stats' &&
            r.searchParams.get('start_month') === '2026-06' &&
            r.searchParams.get('end_month') === '2026-08'
        )
      ).toBe(true);
      expect(
        fakeHttp.requests.some(
          (r) =>
            r.pathname === '/api/expenses' &&
            r.searchParams.get('start_month') === '2026-06' &&
            r.searchParams.get('end_month') === '2026-08' &&
            r.searchParams.get('limit') === '100' &&
            r.searchParams.get('offset') === '0'
        )
      ).toBe(true);
    });
  });

  it('첫 페이지 거래가 100건 이상일 때 내역 더보기 버튼이 표시되고 클릭 시 offset 페이징으로 추가 데이터를 누적해야 한다', async () => {
    // 100건의 mock 데이터 생성
    const mock100Expenses = Array.from({ length: 100 }, (_, i) => ({
      id: 200 + i,
      transaction_date: '2026-08-01T10:00:00',
      year_month: '2026-08',
      merchant: `가맹점_${i + 1}`,
      amount: 1000,
      payment_method_id: 1,
      payment_method_alias: '장준 현대카드',
      owner: '장준',
      institution: '현대카드',
      category_id: 1,
      category_name: '식비/카페',
      is_excluded: false,
    }));

    const mockNextExpenses = [
      {
        id: 999,
        transaction_date: '2026-07-25T10:00:00',
        year_month: '2026-07',
        merchant: '추가로드 가맹점',
        amount: 5000,
        payment_method_id: 1,
        payment_method_alias: '장준 현대카드',
        owner: '장준',
        institution: '현대카드',
        category_id: 2,
        category_name: '쇼핑',
        is_excluded: false,
      },
    ];

    fakeHttp.use('GET /api/expenses', (req) =>
      req.searchParams.get('offset') === '100' ? mockNextExpenses : mock100Expenses
    );

    renderComponent();

    // 더보기 버튼 확인
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /내역 더보기/i })).toBeInTheDocument();
    });

    // 더보기 클릭
    const loadMoreBtn = screen.getByRole('button', { name: /내역 더보기/i });
    fireEvent.click(loadMoreBtn);

    await waitFor(() => {
      expect(
        fakeHttp.requests.some(
          (r) =>
            r.pathname === '/api/expenses' &&
            r.searchParams.get('limit') === '100' &&
            r.searchParams.get('offset') === '100'
        )
      ).toBe(true);
      expect(screen.getByText('추가로드 가맹점')).toBeInTheDocument();
    });
  });

  it('자동분류 규칙 버튼 클릭 시 자동분류 규칙 모달이 열려야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /자동분류 규칙/i })).toBeInTheDocument();
    });

    const rulesBtn = screen.getByRole('button', { name: /자동분류 규칙/i });
    fireEvent.click(rulesBtn);

    await waitFor(() => {
      expect(screen.getByTestId('expense-rules-modal')).toBeInTheDocument();
      expect(screen.getByText('자동분류 규칙 관리')).toBeInTheDocument();
    });
  });

  describe('지출 내역 일괄 삭제 (Bulk Delete & Clear) 기능', () => {
    it('개별 행 선택 체크박스를 클릭하면 액션바가 나타나고 일괄 삭제 시 bulkDeleteExpenses가 호출되어야 한다', async () => {
      const confirmSpy = vi.spyOn(window, 'confirm');

      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // 액션바가 처음에는 보이지 않아야 함
      expect(screen.queryByText(/개 선택됨/)).toBeNull();

      // 첫 번째 및 두 번째 항목 선택 체크박스 클릭
      const itemCheckbox1 = screen.getByTestId('select-row-101');
      const itemCheckbox2 = screen.getByTestId('select-row-102');

      fireEvent.click(itemCheckbox1);
      expect(screen.queryByText('2개 선택됨')).toBeNull();
      expect(screen.getByText('1개 선택됨')).toBeInTheDocument();

      fireEvent.click(itemCheckbox2);
      expect(screen.getByText('2개 선택됨')).toBeInTheDocument();

      // 선택 항목 일괄 삭제 버튼 클릭
      const bulkDeleteBtn = screen.getByRole('button', { name: /선택 항목 일괄 삭제/i });
      fireEvent.click(bulkDeleteBtn);

      const dialog = await screen.findByTestId('confirm-dialog');
      expect(within(dialog).getByText(/2건/)).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole('button', { name: '삭제' }));

      expect(confirmSpy).not.toHaveBeenCalled();
      await waitFor(() => {
        const bulkReq = fakeHttp.requests.find((r) => r.method === 'POST' && r.pathname === '/api/expenses/bulk-delete');
        expect(bulkReq?.body).toEqual({ ids: [101, 102] });
        expect(fakeHttp.requests.filter((r) => r.pathname === '/api/expenses/stats')).toHaveLength(2);
        expect(fakeHttp.requests.filter((r) => r.pathname === '/api/expenses')).toHaveLength(2);
      });
    });

    it('헤더의 전체 선택 체크박스를 클릭하면 모든 행이 선택/해제되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      const selectAllCheckbox = screen.getByTestId('select-all-header');
      expect(selectAllCheckbox.checked).toBe(false);

      // 전체 선택 클릭
      fireEvent.click(selectAllCheckbox);
      expect(selectAllCheckbox.checked).toBe(true);
      expect(screen.getByText('3개 선택됨')).toBeInTheDocument();

      // 전체 해제 클릭
      fireEvent.click(selectAllCheckbox);
      expect(selectAllCheckbox.checked).toBe(false);
      expect(screen.queryByText(/개 선택됨/)).toBeNull();
    });

    it('현재 조건 전체 삭제 버튼 클릭 및 확인 시 clearExpenses가 호출되어야 한다', async () => {
      const confirmSpy = vi.spyOn(window, 'confirm');

      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      const clearBtn = screen.getByRole('button', { name: /현재 조건 전체 삭제/i });
      fireEvent.click(clearBtn);

      const dialog = await screen.findByTestId('confirm-dialog');
      expect(within(dialog).getByText(/해당 조건 거래 전체를 삭제하시겠습니까/)).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole('button', { name: '삭제' }));

      expect(confirmSpy).not.toHaveBeenCalled();
      await waitFor(() => {
        const clearReq = fakeHttp.requests.find((r) => r.method === 'DELETE' && r.pathname === '/api/expenses/clear');
        expect(clearReq?.searchParams.get('year_month')).toBe('2026-08');
        expect(fakeHttp.requests.filter((r) => r.pathname === '/api/expenses/stats')).toHaveLength(2);
        expect(fakeHttp.requests.filter((r) => r.pathname === '/api/expenses')).toHaveLength(2);
      }, { timeout: 3000 });
    });
  });

  describe('거래 내역 원장 결제수단별 필터링 기능 (Payment Method Ledger Filter)', () => {
    it('기관 전체 드롭다운이 제거되고 결제수단 전체를 기본값으로 하는 결제수단 드롭다운이 렌더링되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // 기존 '기관 전체' 옵션은 존재하지 않아야 함
      expect(screen.queryByRole('option', { name: '기관 전체' })).toBeNull();

      // '결제수단 전체' 옵션이 존재하는 combobox 찾기
      const pmOptions = screen.getAllByRole('option').map((opt) => opt.textContent);
      expect(pmOptions).toContain('결제수단 전체');
      // 별칭 우선 표시 확인
      expect(pmOptions).toContain('장준 현대카드');
      expect(pmOptions).toContain('장준 카카오뱅크');
      expect(pmOptions).toContain('성은 지역화폐');
    });

    it('결제수단 선택 시 getExpenses에 payment_method_id가 전달되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // 결제수단 select 찾기
      const selects = screen.getAllByRole('combobox');
      const pmSelect = selects.find((sel) =>
        Array.from(sel.options).some((opt) => opt.text === '결제수단 전체')
      );
      expect(pmSelect).toBeDefined();

      // '장준 현대카드' (id: 1) 선택
      fireEvent.change(pmSelect, { target: { value: '1' } });

      await waitFor(() => {
        const lastExpReq = fakeHttp.requests.filter((r) => r.pathname === '/api/expenses').at(-1);
        expect(lastExpReq?.searchParams.get('payment_method_id')).toBe('1');
      });
    });

    it('상단 소유주 탭 변경 시 결제수단 드롭다운 옵션이 해당 소유주의 결제수단만으로 필터링되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // '성은' 소유주 탭 클릭
      const seongeunTab = screen.getByRole('button', { name: '성은' });
      fireEvent.click(seongeunTab);

      await waitFor(() => {
        const selects = screen.getAllByRole('combobox');
        const pmSelect = selects.find((sel) =>
          Array.from(sel.options).some((opt) => opt.text === '결제수단 전체')
        );
        const options = Array.from(pmSelect.options).map((opt) => opt.text);
        expect(options).toContain('결제수단 전체');
        expect(options).toContain('성은 지역화폐');
        expect(options).not.toContain('장준 현대카드');
        expect(options).not.toContain('장준 카카오뱅크');
      });
    });

    it('소유주 탭 변경 시 선택된 결제수단이 변경된 소유주에 속하지 않으면 결제수단 필터가 자동으로 초기화되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // 결제수단 select에서 '장준 현대카드' (id: 1) 선택
      const selects = screen.getAllByRole('combobox');
      const pmSelect = selects.find((sel) =>
        Array.from(sel.options).some((opt) => opt.text === '결제수단 전체')
      );
      fireEvent.change(pmSelect, { target: { value: '1' } });
      await waitFor(() => {
        expect(pmSelect.value).toBe('1');
      });

      // 상단 소유주 탭을 '성은'으로 변경
      const seongeunTab = screen.getByRole('button', { name: '성은' });
      fireEvent.click(seongeunTab);

      // 결제수단 필터가 ''(결제수단 전체)로 자동 초기화되어야 함
      await waitFor(() => {
        expect(pmSelect.value).toBe('');
      });
    });

    it('소유주 탭을 전체로 변경하거나 동일 소유주 내에서는 선택된 결제수단이 유지되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // 결제수단 select에서 '장준 현대카드' (id: 1) 선택
      const selects = screen.getAllByRole('combobox');
      const pmSelect = selects.find((sel) =>
        Array.from(sel.options).some((opt) => opt.text === '결제수단 전체')
      );
      fireEvent.change(pmSelect, { target: { value: '1' } });
      await waitFor(() => {
        expect(pmSelect.value).toBe('1');
      });

      // '장준' 탭 클릭 (소유주 일치 -> 유지)
      const jangjunTab = screen.getByRole('button', { name: '장준' });
      fireEvent.click(jangjunTab);
      await waitFor(() => {
        expect(pmSelect.value).toBe('1');
      });

      // '전체' 탭 클릭 (전체로 이동 -> 유지)
      const allTab = screen.getByRole('button', { name: '전체' });
      fireEvent.click(allTab);
      await waitFor(() => {
        expect(pmSelect.value).toBe('1');
      });
    });

    it('결제수단 필터 선택 후 현재 조건 전체 삭제 시 확인 팝업에 결제수단명이 노출되고 clearExpenses에 payment_method_id가 전달되어야 한다', async () => {
      const confirmSpy = vi.spyOn(window, 'confirm');

      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // 결제수단 select에서 '장준 현대카드' (id: 1) 선택
      const selects = screen.getAllByRole('combobox');
      const pmSelect = selects.find((sel) =>
        Array.from(sel.options).some((opt) => opt.text === '결제수단 전체')
      );
      fireEvent.change(pmSelect, { target: { value: '1' } });

      const clearBtn = screen.getByRole('button', { name: /현재 조건 전체 삭제/i });
      fireEvent.click(clearBtn);

      const dialog = await screen.findByTestId('confirm-dialog');
      expect(within(dialog).getByText(/장준 현대카드/)).toBeInTheDocument();
      fireEvent.click(within(dialog).getByRole('button', { name: '삭제' }));

      expect(confirmSpy).not.toHaveBeenCalled();
      await waitFor(() => {
        const clearReq = fakeHttp.requests.find((r) => r.method === 'DELETE' && r.pathname === '/api/expenses/clear');
        expect(clearReq?.searchParams.get('payment_method_id')).toBe('1');
      });
    });

    it('결제수단 필터 선택 시 필터 초기화 버튼이 나타나고 클릭 시 결제수단 필터가 초기화되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // 초기에는 필터 초기화 버튼이 없어야 함
      expect(screen.queryByTitle('필터 초기화')).toBeNull();

      // 결제수단 select에서 '장준 현대카드' (id: 1) 선택
      const selects = screen.getAllByRole('combobox');
      const pmSelect = selects.find((sel) =>
        Array.from(sel.options).some((opt) => opt.text === '결제수단 전체')
      );
      fireEvent.change(pmSelect, { target: { value: '1' } });

      // 필터 초기화 버튼 노출 확인
      const resetBtn = await screen.findByTitle('필터 초기화');
      expect(resetBtn).toBeInTheDocument();

      // 초기화 버튼 클릭
      fireEvent.click(resetBtn);

      // 결제수단 필터가 ''(전체)로 초기화되고 초기화 버튼 사라짐
      await waitFor(() => {
        expect(pmSelect.value).toBe('');
        expect(screen.queryByTitle('필터 초기화')).toBeNull();
      });
    });
    it('상단 결제수단 요약 카드 클릭 시 해당 결제수단으로 필터가 적용되고 재클릭 시 해제(토글)되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      // 요약 카드의 '장준 현대카드' (payment_method_id: 1) 찾기
      const card = screen.getByTestId('payment-method-card-1');
      expect(card).toBeInTheDocument();

      // 요약 카드 클릭 -> 필터 적용
      fakeHttp.reset();
      fireEvent.click(card);

      await waitFor(() => {
        const expReq = fakeHttp.requests.find((r) => r.pathname === '/api/expenses');
        expect(expReq?.searchParams.get('payment_method_id')).toBe('1');
      });

      // 하단 드롭다운 combobox도 '1'로 동기화되어야 함
      const selects = screen.getAllByRole('combobox');
      const pmSelect = selects.find((sel) =>
        Array.from(sel.options).some((opt) => opt.text === '결제수단 전체')
      );
      expect(pmSelect.value).toBe('1');

      // 동일 카드 재클릭 -> 필터 해제 (토글)
      fakeHttp.reset();
      fireEvent.click(card);

      await waitFor(() => {
        const expReq = fakeHttp.requests.find((r) => r.pathname === '/api/expenses');
        expect(expReq?.searchParams.get('payment_method_id')).toBeNull();
      });

      expect(pmSelect.value).toBe('');
    });

    it('선택된 요약 카드에는 시각적 활성 스타일이 적용되고 다른 요약 카드에는 적용되지 않아야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      const card1 = screen.getByTestId('payment-method-card-1');
      const card2 = screen.getByTestId('payment-method-card-3');

      expect(card1).toBeInTheDocument();
      expect(card2).toBeInTheDocument();

      // 초기 상태: 활성 스타일 없음
      expect(card1.className).toContain('cursor-pointer');
      expect(card1.className).not.toContain('border-blue-500');
      expect(card2.className).not.toContain('border-blue-500');
      expect(card1).toHaveAttribute('aria-pressed', 'false');
      expect(card2).toHaveAttribute('aria-pressed', 'false');

      // 1번 카드 클릭
      fireEvent.click(card1);

      await waitFor(() => {
        expect(card1.className).toContain('border-blue-500');
        expect(card1.className).toContain('ring-2');
        expect(card1).toHaveAttribute('aria-pressed', 'true');
        expect(card2.className).not.toContain('border-blue-500');
        expect(card2).toHaveAttribute('aria-pressed', 'false');
      });

      // 2번 카드 클릭 -> 2번 카드로 전환
      fireEvent.click(card2);

      await waitFor(() => {
        expect(card1.className).not.toContain('border-blue-500');
        expect(card1).toHaveAttribute('aria-pressed', 'false');
        expect(card2.className).toContain('border-blue-500');
        expect(card2.className).toContain('ring-2');
        expect(card2).toHaveAttribute('aria-pressed', 'true');
      });
    });

    it('하단 드롭다운에서 결제수단 선택 또는 필터 초기화 시 상단 요약 카드의 활성 스타일이 동기화되어야 한다', async () => {
      renderComponent();

      await waitFor(() => {
        expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
      });

      const card = screen.getByTestId('payment-method-card-1');

      // 하단 드롭다운에서 '1' 선택
      const selects = screen.getAllByRole('combobox');
      const pmSelect = selects.find((sel) =>
        Array.from(sel.options).some((opt) => opt.text === '결제수단 전체')
      );
      fireEvent.change(pmSelect, { target: { value: '1' } });

      // 상단 요약 카드에 활성 스타일이 반영되어야 함
      await waitFor(() => {
        expect(card.className).toContain('border-blue-500');
        expect(card).toHaveAttribute('aria-pressed', 'true');
      });

      // 필터 초기화 버튼 클릭
      const resetBtn = await screen.findByTitle('필터 초기화');
      fireEvent.click(resetBtn);

      // 상단 요약 카드의 활성 스타일이 해제되어야 함
      await waitFor(() => {
        expect(card.className).not.toContain('border-blue-500');
        expect(card).toHaveAttribute('aria-pressed', 'false');
      });
    });
  });

  it('최초 마운트 시 기준월 동기화로 인한 중복 API 호출이 발생하지 않아야 한다', async () => {
    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('스타벅스 강남점')).toBeInTheDocument();
    });

    const statsReqs = fakeHttp.requests.filter((r) => r.pathname === '/api/expenses/stats');
    const expReqs = fakeHttp.requests.filter((r) => r.pathname === '/api/expenses');
    expect(statsReqs).toHaveLength(1);
    expect(expReqs).toHaveLength(1);
    expect(expReqs[0].searchParams.get('limit')).toBe('100');
    expect(expReqs[0].searchParams.get('offset')).toBe('0');
    expect(expReqs[0].searchParams.get('start_month')).toBe('2026-08');
    expect(expReqs[0].searchParams.get('end_month')).toBe('2026-08');
  });
});
