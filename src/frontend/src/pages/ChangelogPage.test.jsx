import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import ChangelogPage from './ChangelogPage';
import { installFakeFetch } from '../test/fakeHttp';

describe('ChangelogPage', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('진입 시 GET /api/changelog를 호출해 현재 버전과 릴리즈 목록을 렌더링한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/changelog': {
        current_version: '2.16.0',
        releases: [
          {
            version: '2.16.0',
            date: '2026-12-19',
            is_latest: true,
            sections: [
              {
                type: 'Added',
                items: [{ title: '업데이트 내역 페이지 추가', details: [] }],
              },
            ],
          },
        ],
      },
    });

    const { container } = render(<ChangelogPage />);

    const headings = screen.getAllByRole('heading', { level: 1 });
    expect(headings).toHaveLength(1);
    expect(headings[0]).toHaveTextContent('업데이트 내역');
    expect(container.firstElementChild.className).toContain('max-w-7xl');

    await waitFor(() => {
      expect(screen.getByText('업데이트 내역 페이지 추가')).toBeInTheDocument();
    });

    const versionBadge = screen.getByText('현재 버전 v2.16.0');
    expect(versionBadge).toBeInTheDocument();
    expect(versionBadge.className).toContain('tabular-nums');
    expect(screen.getByText('최신')).toBeInTheDocument();
  });

  it('API 조회 실패 시 오류 안내를 표시하고 다시 시도 버튼 클릭 시 재조회한다', async () => {
    let callCount = 0;
    fakeHttp = installFakeFetch({
      'GET /api/changelog': () => {
        callCount += 1;
        if (callCount === 1) {
          return { status: 500, body: { detail: '서버 오류가 발생했습니다.' } };
        }
        return {
          current_version: '2.16.0',
          releases: [
            {
              version: '2.16.0',
              date: '2026-12-19',
              is_latest: true,
              sections: [
                {
                  type: 'Fixed',
                  items: [{ title: '복구된 변경 이력', details: [] }],
                },
              ],
            },
          ],
        };
      },
    });

    render(<ChangelogPage />);

    await waitFor(() => {
      expect(screen.getByText('서버 오류가 발생했습니다.')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '다시 시도' }));

    await waitFor(() => {
      expect(screen.getByText('복구된 변경 이력')).toBeInTheDocument();
    });
    expect(callCount).toBe(2);
  });
});
