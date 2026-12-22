import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, act, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { PwaUpdateProvider } from '../contexts/PwaUpdateContext';
import {
  createPwaUpdateController,
  RELOAD_GUARD_STORAGE_KEY,
} from '../services/pwaUpdateController';
import PwaUpdateBanner from './PwaUpdateBanner';

function createControllerStub(initialState = {}) {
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
    ...initialState,
  };
  const listeners = new Set();

  return {
    getState: () => state,
    subscribe: vi.fn((fn) => {
      listeners.add(fn);
      return () => listeners.delete(fn);
    }),
    start: vi.fn(),
    destroy: vi.fn(),
    checkForUpdate: vi.fn(),
    applyUpdate: vi.fn(),
    dismissUpdate: vi.fn(() => {
      state = { ...state, dismissed: true };
      for (const fn of listeners) fn(state);
    }),
    notifyRouteChange: vi.fn(),
    emitState(patch) {
      state = { ...state, ...patch };
      for (const fn of listeners) fn(state);
    },
  };
}

function createIntegrationController({
  currentBuildInfo,
  fetchFn,
  now,
  throttleMs = 30_000,
  pathname = '/',
  registerSW = () => vi.fn().mockResolvedValue(undefined),
  storageMap = new Map(),
  cachesObj,
}) {
  const reloadFn = vi.fn();
  const controller = createPwaUpdateController({
    isDev: false,
    currentBuildInfo,
    now,
    throttleMs,
    registerSW,
    fetchFn,
    windowObj: {
      location: { pathname, reload: reloadFn },
      navigator: { onLine: true },
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      sessionStorage: {
        getItem: vi.fn((k) => storageMap.get(k) ?? null),
        setItem: vi.fn((k, v) => storageMap.set(k, String(v))),
        removeItem: vi.fn((k) => storageMap.delete(k)),
      },
    },
    documentObj: {
      visibilityState: 'visible',
      activeElement: null,
      querySelector: vi.fn(() => null),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    },
    cachesObj,
    getPathname: () => pathname,
  });
  return { controller, reloadFn };
}

function renderBanner(controller) {
  return render(
    <MemoryRouter initialEntries={['/']}>
      <PwaUpdateProvider controller={controller}>
        <PwaUpdateBanner />
      </PwaUpdateProvider>
    </MemoryRouter>,
  );
}

