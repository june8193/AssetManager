import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import SystemLogPage from './SystemLogPage';
import { installFakeFetch } from '../test/fakeHttp';

describe('SystemLogPage', () => {
  let fakeHttp;

  const mockFiles = [
    { name: 'app.log', size_bytes: 1024, modified_at: '2026-08-03T10:00:00' },
  ];
  const mockContent = {
    filename: 'app.log',
    total_lines: 2,
    lines: [
      '2026-08-03 [INFO] Application started',
      '2026-08-03 [ERROR] Failed connection',
    ],
  };

  beforeEach(() => {
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/logs/files': mockFiles,
      'GET /api/v1/system/logs/content': mockContent,
    });
  });

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('로그 파일 목록 및 로그 라인을 정상적으로 렌더링한다', async () => {
    render(<SystemLogPage />);

    expect(screen.getByText('시스템 로그 보기')).toBeDefined();

    await waitFor(() => {
      expect(screen.getByText(/Application started/i)).toBeDefined();
      expect(screen.getByText(/Failed connection/i)).toBeDefined();
    });
  });

  it('로그 레벨 필터 및 키워드 검색 시 올바른 쿼리 파라미터로 조회한다', async () => {
    render(<SystemLogPage />);

    await waitFor(() => {
      const req = fakeHttp.requests.find((r) => r.pathname === '/api/v1/system/logs/content');
      expect(req?.searchParams.get('filename')).toBe('app.log');
      expect(req?.searchParams.get('lines')).toBe('100');
    });

    fireEvent.change(screen.getByLabelText('로그 레벨 필터'), { target: { value: 'ERROR' } });

    await waitFor(() => {
      const req = fakeHttp.requests.filter((r) => r.pathname === '/api/v1/system/logs/content').at(-1);
      expect(req?.searchParams.get('level')).toBe('ERROR');
    });

    fireEvent.change(screen.getByPlaceholderText('검색어 입력...'), { target: { value: 'connection' } });
    fireEvent.click(screen.getByLabelText('키워드 검색 실행'));

    await waitFor(() => {
      const req = fakeHttp.requests.filter((r) => r.pathname === '/api/v1/system/logs/content').at(-1);
      expect(req?.searchParams.get('lines')).toBe('100');
      expect(req?.searchParams.get('level')).toBe('ERROR');
      expect(req?.searchParams.get('keyword')).toBe('connection');
    });
  });

  it('표시 줄 수(Tail) 선택을 변경하면 해당 라인 수로 로그를 다시 조회한다', async () => {
    render(<SystemLogPage />);

    await waitFor(() => {
      expect(fakeHttp.requests.some((r) => r.pathname === '/api/v1/system/logs/content')).toBe(true);
    });

    fireEvent.change(screen.getByLabelText('표시 줄 수 (Tail)'), { target: { value: '500' } });

    await waitFor(() => {
      const req = fakeHttp.requests.filter((r) => r.pathname === '/api/v1/system/logs/content').at(-1);
      expect(req?.searchParams.get('filename')).toBe('app.log');
      expect(req?.searchParams.get('lines')).toBe('500');
    });
  });
});
