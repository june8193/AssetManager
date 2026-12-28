import React from 'react';
import { screen, fireEvent, waitFor, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import PaymentMethodsModal from './PaymentMethodsModal';
import { installFakeFetch } from '../test/fakeHttp';
import { renderWithProviders } from '../test/renderWithProviders';

describe('PaymentMethodsModal 컴포넌트', () => {
  let fakeHttp;

  const mockMethods = [
    {
      id: 1,
      owner: '장준',
      institution: '카카오뱅크',
      alias: '장준 카카오뱅크',
      account_number: '3333',
      is_active: true,
    },
    {
      id: 2,
      owner: '장준',
      institution: '현대카드',
      alias: '장준 현대카드',
      account_number: '1002',
      is_active: true,
    },
  ];

  const mockOnClose = vi.fn();
  const mockOnSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    fakeHttp = installFakeFetch({
      'GET /api/expenses/payment-methods': mockMethods,
      'POST /api/expenses/payment-methods': { id: 3 },
      'PUT /api/expenses/payment-methods/1': { id: 1 },
      'DELETE /api/expenses/payment-methods/1': { status: 204, body: null },
    });
  });

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('isOpen이 false이면 렌더링되지 않는다', () => {
    renderWithProviders(
      <PaymentMethodsModal isOpen={false} onClose={mockOnClose} />
    );
    expect(screen.queryByTestId('payment-methods-modal')).not.toBeInTheDocument();
  });

  it('isOpen이 true이면 결제수단 목록이 렌더링되고 비밀번호 컬럼이 존재하지 않는다', async () => {
    renderWithProviders(
      <PaymentMethodsModal isOpen={true} onClose={mockOnClose} onSuccess={mockOnSuccess} />
    );

    expect(screen.getByText('결제수단 관리')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('장준 카카오뱅크')).toBeInTheDocument();
      expect(screen.getByText('장준 현대카드')).toBeInTheDocument();
      expect(screen.getByText('3333')).toBeInTheDocument();
    });

    expect(screen.queryByRole('columnheader', { name: /비밀번호/i })).not.toBeInTheDocument();
    expect(screen.queryByText('••••••')).not.toBeInTheDocument();
  });

  it('결제수단 추가 버튼 클릭 시 비밀번호 입력란 없이 신규 등록을 수행한다', async () => {
    renderWithProviders(
      <PaymentMethodsModal isOpen={true} onClose={mockOnClose} onSuccess={mockOnSuccess} />
    );

    await waitFor(() => {
      expect(screen.getByText('장준 카카오뱅크')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId('add-pm-button'));
    expect(screen.getByText('새 결제수단 추가')).toBeInTheDocument();
    expect(screen.queryByText(/기본 복호화 비밀번호/i)).not.toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('예: 현대카드, 카카오뱅크'), { target: { value: '신한카드' } });
    fireEvent.change(screen.getByPlaceholderText('예: 장준 현대카드'), { target: { value: '장준 신한카드' } });
    fireEvent.click(screen.getByRole('button', { name: '등록하기' }));

    await waitFor(() => {
      const postReq = fakeHttp.requests.find((r) => r.method === 'POST' && r.pathname === '/api/expenses/payment-methods');
      expect(postReq).toBeDefined();
      expect(postReq.body).not.toHaveProperty('default_password');
      expect(postReq.body).toMatchObject({
        institution: '신한카드',
        alias: '장준 신한카드',
      });
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('수정 버튼 클릭 시 비밀번호 입력란 없이 수정 저장을 수행한다', async () => {
    renderWithProviders(
      <PaymentMethodsModal isOpen={true} onClose={mockOnClose} onSuccess={mockOnSuccess} />
    );

    await waitFor(() => {
      expect(screen.getByText('장준 카카오뱅크')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByLabelText(/수정:/i)[0]);
    expect(screen.getByText('결제수단 정보 수정')).toBeInTheDocument();
    expect(screen.queryByText(/기본 복호화 비밀번호/i)).not.toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('예: 장준 현대카드'), { target: { value: '장준 카뱅 수정' } });
    fireEvent.click(screen.getByRole('button', { name: '수정 저장' }));

    await waitFor(() => {
      const putReq = fakeHttp.requests.find((r) => r.method === 'PUT' && r.pathname === '/api/expenses/payment-methods/1');
      expect(putReq).toBeDefined();
      expect(putReq.body).not.toHaveProperty('default_password');
      expect(putReq.body).toMatchObject({ alias: '장준 카뱅 수정' });
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('삭제 버튼 클릭 시 Confirm 모달 확인 후 삭제 API를 호출한다', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm');

    renderWithProviders(
      <PaymentMethodsModal isOpen={true} onClose={mockOnClose} onSuccess={mockOnSuccess} />
    );

    await waitFor(() => {
      expect(screen.getByText('장준 카카오뱅크')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByLabelText(/삭제:/i)[0]);

    const dialog = await screen.findByTestId('confirm-dialog');
    fireEvent.click(within(dialog).getByRole('button', { name: '삭제' }));

    expect(confirmSpy).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.method === 'DELETE' && r.pathname === '/api/expenses/payment-methods/1')).toBe(true);
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it('닫기 버튼 클릭 시 onClose 콜백이 호출된다', async () => {
    renderWithProviders(
      <PaymentMethodsModal isOpen={true} onClose={mockOnClose} />
    );

    await waitFor(() => {
      expect(screen.getByText('장준 카카오뱅크')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByLabelText('닫기'));
    expect(mockOnClose).toHaveBeenCalled();
  });

  it('네이티브 <dialog>로 렌더링되고 중복 role/aria-modal 없이 제목과 연결되며 close 이벤트 시 onClose를 호출한다', async () => {
    renderWithProviders(
      <PaymentMethodsModal isOpen={true} onClose={mockOnClose} />
    );

    const dialog = screen.getByRole('dialog', { name: '결제수단 관리' });
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    expect(dialog).not.toHaveAttribute('role');
    expect(dialog).not.toHaveAttribute('aria-modal');

    await waitFor(() => {
      expect(screen.getByText('장준 카카오뱅크')).toBeInTheDocument();
    });

    dialog.close();
    expect(mockOnClose).toHaveBeenCalledTimes(1);
  });
});
