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
    const { container } = render(<SystemLogPage />);

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0]).toHaveTextContent('시스템 로그');
    expect(container.firstElementChild.className).toContain('max-w-7xl');

    await waitFor(() => {
      expect(screen.getByText(/Application started/i)).toBeDefined();
      expect(screen.getByText(/Failed connection/i)).toBeDefined();
    });
    expect(screen.getByText(/조건 일치 라인:/i).className).toContain('tabular-nums');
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

  it('client-pwa.log 파일 선택 시 클라이언트 로그 라인이 노출되고 레벨/키워드 필터가 동작한다', async () => {
    fakeHttp.restore();
    fakeHttp = installFakeFetch({
      'GET /api/v1/system/logs/files': [
        { name: 'pm2-err.log', size_bytes: 512, modified_at: '2026-08-03T09:00:00' },
        { name: 'client-pwa.log', size_bytes: 2048, modified_at: '2026-08-03T10:00:00' },
      ],
      'GET /api/v1/system/logs/content': (req) => {
        if (req.searchParams.get('filename') === 'client-pwa.log') {
          return {
            filename: 'client-pwa.log',
            total_lines: 1,
            lines: [
              '2026-08-03 10:00:00 | ERROR | [mobile/pwa] [viewer@example.com(viewer)] [2.0.1] [api] /dashboard | Fetch failed',
            ],
          };
        }
        return { filename: 'pm2-err.log', total_lines: 0, lines: [] };
      },
    });

    render(<SystemLogPage />);

    await waitFor(() => {
      expect(screen.getByRole('option', { name: /client-pwa\.log/i })).toBeDefined();
    });

    fireEvent.change(screen.getByLabelText('로그 파일 선택'), { target: { value: 'client-pwa.log' } });

    await waitFor(() => {
      expect(screen.getByText(/viewer@example\.com\(viewer\)/i)).toBeDefined();
      expect(screen.getByText(/Fetch failed/i)).toBeDefined();
    });

    fireEvent.change(screen.getByLabelText('로그 레벨 필터'), { target: { value: 'ERROR' } });
    fireEvent.change(screen.getByPlaceholderText('검색어 입력...'), { target: { value: 'mobile/pwa' } });
    fireEvent.click(screen.getByLabelText('키워드 검색 실행'));

    await waitFor(() => {
      const req = fakeHttp.requests.filter((r) => r.pathname === '/api/v1/system/logs/content').at(-1);
      expect(req?.searchParams.get('filename')).toBe('client-pwa.log');
      expect(req?.searchParams.get('level')).toBe('ERROR');
      expect(req?.searchParams.get('keyword')).toBe('mobile/pwa');
    });
  });
});
