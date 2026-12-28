import React from 'react';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { ToastProvider, useToast } from './ToastContext';

function ToastTrigger({ duration }) {
  const { toast, clearToasts } = useToast();
  return (
    <div>
      <button type="button" onClick={() => toast.success('저장되었습니다.', { duration })}>
        성공 토스트
      </button>
      <button type="button" onClick={() => toast.info('동기화를 시작합니다.', { duration })}>
        정보 토스트
      </button>
      <button type="button" onClick={() => toast.warning('일부 항목이 누락되었습니다.', { duration })}>
        경고 토스트
      </button>
      <button type="button" onClick={() => toast.error('요청 처리에 실패했습니다.', { duration })}>
        오류 토스트
      </button>
      <button type="button" onClick={() => toast('기본 안내 메시지', { duration })}>
        기본 토스트
      </button>
      <button type="button" onClick={() => clearToasts()}>
        모두 닫기
      </button>
    </div>
  );
}

describe('ToastContext', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('ToastProvider 외부에서 useToast 호출 시 에러를 던진다', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    function Broken() {
      useToast();
      return null;
    }

    expect(() => render(<Broken />)).toThrow(/ToastProvider/);
    spy.mockRestore();
  });

  it('성공·정보·경고·오류 토스트를 우측 하단 region(popover="manual")에 표시하고 적절한 ARIA role을 부여한다', () => {
    render(
      <ToastProvider>
        <ToastTrigger duration={0} />
      </ToastProvider>
    );

    const region = screen.getByRole('region', { name: '알림' });
    const popover = region.querySelector('[popover="manual"]');
    expect(popover).not.toBeNull();
    expect(popover.matches(':popover-open')).toBe(false);

    fireEvent.click(screen.getByRole('button', { name: '성공 토스트' }));
    fireEvent.click(screen.getByRole('button', { name: '정보 토스트' }));
    fireEvent.click(screen.getByRole('button', { name: '경고 토스트' }));
    fireEvent.click(screen.getByRole('button', { name: '오류 토스트' }));

    expect(popover.matches(':popover-open')).toBe(true);

    const statuses = screen.getAllByRole('status');
    expect(statuses).toHaveLength(2);
    expect(statuses[0]).toHaveTextContent('저장되었습니다.');
    expect(statuses[0]).toHaveAttribute('data-toast-type', 'success');
    expect(statuses[1]).toHaveTextContent('동기화를 시작합니다.');
    expect(statuses[1]).toHaveAttribute('data-toast-type', 'info');

    const alerts = screen.getAllByRole('alert');
    expect(alerts).toHaveLength(2);
    expect(alerts[0]).toHaveTextContent('일부 항목이 누락되었습니다.');
    expect(alerts[0]).toHaveAttribute('data-toast-type', 'warning');
    expect(alerts[1]).toHaveTextContent('요청 처리에 실패했습니다.');
    expect(alerts[1]).toHaveAttribute('data-toast-type', 'error');
  });

  it('수동 닫기 버튼으로 개별 토스트를 닫고, 모두 닫히면 popover를 닫는다', () => {
    render(
      <ToastProvider>
        <ToastTrigger duration={0} />
      </ToastProvider>
    );

    const region = screen.getByRole('region', { name: '알림' });
    const popover = region.querySelector('[popover="manual"]');
    fireEvent.click(screen.getByRole('button', { name: '성공 토스트' }));
    fireEvent.click(screen.getByRole('button', { name: '기본 토스트' }));

    const closeButtons = screen.getAllByRole('button', { name: '알림 닫기' });
    expect(closeButtons).toHaveLength(2);

    fireEvent.click(closeButtons[0]);
    expect(screen.queryByText('저장되었습니다.')).not.toBeInTheDocument();
    expect(screen.getByText('기본 안내 메시지')).toBeInTheDocument();
    expect(popover.matches(':popover-open')).toBe(true);

    fireEvent.click(screen.getByRole('button', { name: '알림 닫기' }));
    expect(screen.queryByText('기본 안내 메시지')).not.toBeInTheDocument();
    expect(popover.matches(':popover-open')).toBe(false);
  });

  it('기본 자동 닫힘 시간이 지나면 토스트가 자동으로 사라진다', () => {
    vi.useFakeTimers();

    render(
      <ToastProvider>
        <ToastTrigger />
      </ToastProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: '성공 토스트' }));
    expect(screen.getByText('저장되었습니다.')).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(3999);
    });
    expect(screen.getByText('저장되었습니다.')).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(screen.queryByText('저장되었습니다.')).not.toBeInTheDocument();
  });

  it('토스트에 마우스를 올리거나 포커스가 머무는 동안은 자동 닫힘을 일시정지한다', () => {
    vi.useFakeTimers();

    render(
      <ToastProvider>
        <ToastTrigger duration={2000} />
      </ToastProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: '정보 토스트' }));
    const toastEl = screen.getByRole('status');

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    fireEvent.mouseEnter(toastEl);

    act(() => {
      vi.advanceTimersByTime(5000);
    });
    expect(screen.getByText('동기화를 시작합니다.')).toBeInTheDocument();

    fireEvent.mouseLeave(toastEl);
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(screen.queryByText('동기화를 시작합니다.')).not.toBeInTheDocument();
  });

  it('clearToasts 호출 시 표시 중인 모든 토스트를 즉시 닫는다', () => {
    render(
      <ToastProvider>
        <ToastTrigger duration={0} />
      </ToastProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: '성공 토스트' }));
    fireEvent.click(screen.getByRole('button', { name: '오류 토스트' }));
    fireEvent.click(screen.getByRole('button', { name: '모두 닫기' }));

    expect(screen.queryByRole('status')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});
