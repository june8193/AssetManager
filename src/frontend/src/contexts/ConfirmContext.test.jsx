import React, { useState } from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { ConfirmProvider, useConfirm } from './ConfirmContext';

function ConfirmHarness({ options }) {
  const { confirm } = useConfirm();
  const [result, setResult] = useState('pending');

  const handleOpen = async () => {
    const ok = await confirm(options);
    setResult(String(ok));
  };

  return (
    <div>
      <button type="button" onClick={handleOpen}>
        확인 열기
      </button>
      <span data-testid="confirm-result">{result}</span>
    </div>
  );
}

describe('ConfirmContext', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('ConfirmProvider 외부에서 useConfirm 호출 시 에러를 던진다', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    function Broken() {
      useConfirm();
      return null;
    }

    expect(() => render(<Broken />)).toThrow(/ConfirmProvider/);
    spy.mockRestore();
  });

  it('확인 버튼 클릭 시 Promise가 true를 반환하고 다이얼로그를 닫는다', async () => {
    render(
      <ConfirmProvider>
        <ConfirmHarness options={{ title: '변경 저장', message: '계속 진행할까요?', confirmLabel: '진행', cancelLabel: '취소' }} />
      </ConfirmProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: '확인 열기' }));

    const dialog = screen.getByRole('dialog', { name: '변경 저장' });
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    expect(dialog).toHaveAttribute('closedby', 'any');
    expect(screen.getByRole('heading', { level: 2, name: '변경 저장' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument();
    expect(screen.getByText('계속 진행할까요?')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '진행' }));

    await waitFor(() => {
      expect(screen.getByTestId('confirm-result')).toHaveTextContent('true');
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('취소 버튼 클릭 시 Promise가 false를 반환하고 문자열 shorthand 호출을 지원한다', async () => {
    render(
      <ConfirmProvider>
        <ConfirmHarness options="정말 실행하시겠습니까?" />
      </ConfirmProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: '확인 열기' }));

    expect(screen.getByRole('dialog', { name: '확인' })).toBeInTheDocument();
    expect(screen.getByText('정말 실행하시겠습니까?')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '취소' }));

    await waitFor(() => {
      expect(screen.getByTestId('confirm-result')).toHaveTextContent('false');
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('Esc 또는 네이티브 close 이벤트 발생 시 Promise가 false를 반환한다', async () => {
    render(
      <ConfirmProvider>
        <ConfirmHarness options={{ title: '삭제 확인', message: '되돌릴 수 없습니다.' }} />
      </ConfirmProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: '확인 열기' }));

    const dialog = screen.getByRole('dialog', { name: '삭제 확인' });
    act(() => {
      dialog.close();
    });

    await waitFor(() => {
      expect(screen.getByTestId('confirm-result')).toHaveTextContent('false');
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('배경 클릭(closedBy 미지원 좌표 폴백) 시 Promise가 false를 반환한다', async () => {
    const original = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'closedBy');
    if (original) delete HTMLDialogElement.prototype.closedBy;

    try {
      render(
        <ConfirmProvider>
          <ConfirmHarness options={{ title: '배경 클릭 테스트', message: '바깥을 클릭하세요.' }} />
        </ConfirmProvider>
      );

      fireEvent.click(screen.getByRole('button', { name: '확인 열기' }));
      const dialog = screen.getByRole('dialog', { name: '배경 클릭 테스트' });
      vi.spyOn(dialog, 'getBoundingClientRect').mockReturnValue({
        left: 100,
        right: 500,
        top: 100,
        bottom: 400,
        width: 400,
        height: 300,
        x: 100,
        y: 100,
        toJSON: () => ({}),
      });

      fireEvent.pointerDown(dialog, { clientX: 20, clientY: 20 });
      fireEvent.pointerUp(dialog, { clientX: 20, clientY: 20 });

      await waitFor(() => {
        expect(screen.getByTestId('confirm-result')).toHaveTextContent('false');
      });
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    } finally {
      if (original) {
        Object.defineProperty(HTMLDialogElement.prototype, 'closedBy', original);
      }
    }
  });

  it('destructive 옵션이 true이면 파괴적 확인 버튼 스타일을 적용하고 취소 버튼에 autofocus를 부여한다', () => {
    render(
      <ConfirmProvider>
        <ConfirmHarness
          options={{
            title: '항목 삭제',
            message: '선택한 내역을 영구 삭제합니다.',
            confirmLabel: '삭제',
            destructive: true,
          }}
        />
      </ConfirmProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: '확인 열기' }));

    const confirmBtn = screen.getByRole('button', { name: '삭제' });
    const cancelBtn = screen.getByRole('button', { name: '취소' });

    expect(confirmBtn).toHaveClass('bg-rose-600');
    expect(confirmBtn).not.toHaveAttribute('autofocus');
    expect(cancelBtn).toHaveAttribute('autofocus');
  });

  it('열려 있는 상태에서 confirm을 다시 호출하면 이전 Promise를 false로 정리한다', async () => {
    const results = [];
    function MultiHarness() {
      const { confirm } = useConfirm();
      return (
        <div>
          <button type="button" onClick={() => confirm('첫 번째 확인 메시지').then((r) => results.push(`1:${r}`))}>
            첫 번째 열기
          </button>
          <button type="button" onClick={() => confirm('두 번째 확인 메시지').then((r) => results.push(`2:${r}`))}>
            두 번째 열기
          </button>
        </div>
      );
    }

    render(
      <ConfirmProvider>
        <MultiHarness />
      </ConfirmProvider>
    );

    fireEvent.click(screen.getByRole('button', { name: '첫 번째 열기' }));
    expect(screen.getByText('첫 번째 확인 메시지')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '두 번째 열기' }));
    expect(screen.getByText('두 번째 확인 메시지')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '확인' }));

    await waitFor(() => {
      expect(results).toEqual(['1:false', '2:true']);
    });
  });
});
