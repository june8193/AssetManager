import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, afterEach } from 'vitest';
import MobileChangelogPage from './MobileChangelogPage';
import { installFakeFetch } from '../../test/fakeHttp';

const makeRelease = (version, date, isLatest = false) => ({
  version,
  date,
  is_latest: isLatest,
  sections: [
    {
      type: 'Added',
      items: [{ title: `${version} 신규 기능`, details: [`${version} 상세 설명`] }],
    },
  ],
});

describe('MobileChangelogPage', () => {
  let fakeHttp;

  afterEach(() => {
    fakeHttp?.restore();
  });

  it('진입 시 GET /api/changelog를 호출해 현재 버전, 최신 배지, 버전 카드 목록을 렌더링한다', async () => {
    fakeHttp = installFakeFetch({
      'GET /api/changelog': {
        current_version: '2.16.0',
        releases: [
          makeRelease('2.16.0', '2026-12-19', true),
          makeRelease('2.15.0', '2026-12-10'),
          makeRelease('2.14.0', '2026-12-01'),
          makeRelease('2.13.0', '2026-11-20'),
        ],
      },
    });

    render(<MobileChangelogPage />);

    expect(screen.getByText('업데이트 내역을 불러오는 중입니다...')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('2.16.0 신규 기능')).toBeInTheDocument();
    });

    expect(screen.getByText('현재 버전 v2.16.0')).toBeInTheDocument();
    expect(screen.getByText('최신')).toBeInTheDocument();

    // 상위 3개는 펼쳐지고, 4번째 버전은 기본 접힘 상태
    expect(screen.getByText('2.15.0 신규 기능')).toBeInTheDocument();
    expect(screen.getByText('2.14.0 신규 기능')).toBeInTheDocument();
    expect(screen.queryByText('2.13.0 신규 기능')).not.toBeInTheDocument();

    // 4번째 버전 카드 클릭 시 펼쳐짐
    fireEvent.click(screen.getByRole('button', { name: /v2\.13\.0/ }));
    expect(screen.getByText('2.13.0 신규 기능')).toBeInTheDocument();
  });

  it('API 조회 실패 시 오류 안내를 표시하고 다시 시도 버튼 클릭 시 재조회한다', async () => {
    let callCount = 0;
    fakeHttp = installFakeFetch({
      'GET /api/changelog': () => {
        callCount += 1;
        if (callCount === 1) {
          return { status: 500, body: { detail: '모바일 업데이트 조회 실패' } };
        }
        return {
          current_version: '2.16.0',
          releases: [makeRelease('2.16.0', '2026-12-19', true)],
        };
      },
    });

    render(<MobileChangelogPage />);

    await waitFor(() => {
      expect(screen.getByText('모바일 업데이트 조회 실패')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '다시 시도' }));

    await waitFor(() => {
      expect(screen.getByText('2.16.0 신규 기능')).toBeInTheDocument();
    });
    expect(callCount).toBe(2);
  });
});
