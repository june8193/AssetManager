import { screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import AccountsTab from './AccountsTab';
import { installFakeFetch } from '../../test/fakeHttp';
import { renderWithProviders } from '../../test/renderWithProviders';

describe('AccountsTab', () => {
  let fakeHttp;

  const mockAccounts = [
    { id: 1, user_id: 1, name: '123-456', provider: 'TestBank', alias: 'Main', account_type: 'BROKERAGE', is_active: true },
  ];
  const mockUsers = [{ id: 1, name: 'Test User' }];

  beforeEach(() => {
    localStorage.clear();
    fakeHttp = installFakeFetch({
      'GET /api/db/accounts': mockAccounts,
      'GET /api/db/users': mockUsers,
      'POST /api/db/accounts': { id: 2 },
      'PUT /api/db/accounts/1': { id: 1 },
      'DELETE /api/db/accounts/1': { message: '삭제되었습니다.' },
    });
    vi.stubGlobal('confirm', vi.fn(() => true));
  });

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('계좌 목록이 렌더링되어야 한다', async () => {
    const { container } = renderWithProviders(<AccountsTab />);

    await waitFor(() => {
      expect(screen.getByText('123-456')).toBeInTheDocument();
      expect(screen.getByText('TestBank')).toBeInTheDocument();
      expect(screen.getAllByText('BROKERAGE').length).toBeGreaterThan(0);
      expect(screen.getAllByText('Test User').length).toBeGreaterThan(0);
    });

    expect(container.querySelector('thead')?.className).toContain('sticky');
    expect(container.querySelector('thead')?.className).toContain('top-0');
    expect(screen.getByText('1').className).toContain('tabular-nums');
  });

  it('새 계좌 추가 폼이 작동해야 한다', async () => {
    renderWithProviders(<AccountsTab />);

    await waitFor(() => {
      expect(screen.getByPlaceholderText('예: 5526-9093')).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText('예: 5526-9093'), { target: { value: '999-999', name: 'name' } });
    fireEvent.change(screen.getByPlaceholderText('예: KB증권'), { target: { value: 'NewBank', name: 'provider' } });
    fireEvent.change(screen.getByLabelText('종류'), { target: { value: 'BANK', name: 'account_type' } });
    fireEvent.click(screen.getByRole('button', { name: /추가/i }));

    await waitFor(() => {
      const postReq = fakeHttp.requests.find((r) => r.method === 'POST' && r.pathname === '/api/db/accounts');
      expect(postReq).toBeDefined();
      expect(postReq.body).toMatchObject({
        name: '999-999',
        provider: 'NewBank',
        account_type: 'BANK',
      });
    });
  });

  it('수정 버튼 클릭 시 폼에 데이터가 채워지고 저장할 수 있어야 한다', async () => {
    renderWithProviders(<AccountsTab />);

    await waitFor(() => {
      expect(screen.getByText('123-456')).toBeInTheDocument();
    });

    fireEvent.click(screen.getAllByTitle('수정')[0]);

    expect(screen.getByDisplayValue('123-456')).toBeInTheDocument();
    expect(screen.getByDisplayValue('TestBank')).toBeInTheDocument();
    expect(screen.getByDisplayValue('BROKERAGE')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /저장/i }));

    await waitFor(() => {
      const putReq = fakeHttp.requests.find((r) => r.method === 'PUT' && r.pathname === '/api/db/accounts/1');
      expect(putReq).toBeDefined();
      expect(putReq.body).toMatchObject({
        name: '123-456',
        provider: 'TestBank',
      });
    });
  });
});
