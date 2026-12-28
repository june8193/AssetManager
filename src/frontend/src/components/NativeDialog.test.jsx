import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import NativeDialog from './NativeDialog';

const DEFAULT_DIALOG_RECT = {
  left: 100,
  right: 500,
  top: 100,
  bottom: 400,
  width: 400,
  height: 300,
  x: 100,
  y: 100,
  toJSON: () => ({}),
};

function mockDialogRect(dialog, rect = DEFAULT_DIALOG_RECT) {
  return vi.spyOn(dialog, 'getBoundingClientRect').mockReturnValue(rect);
}

function withClosedByDescriptor(descriptor, callback) {
  const original = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'closedBy');
  if (descriptor) {
    Object.defineProperty(HTMLDialogElement.prototype, 'closedBy', descriptor);
  } else if (original) {
    delete HTMLDialogElement.prototype.closedBy;
  }

  try {
    callback();
  } finally {
    if (original) {
      Object.defineProperty(HTMLDialogElement.prototype, 'closedBy', original);
    } else if (descriptor) {
      delete HTMLDialogElement.prototype.closedBy;
    }
  }
}

describe('NativeDialog', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('열릴 때 showModal()을 호출하고 중복 role/aria-modal 없이 aria-labelledby를 연결하며 닫힐 때 close()를 호출한다', () => {
    const onClose = vi.fn();
    const { rerender } = render(
      <NativeDialog isOpen={false} onClose={onClose} ariaLabelledBy="dlg-title">
        <h2 id="dlg-title">테스트 모달</h2>
        <button type="button">확인</button>
      </NativeDialog>
    );

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    const showModalSpy = vi.spyOn(HTMLDialogElement.prototype, 'showModal');
    const closeSpy = vi.spyOn(HTMLDialogElement.prototype, 'close');

    rerender(
      <NativeDialog isOpen={true} onClose={onClose} ariaLabelledBy="dlg-title" data-testid="test-dlg">
        <h2 id="dlg-title">테스트 모달</h2>
        <button type="button">확인</button>
      </NativeDialog>
    );

    const dialog = screen.getByRole('dialog', { name: '테스트 모달' });
    expect(dialog.tagName).toBe('DIALOG');
    expect(dialog).toHaveAttribute('open');
    expect(dialog).toHaveAttribute('aria-labelledby', 'dlg-title');
    expect(dialog).not.toHaveAttribute('role');
    expect(dialog).not.toHaveAttribute('aria-modal');
    expect(dialog).toHaveAttribute('closedby', 'any');
    expect(dialog).toHaveAttribute('data-modal-open', 'true');
    expect(showModalSpy).toHaveBeenCalledTimes(1);

    rerender(
      <NativeDialog isOpen={false} onClose={onClose} ariaLabelledBy="dlg-title" data-testid="test-dlg">
        <h2 id="dlg-title">테스트 모달</h2>
        <button type="button">확인</button>
      </NativeDialog>
    );

    expect(closeSpy).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.queryByTestId('test-dlg')).not.toBeInTheDocument();
  });

  it('네이티브 close 이벤트 발생 시 returnValue를 초기화하고 onClose를 1회 호출한다', () => {
    const onClose = vi.fn();
    render(
      <NativeDialog isOpen={true} onClose={onClose} ariaLabel="알림">
        <p>내용</p>
      </NativeDialog>
    );

    const dialog = screen.getByRole('dialog', { name: '알림' });
    dialog.close('stale-value');

    expect(dialog.returnValue).toBe('');
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('빠른 true->false->true 전환 후 지연 도착한 이전 prop close 이벤트는 onClose를 오호출하지 않는다', () => {
    const onClose = vi.fn();
    const deferredCloseEvents = [];

    // HTML 명세의 비동기 close 이벤트 큐잉을 재현합니다.
    vi.spyOn(HTMLDialogElement.prototype, 'close').mockImplementation(function (returnValue) {
      if (returnValue !== undefined) {
        this.returnValue = String(returnValue);
      }
      this.removeAttribute('open');
      deferredCloseEvents.push(() => this.dispatchEvent(new Event('close')));
    });

    const { rerender } = render(
      <NativeDialog isOpen={true} onClose={onClose} ariaLabel="재열림 모달">
        <p>본문</p>
      </NativeDialog>
    );

    rerender(
      <NativeDialog isOpen={false} onClose={onClose} ariaLabel="재열림 모달">
        <p>본문</p>
      </NativeDialog>
    );

    rerender(
      <NativeDialog isOpen={true} onClose={onClose} ariaLabel="재열림 모달">
        <p>본문</p>
      </NativeDialog>
    );

    // 재열림 후 지연 도착한 첫 번째 prop-close 이벤트는 소비되어야 함
    deferredCloseEvents.shift()?.();
    expect(onClose).not.toHaveBeenCalled();

    // 이후 사용자가 직접 닫은 close 이벤트는 정상 전달되어야 함
    const dialog = screen.getByRole('dialog', { name: '재열림 모달' });
    dialog.dispatchEvent(new Event('close'));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('closedBy 미지원 환경에서 바깥 pointerdown+pointerup으로 닫히고 내부 드래그→바깥 pointerup은 닫히지 않는다', () => {
    withClosedByDescriptor(null, () => {
      const onClose = vi.fn();
      render(
        <NativeDialog isOpen={true} onClose={onClose} ariaLabel="폴백 테스트">
          <div>본문 텍스트</div>
        </NativeDialog>
      );

      const dialog = screen.getByRole('dialog', { name: '폴백 테스트' });
      mockDialogRect(dialog);

      // 내부에서 시작해 바깥에서 떼는 드래그(텍스트 선택 등)는 닫히지 않아야 함
      fireEvent.pointerDown(dialog, { clientX: 200, clientY: 200 });
      fireEvent.pointerUp(dialog, { clientX: 50, clientY: 50 });
      expect(onClose).not.toHaveBeenCalled();
      expect(dialog).toHaveAttribute('open');

      // 바깥에서 시작해 내부에서 떼는 경우도 닫히지 않아야 함
      fireEvent.pointerDown(dialog, { clientX: 20, clientY: 20 });
      fireEvent.pointerUp(dialog, { clientX: 250, clientY: 250 });
      expect(onClose).not.toHaveBeenCalled();
      expect(dialog).toHaveAttribute('open');

      // 바깥 클릭(pointerdown+pointerup 모두 바깥) 시 닫혀야 함
      fireEvent.pointerDown(dialog, { clientX: 20, clientY: 20 });
      fireEvent.pointerUp(dialog, { clientX: 20, clientY: 20 });
      expect(onClose).toHaveBeenCalledTimes(1);
      expect(dialog).not.toHaveAttribute('open');
    });
  });

  it('closedBy 지원 환경에서는 수동 pointerdown/pointerup 폴백으로 닫지 않고 네이티브 closedby 속성에 위임한다', () => {
    withClosedByDescriptor(
      {
        configurable: true,
        get() {
          return this.getAttribute('closedby') || '';
        },
        set(v) {
          this.setAttribute('closedby', v);
        },
      },
      () => {
        const onClose = vi.fn();
        render(
          <NativeDialog isOpen={true} onClose={onClose} ariaLabel="네이티브 지원 테스트">
            <div>본문</div>
          </NativeDialog>
        );

        const dialog = screen.getByRole('dialog', { name: '네이티브 지원 테스트' });
        mockDialogRect(dialog);

        fireEvent.pointerDown(dialog, { clientX: 10, clientY: 10 });
        fireEvent.pointerUp(dialog, { clientX: 10, clientY: 10 });

        expect(onClose).not.toHaveBeenCalled();
        expect(dialog).toHaveAttribute('open');
        expect(dialog).toHaveAttribute('closedby', 'any');
      }
    );
  });

  it('closedBy="none"일 때 cancel 이벤트를 차단하고 바깥 클릭 폴백으로도 닫히지 않는다', () => {
    withClosedByDescriptor(null, () => {
      const onClose = vi.fn();
      render(
        <NativeDialog isOpen={true} onClose={onClose} closedBy="none" ariaLabel="진행 중 모달">
          <p>서버 재기동 중...</p>
        </NativeDialog>
      );

      const dialog = screen.getByRole('dialog', { name: '진행 중 모달' });
      mockDialogRect(dialog);
      expect(dialog).toHaveAttribute('closedby', 'none');

      const cancelEvent = new Event('cancel', { cancelable: true });
      dialog.dispatchEvent(cancelEvent);
      expect(cancelEvent.defaultPrevented).toBe(true);
      expect(onClose).not.toHaveBeenCalled();
      expect(dialog).toHaveAttribute('open');

      fireEvent.pointerDown(dialog, { clientX: 10, clientY: 10 });
      fireEvent.pointerUp(dialog, { clientX: 10, clientY: 10 });
      expect(onClose).not.toHaveBeenCalled();
      expect(dialog).toHaveAttribute('open');
    });
  });
});
