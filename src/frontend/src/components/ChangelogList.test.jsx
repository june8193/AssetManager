import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import ChangelogList from './ChangelogList';

describe('ChangelogList', () => {
  it('로딩 중일 때 로딩 안내를 표시한다', () => {
    render(<ChangelogList loading={true} releases={[]} error={null} />);
    expect(screen.getByText(/업데이트 내역을 불러오는 중/i)).toBeInTheDocument();
  });

  it('오류 발생 시 오류 메시지와 재시도 버튼을 표시하고 클릭 시 onRetry를 호출한다', () => {
    const onRetry = vi.fn();
    render(
      <ChangelogList
        loading={false}
        releases={[]}
        error="네트워크 오류가 발생했습니다."
        onRetry={onRetry}
      />
    );

    expect(screen.getByText('네트워크 오류가 발생했습니다.')).toBeInTheDocument();
    const retryButton = screen.getByRole('button', { name: '다시 시도' });
    fireEvent.click(retryButton);
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('릴리즈 목록이 비어 있을 때 빈 상태 안내를 표시한다', () => {
    render(<ChangelogList loading={false} releases={[]} error={null} />);
    expect(screen.getByText(/표시할 업데이트 내역이 없습니다/i)).toBeInTheDocument();
  });

  it('최신 릴리즈에 최신 배지를 표시하고 상위 3개는 기본 펼침, 4번째 이후는 기본 접힘으로 렌더링하며 헤더 클릭 시 토글한다', () => {
    const releases = [
      {
        version: '2.16.0',
        date: '2026-12-19',
        is_latest: true,
        sections: [{ type: 'Added', items: [{ title: '첫 번째 기능', details: [] }] }],
      },
      {
        version: '2.15.0',
        date: '2026-12-10',
        is_latest: false,
        sections: [{ type: 'Changed', items: [{ title: '두 번째 변경', details: [] }] }],
      },
      {
        version: '2.14.0',
        date: '2026-12-01',
        is_latest: false,
        sections: [{ type: 'Fixed', items: [{ title: '세 번째 수정', details: [] }] }],
      },
      {
        version: '2.13.0',
        date: '2026-11-20',
        is_latest: false,
        sections: [{ type: 'Improved', items: [{ title: '네 번째 개선', details: [] }] }],
      },
    ];

    render(<ChangelogList loading={false} releases={releases} error={null} />);

    expect(screen.getByText('최신')).toBeInTheDocument();
    expect(screen.getByText('v2.16.0')).toBeInTheDocument();
    expect(screen.getByText('2026-12-19')).toBeInTheDocument();

    // 상위 3개 기본 펼침
    expect(screen.getByText('첫 번째 기능')).toBeInTheDocument();
    expect(screen.getByText('두 번째 변경')).toBeInTheDocument();
    expect(screen.getByText('세 번째 수정')).toBeInTheDocument();

    // 4번째는 기본 접힘
    expect(screen.queryByText('네 번째 개선')).not.toBeInTheDocument();

    // 4번째 헤더 클릭 시 펼쳐짐
    const fourthToggle = screen.getByRole('button', { name: /v2\.13\.0/ });
    expect(fourthToggle).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(fourthToggle);
    expect(fourthToggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('네 번째 개선')).toBeInTheDocument();

    // 첫 번째 헤더 클릭 시 접힘
    const firstToggle = screen.getByRole('button', { name: /v2\.16\.0/ });
    expect(firstToggle).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(firstToggle);
    expect(firstToggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('첫 번째 기능')).not.toBeInTheDocument();
  });

  it('섹션별 컬러 배지, 하위 상세 설명, 인라인 굵게/코드 서식을 XSS 위험 없이 안전하게 렌더링한다', () => {
    const releases = [
      {
        version: '2.16.0',
        date: '2026-12-19',
        is_latest: true,
        sections: [
          {
            type: 'Added',
            items: [
              {
                title: '**신규 기능** 추가 (`GET /api/changelog`)',
                details: ['세부 설명 <img src=x onerror=alert(1)> 포함'],
              },
            ],
          },
          {
            type: 'Changed',
            items: [{ title: '변경 항목', details: [] }],
          },
          {
            type: 'Fixed',
            items: [{ title: '수정 항목', details: [] }],
          },
          {
            type: 'Improved',
            items: [{ title: '개선 항목', details: [] }],
          },
          {
            type: 'Removed',
            items: [{ title: '제거 항목', details: [] }],
          },
        ],
      },
    ];

    const { container } = render(
      <ChangelogList loading={false} releases={releases} error={null} />
    );

    // 섹션 배지 및 서로 다른 컬러 클래스 적용 확인
    const badgeClasses = ['Added', 'Changed', 'Fixed', 'Improved', 'Removed'].map((type) => {
      const badge = screen.getByText(type);
      expect(badge).toBeInTheDocument();
      return badge.className;
    });
    expect(new Set(badgeClasses).size).toBe(5);

    // 인라인 볼드 & 코드가 React 엘리먼트로 렌더링됨
    const strongEl = screen.getByText('신규 기능');
    expect(strongEl.tagName).toBe('STRONG');
    const codeEl = screen.getByText('GET /api/changelog');
    expect(codeEl.tagName).toBe('CODE');

    // 하위 상세 설명 렌더링 및 XSS 태그가 DOM 노드로 파싱되지 않고 텍스트로 출력됨
    expect(screen.getByText('세부 설명 <img src=x onerror=alert(1)> 포함')).toBeInTheDocument();
    expect(container.querySelector('img')).toBeNull();
    expect(container.querySelector('script')).toBeNull();
  });
});
