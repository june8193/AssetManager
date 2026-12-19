import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import { MemoryRouter, useNavigate } from 'react-router-dom';
import { PwaUpdateProvider, usePwaUpdate } from './PwaUpdateContext';

function ConsumerStub() {
  const { status, updateAvailable, deferred, checkForUpdate, applyUpdate, dismissUpdate } = usePwaUpdate();
  const navigate = useNavigate();

  return (
    <div>
      <span data-testid="status">{status}</span>
      <span data-testid="available">{String(updateAvailable)}</span>
      <span data-testid="deferred">{String(deferred)}</span>
      <button type="button" onClick={() => checkForUpdate({ manual: true })}>check</button>
      <button type="button" onClick={() => applyUpdate()}>apply</button>
      <button type="button" onClick={() => dismissUpdate()}>dismiss</button>
      <button type="button" onClick={() => navigate('/m/assets')}>go-assets</button>
    </div>
  );
}

describe('PwaUpdateContext', () => {
  it('컨트롤러 상태를 구독하고 라우트 이동 시 notifyRouteChange를 호출하며 언마운트 시 정리한다', () => {
    let state = {
      status: 'idle',
      updateAvailable: false,
      deferred: false,
      dismissed: false,
      reloadBlocked: false,
      source: null,
      currentBuildInfo: { version: '1.0.0', buildId: 'b1', builtAt: '' },
      availableVersion: null,
      lastCheckedAt: null,
      error: null,
    };
    const listeners = new Set();

    const fakeController = {
      getState: () => state,
      subscribe: vi.fn((fn) => {
        listeners.add(fn);
        return () => listeners.delete(fn);
      }),
      start: vi.fn(),
      destroy: vi.fn(),
      checkForUpdate: vi.fn(),
      applyUpdate: vi.fn(),
      dismissUpdate: vi.fn(),
      notifyRouteChange: vi.fn(),
    };

    const { unmount } = render(
      <MemoryRouter initialEntries={['/']}>
        <PwaUpdateProvider controller={fakeController}>
          <ConsumerStub />
        </PwaUpdateProvider>
      </MemoryRouter>,
    );

    expect(fakeController.start).toHaveBeenCalledTimes(1);
    expect(fakeController.notifyRouteChange).not.toHaveBeenCalled();
    expect(screen.getByTestId('status')).toHaveTextContent('idle');

    // 상태 변경 알림 반영
    act(() => {
      state = { ...state, status: 'update-available', updateAvailable: true, deferred: true };
      for (const fn of listeners) fn(state);
    });
    expect(screen.getByTestId('status')).toHaveTextContent('update-available');
    expect(screen.getByTestId('available')).toHaveTextContent('true');
    expect(screen.getByTestId('deferred')).toHaveTextContent('true');

    // 라우트 이동 시 notifyRouteChange 호출
    act(() => {
      screen.getByText('go-assets').click();
    });
    expect(fakeController.notifyRouteChange).toHaveBeenCalledWith('/m/assets');

    // 액션 전달 확인
    screen.getByText('check').click();
    expect(fakeController.checkForUpdate).toHaveBeenCalledWith({ manual: true });
    screen.getByText('apply').click();
    expect(fakeController.applyUpdate).toHaveBeenCalledTimes(1);
    screen.getByText('dismiss').click();
    expect(fakeController.dismissUpdate).toHaveBeenCalledTimes(1);

    unmount();
    expect(fakeController.destroy).toHaveBeenCalledTimes(1);
  });
});
