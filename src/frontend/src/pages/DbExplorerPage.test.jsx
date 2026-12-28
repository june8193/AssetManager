import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import DbExplorerPage from './DbExplorerPage';
import { installFakeFetch } from '../test/fakeHttp';

describe('DbExplorerPage', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('테이블 목록 및 데이터 정렬이 포함된 화면을 정상적으로 렌더링한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/db/tables': [{ name: 'accounts', row_count: 5 }],
      'GET /api/v1/system/db/schema/accounts': {
        table_name: 'accounts',
        columns: [{ name: 'id', type: 'INTEGER', primary_key: true, nullable: false }],
        foreign_keys: [
          { name: 'fk_accounts_user', constrained_columns: ['user_id'], referred_table: 'users', referred_columns: ['id'] },
        ],
      },
      'POST /api/v1/system/db/query': {
        columns: ['id', 'name', 'provider'],
        rows: [[1, 'Main Account', 'Kiwoom']],
        row_count: 1,
        truncated: false,
      },
    });

    const { container } = render(<DbExplorerPage />);

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0]).toHaveTextContent('DB 탐색기');
    expect(container.firstElementChild.className).toContain('max-w-7xl');

    await waitFor(() => {
      expect(screen.getByText('accounts')).toBeDefined();
      expect(screen.getByText('Main Account')).toBeDefined();
    });

    expect(screen.getByText('1개').className).toContain('tabular-nums');
    expect(screen.getByText('1 페이지').className).toContain('tabular-nums');
    expect(container.querySelector('thead')?.className).toContain('sticky');
    expect(container.querySelector('thead')?.className).toContain('top-0');

    fireEvent.click(screen.getByText('name'));
    await waitFor(() => {
      expect(screen.getByText('Main Account')).toBeDefined();
    });
  });

  it('스키마 탭 전환 시 컬럼 및 외래 키(FK) 정보를 표시한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/db/tables': [{ name: 'accounts', row_count: 5 }],
      'GET /api/v1/system/db/schema/accounts': {
        table_name: 'accounts',
        columns: [{ name: 'user_id', type: 'INTEGER', primary_key: false, nullable: false }],
        foreign_keys: [
          { name: 'fk_accounts_user', constrained_columns: ['user_id'], referred_table: 'users', referred_columns: ['id'] },
        ],
      },
      'POST /api/v1/system/db/query': { columns: [], rows: [], row_count: 0, truncated: false },
    });

    render(<DbExplorerPage />);

    fireEvent.click(screen.getByText('스키마 및 외래키(FK)'));

    await waitFor(() => {
      expect(screen.getByText('외래 키 (Foreign Keys)')).toBeDefined();
      expect(screen.getByText('users')).toBeDefined();
    });
  });

  it('SQL 직접 실행 탭 전환 및 쿼리 실행이 동작한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/db/tables': [{ name: 'accounts', row_count: 5 }],
      'GET /api/v1/system/db/schema/accounts': { columns: [], foreign_keys: [] },
      'POST /api/v1/system/db/query': {
        columns: ['name'],
        rows: [['Test Account']],
        row_count: 1,
        truncated: false,
      },
    });

    render(<DbExplorerPage />);

    fireEvent.click(screen.getByText('SQL 직접 실행'));
    expect(screen.getByText('쿼리 실행')).toBeDefined();

    const textarea = screen.getByPlaceholderText('SELECT * FROM accounts LIMIT 10;');
    fireEvent.change(textarea, { target: { value: 'SELECT name FROM accounts;' } });
    fireEvent.click(screen.getByText('쿼리 실행'));

    await waitFor(() => {
      expect(screen.getByText('Test Account')).toBeDefined();
    });
  });
});
