import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import ConnectionPage from './ConnectionPage';
import { installFakeFetch } from '../test/fakeHttp';

describe('ConnectionPage', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('PageShell·단일 h1 PageHeader(API 연결)와 클린 라이트 스타일로 초기 렌더링된다', () => {
    const { container } = render(<ConnectionPage />);

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0]).toHaveTextContent('API 연결');

    expect(container.firstElementChild.className).toContain('max-w-7xl');
    expect(container.innerHTML).not.toContain('rounded-3xl');
    expect(container.innerHTML).not.toContain('text-4xl');
    expect(container.innerHTML).not.toContain('from-slate-900');
    expect(container.innerHTML).not.toContain('blur-3xl');

    expect(screen.getByRole('button', { name: /전체 연결 테스트 시작/i })).toBeInTheDocument();
  });

  it('연결 테스트 실행 시 성공·실패 카드를 클린 라이트 토큰과 tabular-nums로 표시한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/connection/test': {
        data: [
          {
            broker: '키움증권',
            account: '주식1',
            token_success: true,
            api_success: true,
            acct_no: '1234-5678',
            message: '정상적으로 조회되었습니다',
          },
          {
            broker: '키움증권',
            account: '주식2',
            token_success: false,
            api_success: false,
            acct_no: null,
            message: '토큰 발급 실패',
          },
        ],
      },
    });

    const { container } = render(<ConnectionPage />);
    fireEvent.click(screen.getByRole('button', { name: /전체 연결 테스트 시작/i }));

    await waitFor(() => {
      expect(screen.getByText('주식1')).toBeInTheDocument();
      expect(screen.getByText('주식2')).toBeInTheDocument();
    });

    expect(screen.getByText('1234-5678').className).toContain('tabular-nums');
    expect(screen.getByText('연결 정상')).toBeInTheDocument();
    expect(screen.getByText('연결 실패')).toBeInTheDocument();
    expect(screen.getByText('정상적으로 조회되었습니다')).toBeInTheDocument();
    expect(screen.getByText('토큰 발급 실패')).toBeInTheDocument();
    expect(container.innerHTML).not.toContain('rounded-3xl');
    expect(container.innerHTML).not.toContain('rounded-[22px]');
  });

  it('API 요청 실패 시 오류 안내를 표시한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/connection/test': {
        status: 500,
        body: { detail: '연결 점검 서버 오류' },
      },
    });

    render(<ConnectionPage />);
    fireEvent.click(screen.getByRole('button', { name: /전체 연결 테스트 시작/i }));

    expect(await screen.findByText('연결 점검 서버 오류')).toBeInTheDocument();
  });
});
