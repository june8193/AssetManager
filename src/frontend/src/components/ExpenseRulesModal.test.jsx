import React from 'react';
import { screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import ExpenseRulesModal from './ExpenseRulesModal';
import { installFakeFetch } from '../test/fakeHttp';
import { renderWithProviders } from '../test/renderWithProviders';

describe('ExpenseRulesModal 컴포넌트', () => {
  let fakeHttp;

  const mockCategories = [
    { id: 1, name: '식비/카페', color: '#FF6B6B' },
    { id: 2, name: '쇼핑', color: '#4ECDC4' },
    { id: 3, name: '교통', color: '#45B7D1' },
  ];

  const mockRules = [
    {
      id: 1,
      keyword: '스타벅스',
      category_id: 1,
      category_name: '식비/카페',
      category_color: '#FF6B6B',
      is_excluded: false,
      created_at: '2026-09-20T10:00:00',
    },
    {
      id: 2,
      keyword: '쿠팡',
      category_id: 2,
      category_name: '쇼핑',
      category_color: '#4ECDC4',
      is_excluded: false,
      created_at: '2026-09-21T11:00:00',
    },
    {
      id: 3,
      keyword: '카드대금',
      category_id: null,
      category_name: null,
      category_color: null,
      is_excluded: true,
      created_at: '2026-09-22T12:00:00',
    },
  ];

  const mockOnClose = vi.fn();
  const mockOnSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    fakeHttp = installFakeFetch({
      'GET /api/expenses/rules': mockRules,
      'GET /api/expenses/categories': mockCategories,
      'POST /api/expenses/rules': {
        id: 4,
        keyword: '카카오택시',
        category_id: 3,
        category_name: '교통',
        category_color: '#45B7D1',
        is_excluded: false,
        created_at: '2026-09-26T15:00:00',
      },
      'PUT /api/expenses/rules/1': {
        id: 1,
        keyword: '스타벅스코리아',
        category_id: 1,
        category_name: '식비/카페',
        category_color: '#FF6B6B',
        is_excluded: false,
        created_at: '2026-09-20T10:00:00',
      },
      'DELETE /api/expenses/rules/1': { status: 204, body: null },
    });
  });

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('isOpen이 false이면 렌더링되지 않는다', () => {
    renderWithProviders(
      <ExpenseRulesModal isOpen={false} onClose={mockOnClose} />
    );
    expect(screen.queryByTestId('expense-rules-modal')).not.toBeInTheDocument();
  });

  it('isOpen이 true이면 규칙 목록 및 키워드, 카테고리 태그 또는 통계 제외 뱃지가 렌더링된다', async () => {
    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        onSuccess={mockOnSuccess}
        categories={mockCategories}
      />
    );

    expect(screen.getByText('자동분류 규칙 관리')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
      expect(screen.getByText('쿠팡')).toBeInTheDocument();
      expect(screen.getByText('카드대금')).toBeInTheDocument();
      expect(screen.getByText('통계 제외')).toBeInTheDocument();
      expect(screen.getByText('식비/카페')).toBeInTheDocument();
      expect(screen.getByText('쇼핑')).toBeInTheDocument();
    });
  });

  it('실시간 키워드/카테고리 검색 입력창을 통해 목록을 필터링한다', async () => {
    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        categories={mockCategories}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
    });

    const searchInput = screen.getByPlaceholderText(/키워드 또는 카테고리 검색/i);
    fireEvent.change(searchInput, { target: { value: '스타' } });

    expect(screen.getByText('스타벅스')).toBeInTheDocument();
    expect(screen.queryByText('쿠팡')).not.toBeInTheDocument();
    expect(screen.queryByText('카드대금')).not.toBeInTheDocument();

    fireEvent.change(searchInput, { target: { value: '쇼핑' } });
    expect(screen.getByText('쿠팡')).toBeInTheDocument();
    expect(screen.queryByText('스타벅스')).not.toBeInTheDocument();
  });

  it('규칙 추가 폼에서 [카테고리 분류] 규칙을 등록할 수 있다', async () => {
    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        onSuccess={mockOnSuccess}
        categories={mockCategories}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId('add-rule-button'));
    expect(screen.getByText('새 분류 규칙 추가')).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/예: 쿠팡, 스타벅스, 카드대금/i), { target: { value: '  카카오택시  ' } });
    const categorySelect = screen.getByLabelText('적용 카테고리');
    expect(categorySelect).not.toBeDisabled();
    fireEvent.change(categorySelect, { target: { value: '3' } });

    fireEvent.click(screen.getByRole('button', { name: '등록하기' }));

    await waitFor(() => {
      const postReq = fakeHttp.requests.find((r) => r.method === 'POST' && r.pathname === '/api/expenses/rules');
      expect(postReq?.body).toEqual({
        keyword: '카카오택시',
        category_id: 3,
        is_excluded: false,
      });
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('규칙 추가 폼에서 [통계 제외] 선택 시 카테고리 선택이 비활성화되고 통계 제외 규칙으로 등록된다', async () => {
    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        onSuccess={mockOnSuccess}
        categories={mockCategories}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId('add-rule-button'));
    fireEvent.click(screen.getByLabelText(/통계 제외/i));

    const categorySelect = screen.getByLabelText('적용 카테고리');
    expect(categorySelect).toBeDisabled();
    expect(screen.getByText(/통계 집계에서 자동 제외됩니다/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/예: 쿠팡, 스타벅스, 카드대금/i), { target: { value: '타계좌이체' } });
    fireEvent.click(screen.getByRole('button', { name: '등록하기' }));

    await waitFor(() => {
      const postReq = fakeHttp.requests.find((r) => r.method === 'POST' && r.pathname === '/api/expenses/rules');
      expect(postReq?.body).toEqual({
        keyword: '타계좌이체',
        category_id: null,
        is_excluded: true,
      });
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('유효성 검사: 키워드가 없거나 카테고리 분류에서 카테고리를 선택하지 않으면 에러를 표시한다', async () => {
    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        onSuccess={mockOnSuccess}
        categories={mockCategories}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId('add-rule-button'));

    const submitBtn = screen.getByRole('button', { name: '등록하기' });
    fireEvent.click(submitBtn);

    expect(screen.getByText('키워드를 입력해주세요.')).toBeInTheDocument();
    expect(fakeHttp.requests.some((r) => r.method === 'POST' && r.pathname === '/api/expenses/rules')).toBe(false);

    fireEvent.change(screen.getByPlaceholderText(/예: 쿠팡, 스타벅스, 카드대금/i), { target: { value: '테스트' } });
    fireEvent.click(submitBtn);

    expect(screen.getByText('카테고리를 선택해주세요.')).toBeInTheDocument();
    expect(fakeHttp.requests.some((r) => r.method === 'POST' && r.pathname === '/api/expenses/rules')).toBe(false);
  });

  it('수정 버튼 클릭 시 기존 정보가 폼에 채워지고 수정을 완료한다', async () => {
    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        onSuccess={mockOnSuccess}
        categories={mockCategories}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByLabelText(/수정:/i)[0]);
    expect(screen.getByText('분류 규칙 정보 수정')).toBeInTheDocument();

    const keywordInput = screen.getByPlaceholderText(/예: 쿠팡, 스타벅스, 카드대금/i);
    expect(keywordInput.value).toBe('스타벅스');

    fireEvent.change(keywordInput, { target: { value: '스타벅스코리아' } });
    fireEvent.click(screen.getByRole('button', { name: '수정 저장' }));

    await waitFor(() => {
      const putReq = fakeHttp.requests.find((r) => r.method === 'PUT' && r.pathname === '/api/expenses/rules/1');
      expect(putReq?.body).toEqual({
        keyword: '스타벅스코리아',
        category_id: 1,
        is_excluded: false,
      });
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('삭제 버튼 클릭 시 Confirm 모달 확인 후 deleteRule API를 호출하고 취소 시 호출하지 않는다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');

    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        onSuccess={mockOnSuccess}
        categories={mockCategories}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
    });

    // 취소 시 삭제 API 미호출
    fireEvent.click(screen.getAllByLabelText(/삭제:/i)[0]);
    let dialog = await screen.findByTestId('confirm-dialog');
    expect(within(dialog).getByText(/스타벅스/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: '취소' }));
    expect(fakeHttp.requests.some((r) => r.method === 'DELETE' && r.pathname === '/api/expenses/rules/1')).toBe(false);

    // 확인 시 삭제 API 호출
    fireEvent.click(screen.getAllByLabelText(/삭제:/i)[0]);
    dialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: '삭제' }));

    expect(confirmSpy).not.toHaveBeenCalled();

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.method === 'DELETE' && r.pathname === '/api/expenses/rules/1')).toBe(true);
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('닫기 버튼 클릭 시 onClose 콜백이 호출된다', async () => {
    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        categories={mockCategories}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText('닫기'));
    expect(mockOnClose).toHaveBeenCalled();
  });

  it('네이티브 <dialog>로 렌더링되고 중복 role/aria-modal 없이 제목과 연결되며 close 이벤트 시 onClose를 호출한다', async () => {
    renderWithProviders(
      <ExpenseRulesModal
        isOpen={true}
        onClose={mockOnClose}
        categories={mockCategories}
      />
    );

    const dialog = screen.getByRole('dialog', { name: '자동분류 규칙 관리' });
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    expect(dialog).not.toHaveAttribute('role');
    expect(dialog).not.toHaveAttribute('aria-modal');

    await waitFor(() => {
      expect(screen.getByText('스타벅스')).toBeInTheDocument();
    });

    dialog.close();
    expect(mockOnClose).toHaveBeenCalledTimes(1);
  });
});