describe('PwaUpdateBanner', () => {
  it('유휴 상태에서는 배너를 표시하지 않고, 작업 중 보류로 update-available 상태가 되면 접근성 속성과 함께 배너를 표시한다', () => {
    const controller = createControllerStub();
    renderBanner(controller);

    expect(screen.queryByRole('status')).not.toBeInTheDocument();

    act(() => {
      controller.emitState({
        status: 'update-available',
        updateAvailable: true,
        deferred: true,
        dismissed: false,
        availableVersion: { version: '1.2.0', buildId: 'b2', builtAt: '2026-12-19T00:00:00Z' },
      });
    });

    const banner = screen.getByRole('status');
    expect(banner).toBeInTheDocument();
    expect(banner).toHaveAttribute('aria-live', 'polite');
    expect(banner).toHaveTextContent('새 버전이 준비되었습니다');
    expect(screen.getByRole('button', { name: '업데이트' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '나중에' })).toBeInTheDocument();
  });

  it('[업데이트] 버튼 클릭 시 수동 적용을 호출하고, 적용 중(applying) 상태에서는 버튼이 비활성화되어 중복 클릭을 방지한다', () => {
    const controller = createControllerStub({
      status: 'update-available',
      updateAvailable: true,
      deferred: true,
      dismissed: false,
      availableVersion: { version: '1.2.0', buildId: 'b2', builtAt: '' },
    });
    renderBanner(controller);

    const updateButton = screen.getByRole('button', { name: '업데이트' });
    act(() => {
      updateButton.click();
    });

    expect(controller.applyUpdate).toHaveBeenCalledTimes(1);
    expect(controller.applyUpdate).toHaveBeenCalledWith({ manual: true });

    act(() => {
      controller.emitState({ status: 'applying' });
    });

    const applyingButton = screen.getByRole('button', { name: '적용 중...' });
    const laterButton = screen.getByRole('button', { name: '나중에' });
    expect(applyingButton).toBeDisabled();
    expect(laterButton).toBeDisabled();

    act(() => {
      applyingButton.click();
    });
    expect(controller.applyUpdate).toHaveBeenCalledTimes(1);
  });

  it('[나중에] 버튼 클릭 시 배너가 닫히고, 새 buildId 감지 시 다시 배너가 표시된다 (컨트롤러 통합)', async () => {
    let remoteBuildId = 'build-2';
    let currentTime = 100_000;
    const updateSwFn = vi.fn().mockResolvedValue(undefined);
    const cacheDeleteFn = vi.fn().mockResolvedValue(true);
    const { controller, reloadFn } = createIntegrationController({
      currentBuildInfo: { version: '1.0.0', buildId: 'build-1', builtAt: '' },
      now: () => currentTime,
      throttleMs: 30_000,
      pathname: '/db/snapshots/new',
      registerSW: () => updateSwFn,
      fetchFn: vi.fn(async () => ({
        ok: true,
        json: async () => ({ version: '1.1.0', buildId: remoteBuildId, builtAt: '' }),
      })),
      cachesObj: {
        keys: vi.fn(async () => ['workbox-precache-v2', 'google-fonts-cache']),
        delete: cacheDeleteFn,
      },
    });

    renderBanner(controller);

    await act(async () => {
      await controller.checkForUpdate({ manual: false, reason: 'focus' });
    });

    expect(screen.getByRole('status')).toBeInTheDocument();

    // [나중에] 클릭 시 배너 닫힘
    act(() => {
      screen.getByRole('button', { name: '나중에' }).click();
    });
    expect(screen.queryByRole('status')).not.toBeInTheDocument();

    // 동일 buildId 재감지 시 닫힘 유지
    currentTime += 60_000;
    await act(async () => {
      await controller.checkForUpdate({ manual: false, reason: 'focus' });
    });
    expect(screen.queryByRole('status')).not.toBeInTheDocument();

    // 새로운 buildId 감지 시 다시 배너 표시
    remoteBuildId = 'build-3';
    currentTime += 60_000;
    await act(async () => {
      await controller.checkForUpdate({ manual: false, reason: 'focus' });
    });
    expect(screen.getByRole('status')).toBeInTheDocument();

    // [업데이트] 클릭 시 SW 활성화, 캐시 정리, reload 실행
    await act(async () => {
      screen.getByRole('button', { name: '업데이트' }).click();
    });

    await waitFor(() => {
      expect(updateSwFn).toHaveBeenCalledWith(true);
      expect(cacheDeleteFn).toHaveBeenCalledWith('workbox-precache-v2');
      expect(reloadFn).toHaveBeenCalledTimes(1);
    });
  });

  it('reloadBlocked 폴백 배너는 안내 문구와 [닫기]/[다시 시도] 버튼을 구분 표시하며, [다시 시도]는 forceClearCaches=true로 호출한다', () => {
    const controller = createControllerStub({
      status: 'update-available',
      updateAvailable: true,
      deferred: true,
      reloadBlocked: true,
      dismissed: false,
      availableVersion: { version: '2.19.0', buildId: 'b2', builtAt: '' },
    });
    renderBanner(controller);

    const banner = screen.getByRole('status');
    expect(banner).toHaveTextContent('업데이트 적용이 지연되었습니다');
    expect(banner).toHaveTextContent('v2.19.0');
    expect(banner).toHaveTextContent('자동 새로고침이 보류되었습니다. 캐시를 정리하고 다시 불러와 주세요.');

    const retryButton = screen.getByRole('button', { name: '다시 시도' });
    const closeButton = screen.getByRole('button', { name: '닫기' });
    expect(retryButton).toBeInTheDocument();
    expect(closeButton).toBeInTheDocument();

    act(() => {
      retryButton.click();
    });
    expect(controller.applyUpdate).toHaveBeenCalledWith({ manual: true, forceClearCaches: true });

    act(() => {
      controller.emitState({ status: 'applying' });
    });
    expect(screen.getByRole('button', { name: '적용 중...' })).toBeDisabled();
    expect(screen.getByRole('button', { name: '닫기' })).toBeDisabled();
    expect(banner).toHaveTextContent('캐시를 정리하고 최신 버전을 불러오고 있습니다...');

    act(() => {
      controller.emitState({ status: 'update-available' });
    });
    act(() => {
      screen.getByRole('button', { name: '닫기' }).click();
    });
    expect(controller.dismissUpdate).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('최신 빌드(buildId 일치)를 확인하면 reloadBlocked 배너가 자동으로 닫힌다 (컨트롤러 통합)', async () => {
    let remoteBuildId = 'build-2';
    const store = new Map([
      [
        RELOAD_GUARD_STORAGE_KEY,
        JSON.stringify({ buildId: 'build-2', fromBuildId: 'build-1', timestamp: 100_000 }),
      ],
    ]);
    const { controller } = createIntegrationController({
      currentBuildInfo: { version: '2.19.0', buildId: 'build-1', builtAt: '' },
      now: () => 120_000,
      storageMap: store,
      fetchFn: vi.fn(async () => ({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: remoteBuildId, builtAt: '' }),
      })),
    });

    renderBanner(controller);

    await act(async () => {
      await controller.checkForUpdate({ manual: false, reason: 'focus' });
    });

    expect(screen.getByRole('status')).toHaveTextContent('업데이트 적용이 지연되었습니다');

    remoteBuildId = 'build-1';
    await act(async () => {
      await controller.checkForUpdate({ manual: true, reason: 'manual' });
    });

    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });
});
