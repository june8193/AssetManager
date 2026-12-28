import React from 'react';
import { screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import ExpenseCategoriesModal from './ExpenseCategoriesModal';
import { installFakeFetch } from '../test/fakeHttp';
import { renderWithProviders } from '../test/renderWithProviders';

describe('ExpenseCategoriesModal 컴포넌트', () => {
  let fakeHttp;

  const mockCategories = [
    { id: 1, name: '식비/카페', color: '#FF6B6B', is_default: true },
    { id: 2, name: '쇼핑', color: '#4ECDC4', is_default: true },
    { id: 3, name: '구독료', color: '#8B5CF6', is_default: true },
    { id: 4, name: '모임회비', color: '#EC4899', is_default: true },
    { id: 5, name: '여행', color: '#E056FD', is_default: false },
  ];

  const mockOnClose = vi.fn();
  const mockOnSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    fakeHttp = installFakeFetch({
      'GET /api/expenses/categories': mockCategories,
      'POST /api/expenses/categories': { id: 6, name: '반려동물', color: '#10B981' },
      'PUT /api/expenses/categories/1': { id: 1, name: '식비', color: '#FF6B6B' },
      'DELETE /api/expenses/categories/5': { status: 204, body: null },
    });
  });

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('isOpen이 false이면 렌더링되지 않는다', () => {
    renderWithProviders(
      <ExpenseCategoriesModal isOpen={false} onClose={mockOnClose} />
    );
    expect(screen.queryByTestId('expense-categories-modal')).not.toBeInTheDocument();
  });

  it('isOpen이 true이면 카테고리 목록이 렌더링되고 1차/2차 탭이 존재하지 않는다', async () => {
    renderWithProviders(
      <ExpenseCategoriesModal isOpen={true} onClose={mockOnClose} onSuccess={mockOnSuccess} />
    );

    expect(screen.getByText('지출 카테고리 관리')).toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: /1차 카테고리/i })).toBeNull();
    expect(screen.queryByRole('tab', { name: /2차 카테고리/i })).toBeNull();

    await waitFor(() => {
      expect(screen.getByText('식비/카페')).toBeInTheDocument();
      expect(screen.getByText('구독료')).toBeInTheDocument();
      expect(screen.getByText('모임회비')).toBeInTheDocument();
      expect(screen.getByText('여행')).toBeInTheDocument();
    });
  });

  it('카테고리 추가 버튼 클릭 시 폼이 표시되고 신규 등록을 수행한다', async () => {
    renderWithProviders(
      <ExpenseCategoriesModal isOpen={true} onClose={mockOnClose} onSuccess={mockOnSuccess} />
    );

    await waitFor(() => {
      expect(screen.getByText('식비/카페')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId('add-cat-button'));
    expect(screen.getByText('새 카테고리 추가')).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/예: 식비, 구독료, 반려동물/i), { target: { value: '반려동물' } });
    fireEvent.click(screen.getByLabelText('색상 선택: #10B981'));
    fireEvent.click(screen.getByRole('button', { name: '등록하기' }));

    await waitFor(() => {
      const postReq = fakeHttp.requests.find((r) => r.method === 'POST' && r.pathname === '/api/expenses/categories');
      expect(postReq).toBeDefined();
      expect(postReq.body).toMatchObject({ name: '반려동물', color: '#10B981' });
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('수정 버튼 클릭 시 기존 정보로 폼이 채워지고 수정 저장을 수행한다', async () => {
    renderWithProviders(
      <ExpenseCategoriesModal isOpen={true} onClose={mockOnClose} onSuccess={mockOnSuccess} />
    );

    await waitFor(() => {
      expect(screen.getByText('식비/카페')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByLabelText(/수정:/i)[0]);
    expect(screen.getByText('카테고리 정보 수정')).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/예: 식비, 구독료, 반려동물/i), { target: { value: '외식/카페' } });
    fireEvent.click(screen.getByRole('button', { name: '수정 저장' }));

    await waitFor(() => {
      const putReq = fakeHttp.requests.find((r) => r.method === 'PUT' && r.pathname === '/api/expenses/categories/1');
      expect(putReq).toBeDefined();
      expect(putReq.body).toMatchObject({ name: '외식/카페' });
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('삭제 버튼 클릭 시 Confirm 모달 확인 후 삭제 API를 호출한다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');

    renderWithProviders(
      <ExpenseCategoriesModal isOpen={true} onClose={mockOnClose} onSuccess={mockOnSuccess} />
    );

    await waitFor(() => {
      expect(screen.getByText('식비/카페')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByLabelText(/삭제:/i)[4]);

    const dialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: '삭제' }));

    expect(confirmSpy).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.method === 'DELETE' && r.pathname === '/api/expenses/categories/5')).toBe(true);
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('닫기 버튼 클릭 시 onClose 콜백이 호출된다', async () => {
    renderWithProviders(
      <ExpenseCategoriesModal isOpen={true} onClose={mockOnClose} />
    );

    await waitFor(() => {
      expect(screen.getByText('식비/카페')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText('닫기'));
    expect(mockOnClose).toHaveBeenCalled();
  });

  it('네이티브 <dialog>로 렌더링되고 중복 role/aria-modal 없이 제목과 연결되며 close 이벤트 시 onClose를 호출한다', async () => {
    renderWithProviders(
      <ExpenseCategoriesModal isOpen={true} onClose={mockOnClose} />
    );

    const dialog = screen.getByRole('dialog', { name: '지출 카테고리 관리' });
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    expect(dialog).not.toHaveAttribute('role');
    expect(dialog).not.toHaveAttribute('aria-modal');

    await waitFor(() => {
      expect(screen.getByText('식비/카페')).toBeInTheDocument();
    });

    dialog.close();
    expect(mockOnClose).toHaveBeenCalledTimes(1);
  });
});
