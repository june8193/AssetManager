// @vitest-environment node
import { describe, it, expect, vi, beforeEach } from 'vitest';
import {
  createPwaUpdateController,
  RELOAD_GUARD_STORAGE_KEY,
} from './pwaUpdateController';

function createFakeEventTarget() {
  const listeners = new Map();
  return {
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type).add(fn);
    },
    removeEventListener(type, fn) {
      listeners.get(type)?.delete(fn);
    },
    dispatch(type, event = {}) {
      for (const fn of listeners.get(type) || []) {
        fn(event);
      }
    },
    listenerCount(type) {
      return listeners.get(type)?.size || 0;
    },
  };
}

function createFakeStorage() {
  const store = new Map();
  return {
    getItem: vi.fn((key) => (store.has(key) ? store.get(key) : null)),
    setItem: vi.fn((key, value) => {
      store.set(key, String(value));
    }),
    removeItem: vi.fn((key) => {
      store.delete(key);
    }),
    clear: vi.fn(() => {
      store.clear();
    }),
  };
}

function createTestHarness(overrides = {}) {
  let currentTime = overrides.initialTime ?? 1_000_000;
  let currentPath = overrides.initialPath ?? '/';

  const swContainer = Object.assign(createFakeEventTarget(), {
    controller: overrides.initialController ?? { scriptURL: '/sw.js' },
  });

  const windowObj = Object.assign(createFakeEventTarget(), {
    location: {
      pathname: currentPath,
      reload: vi.fn(),
    },
    navigator: {
      onLine: overrides.onLine ?? true,
      serviceWorker: swContainer,
    },
  });

  const documentObj = Object.assign(createFakeEventTarget(), {
    visibilityState: overrides.visibilityState ?? 'visible',
    activeElement: overrides.activeElement ?? null,
    querySelector: vi.fn(() => overrides.openModalElement ?? null),
  });

  const storage = createFakeStorage();
  const logger = {
    info: vi.fn(),
    warn: vi.fn(),
    error: vi.fn(),
    flush: overrides.loggerFlush ?? vi.fn(),
  };

  const swRegistration = {
    update: vi.fn().mockResolvedValue(undefined),
    waiting: overrides.waitingSw ?? null,
  };

  const cachesObj = overrides.cachesObj ?? {
    keys: vi.fn().mockResolvedValue(['workbox-precache-v2', 'google-fonts-stylesheets']),
    delete: vi.fn().mockResolvedValue(true),
  };

  let swCallbacks = {};
  const updateServiceWorker = vi.fn().mockResolvedValue(undefined);
  const registerSW = vi.fn((opts = {}) => {
    swCallbacks = opts;
    opts.onRegisteredSW?.('/sw.js', swRegistration);
    return updateServiceWorker;
  });

  const fetchFn = overrides.fetchFn ?? vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      version: '1.0.0',
      buildId: 'build-1',
      builtAt: '2026-12-19T12:00:00.000Z',
    }),
  });

  const controller = createPwaUpdateController({
    isDev: overrides.isDev ?? false,
    currentBuildInfo: overrides.currentBuildInfo ?? {
      version: '1.0.0',
      buildId: 'build-1',
      builtAt: '2026-12-19T12:00:00.000Z',
    },
    registerSW,
    fetchFn,
    windowObj,
    documentObj,
    storage,
    cachesObj,
    logger,
    now: () => currentTime,
    throttleMs: overrides.throttleMs ?? 45_000,
    reloadGuardWindowMs: overrides.reloadGuardWindowMs ?? 30_000,
    reloadGuardTtlMs: overrides.reloadGuardTtlMs ?? 5 * 60_000,
    swActivationTimeoutMs: overrides.swActivationTimeoutMs ?? 2_000,
    getPathname: () => currentPath,
  });

  return {
    controller,
    windowObj,
    documentObj,
    swContainer,
    swRegistration,
    storage,
    cachesObj,
    logger,
    registerSW,
    updateServiceWorker,
    fetchFn,
    getSwCallbacks: () => swCallbacks,
    advanceTime: (ms) => {
      currentTime += ms;
    },
    setPath: (path) => {
      currentPath = path;
      windowObj.location.pathname = path;
    },
  };
}

describe('pwaUpdateController — 이벤트 기반 업데이트 감지 및 쓰로틀', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('visibilitychange(visible), window.focus, online, 라우트 이동 이벤트에서만 업데이트를 확인하고 쓰로틀(45초)을 적용한다', async () => {
    const setIntervalSpy = vi.spyOn(globalThis, 'setInterval');
    const h = createTestHarness({ throttleMs: 45_000 });

    h.controller.start();
    expect(setIntervalSpy).not.toHaveBeenCalled();
    expect(h.fetchFn).not.toHaveBeenCalled();

    // 1. visibilitychange -> hidden 은 무시
    h.documentObj.visibilityState = 'hidden';
    h.documentObj.dispatch('visibilitychange');
    expect(h.fetchFn).not.toHaveBeenCalled();

    // 2. visibilitychange -> visible 은 확인 수행
    h.documentObj.visibilityState = 'visible';
    h.documentObj.dispatch('visibilitychange');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(h.fetchFn).toHaveBeenCalledTimes(1);
    expect(h.swRegistration.update).toHaveBeenCalledTimes(1);

    // 3. 10초 후 window.focus, online, 라우트 이동은 쓰로틀로 차단됨
    h.advanceTime(10_000);
    h.windowObj.dispatch('focus');
    h.windowObj.dispatch('online');
    h.controller.notifyRouteChange('/m/assets');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(h.fetchFn).toHaveBeenCalledTimes(1);

    // 4. 수동 확인은 쓰로틀을 우회함
    await h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    expect(h.fetchFn).toHaveBeenCalledTimes(2);

    // 5. 45초 경과 후 window.focus -> 확인 수행
    h.advanceTime(45_000);
    h.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(h.fetchFn).toHaveBeenCalledTimes(3);

    // 6. 45초 경과 후 online -> 확인 수행
    h.advanceTime(45_000);
    h.windowObj.dispatch('online');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(h.fetchFn).toHaveBeenCalledTimes(4);

    // 7. 45초 경과 후 라우트 이동 -> 확인 수행
    h.advanceTime(45_000);
    h.controller.notifyRouteChange('/m/ratios');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(h.fetchFn).toHaveBeenCalledTimes(5);

    h.controller.destroy();
  });
});

describe('pwaUpdateController — 이중 감지 및 안전 상태 자동 리로드', () => {
  it('시맨틱 버전이 동일해도 version.json의 buildId가 다르면 update-available로 전이하고 안전 상태에서 자동 리로드한다', async () => {
    const h = createTestHarness({
      currentBuildInfo: {
        version: '1.2.3',
        buildId: 'build-old',
        builtAt: '2026-12-19T10:00:00.000Z',
      },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          version: '1.2.3',
          buildId: 'build-new',
          builtAt: '2026-12-19T12:00:00.000Z',
        }),
      }),
    });

    h.controller.start();
    h.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));

    const state = h.controller.getState();
    expect(state.status).toBe('applying');
    expect(state.updateAvailable).toBe(true);
    expect(state.source).toBe('version');
    expect(state.availableVersion).toEqual({
      version: '1.2.3',
      buildId: 'build-new',
      builtAt: '2026-12-19T12:00:00.000Z',
    });

    expect(h.updateServiceWorker).toHaveBeenCalledWith(true);
    expect(h.windowObj.location.reload).toHaveBeenCalledTimes(1);
    expect(h.storage.setItem).toHaveBeenCalledWith(
      'assetmanager_pwa_reload_guard',
      expect.stringContaining('build-new'),
    );
    expect(h.logger.info).toHaveBeenCalledWith(
      'pwa_update',
      'update_detected',
      expect.stringContaining('build-new'),
    );
    expect(h.logger.info).toHaveBeenCalledWith(
      'pwa_update',
      'auto_reload_triggered',
      expect.stringContaining('build-new'),
    );

    h.controller.destroy();
  });

  it('SW onNeedRefresh 또는 controllerchange 발생 시 version.json 교차 검증 후 안전 상태에서 리로드한다', async () => {
    // 1. onNeedRefresh + version.json 새 buildId 확인 -> source='both'
    const h = createTestHarness({
      currentBuildInfo: { version: '1.0.0', buildId: 'build-old', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '1.1.0', buildId: 'build-new', builtAt: '' }),
      }),
    });
    h.controller.start();

    h.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(h.controller.getState().updateAvailable).toBe(true);
    expect(h.controller.getState().source).toBe('both');
    expect(h.controller.getState().availableVersion).toEqual({
      version: '1.1.0',
      buildId: 'build-new',
      builtAt: '',
    });
    expect(h.updateServiceWorker).toHaveBeenCalledWith(true);
    expect(h.windowObj.location.reload).toHaveBeenCalledTimes(1);
    h.controller.destroy();

    // 2. onNeedRefresh + version.json 조회 실패 -> 보수적 폴백(source='sw') 유지
    const hOffline = createTestHarness({
      fetchFn: vi.fn().mockRejectedValue(new Error('Offline')),
    });
    hOffline.controller.start();

    hOffline.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(hOffline.controller.getState().updateAvailable).toBe(true);
    expect(hOffline.controller.getState().source).toBe('sw');
    expect(hOffline.updateServiceWorker).toHaveBeenCalledWith(true);
    expect(hOffline.windowObj.location.reload).toHaveBeenCalledTimes(1);
    hOffline.controller.destroy();

    // 3. controllerchange + version.json 새 buildId 확인 -> 업데이트 인정 및 리로드
    const h2 = createTestHarness({
      initialController: { scriptURL: '/sw.js' },
      currentBuildInfo: { version: '1.0.0', buildId: 'build-old', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '1.2.0', buildId: 'build-new-2', builtAt: '' }),
      }),
    });
    h2.controller.start();
    h2.swContainer.dispatch('controllerchange');
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(h2.controller.getState().updateAvailable).toBe(true);
    expect(h2.controller.getState().source).toBe('both');
    expect(h2.windowObj.location.reload).toHaveBeenCalledTimes(1);
    h2.controller.destroy();
  });

  it('이미 최신 빌드(buildId 일치)에서 onNeedRefresh 발생 시 팝업·리로드 없이 조용히 SW만 동기화한다', async () => {
    const h = createTestHarness({
      currentBuildInfo: { version: '2.19.0', buildId: 'build-current', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: 'build-current', builtAt: '' }),
      }),
    });

    h.controller.start();
    h.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 10));

    const state = h.controller.getState();
    expect(state.status).toBe('up-to-date');
    expect(state.updateAvailable).toBe(false);
    expect(state.reloadBlocked).toBe(false);
    expect(h.updateServiceWorker).toHaveBeenCalledWith(false);
    expect(h.windowObj.location.reload).not.toHaveBeenCalled();
    expect(h.logger.info).toHaveBeenCalledWith(
      'pwa_update',
      'silent_sw_sync',
      'buildId=build-current',
    );

    // 직후 controllerchange가 발생해도 팝업/리로드 없이 유지
    h.swContainer.dispatch('controllerchange');
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(h.controller.getState().updateAvailable).toBe(false);
    expect(h.windowObj.location.reload).not.toHaveBeenCalled();

    h.controller.destroy();
  });

  it('이미 최신 빌드이거나 version.json 조회 실패 시 controllerchange 단독 오탐을 차단한다', async () => {
    const hSame = createTestHarness({
      currentBuildInfo: { version: '2.19.0', buildId: 'build-current', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: 'build-current', builtAt: '' }),
      }),
    });
    hSame.controller.start();
    hSame.swContainer.dispatch('controllerchange');
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(hSame.controller.getState().status).toBe('up-to-date');
    expect(hSame.controller.getState().updateAvailable).toBe(false);
    expect(hSame.windowObj.location.reload).not.toHaveBeenCalled();
    hSame.controller.destroy();

    const hErr = createTestHarness({
      fetchFn: vi.fn().mockRejectedValue(new Error('502 Bad Gateway')),
    });
    hErr.controller.start();
    hErr.swContainer.dispatch('controllerchange');
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(hErr.controller.getState().updateAvailable).toBe(false);
    expect(hErr.windowObj.location.reload).not.toHaveBeenCalled();
    hErr.controller.destroy();
  });

  it('checkForUpdate가 최신 빌드를 확인하면 이전 swUpdateDetected 및 reloadBlocked 상태를 자동 해제하고 대기 SW를 동기화한다', async () => {
    let shouldFail = true;
    const waitingSw = { postMessage: vi.fn() };
    const h = createTestHarness({
      initialTime: 1_000_000,
      waitingSw,
      swActivationTimeoutMs: 20,
      currentBuildInfo: { version: '2.19.0', buildId: 'build-current', builtAt: '' },
      fetchFn: vi.fn().mockImplementation(async () => {
        if (shouldFail) {
          throw new Error('Network unavailable');
        }
        return {
          ok: true,
          json: async () => ({ version: '2.19.0', buildId: 'build-current', builtAt: '' }),
        };
      }),
    });

    // 리로드 가드로 인해 reloadBlocked 상태가 되도록 선행 시드
    h.storage.setItem(
      RELOAD_GUARD_STORAGE_KEY,
      JSON.stringify({ buildId: 'sw-update', fromBuildId: 'build-current', timestamp: 990_000 }),
    );

    h.controller.start();
    h.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(h.controller.getState().updateAvailable).toBe(true);
    expect(h.controller.getState().reloadBlocked).toBe(true);

    // 온라인 복구 후 최신 빌드 확인 -> 상태 자동 해제 + 대기 SW 조용한 동기화
    shouldFail = false;
    await h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    await new Promise((resolve) => setTimeout(resolve, 35));

    const state = h.controller.getState();
    expect(state.status).toBe('up-to-date');
    expect(state.updateAvailable).toBe(false);
    expect(state.reloadBlocked).toBe(false);
    expect(state.source).toBeNull();
    expect(state.availableVersion).toBeNull();
    expect(h.updateServiceWorker).toHaveBeenCalledWith(false);
    expect(h.windowObj.location.reload).not.toHaveBeenCalled();

    h.controller.destroy();
  });

  it('applyUpdate는 waiting SW가 있으면 controllerchange를 대기 후 리로드하며, 타임아웃 시 캐시 정리 폴백을 수행한다', async () => {
    // 1. controllerchange 정상 수신 -> 프리캐시를 지우지 않고 대기 후 리로드
    const waitingSw = { postMessage: vi.fn() };
    const h = createTestHarness({
      waitingSw,
      swActivationTimeoutMs: 500,
    });
    h.controller.start();

    const applyPromise = h.controller.applyUpdate({ manual: true });
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(h.updateServiceWorker).toHaveBeenCalledWith(true);
    expect(h.windowObj.location.reload).not.toHaveBeenCalled();

    h.swContainer.dispatch('controllerchange');
    await applyPromise;

    expect(h.cachesObj.delete).not.toHaveBeenCalled();
    expect(h.windowObj.location.reload).toHaveBeenCalledTimes(1);
    expect(h.logger.flush).toHaveBeenCalledWith({ keepalive: true });
    h.controller.destroy();

    // 2. controllerchange 타임아웃 -> 캐시 정리 폴백 후 리로드
    const hTimeout = createTestHarness({
      waitingSw: { postMessage: vi.fn() },
      swActivationTimeoutMs: 25,
    });
    hTimeout.controller.start();
    await hTimeout.controller.applyUpdate({ manual: true });

    expect(hTimeout.cachesObj.delete).toHaveBeenCalledWith('workbox-precache-v2');
    expect(hTimeout.cachesObj.delete).not.toHaveBeenCalledWith('google-fonts-stylesheets');
    expect(hTimeout.windowObj.location.reload).toHaveBeenCalledTimes(1);
    hTimeout.controller.destroy();

    // 3. forceClearCaches=true -> 가드 삭제, 캐시 정리, keepalive flush, 리로드
    const hForce = createTestHarness({
      waitingSw: { postMessage: vi.fn() },
      swActivationTimeoutMs: 20,
    });
    hForce.storage.setItem(
      RELOAD_GUARD_STORAGE_KEY,
      JSON.stringify({ buildId: 'build-2', fromBuildId: 'build-1', timestamp: 999_000 }),
    );
    hForce.controller.start();
    await hForce.controller.applyUpdate({ manual: true, forceClearCaches: true });

    expect(hForce.storage.removeItem).toHaveBeenCalledWith(RELOAD_GUARD_STORAGE_KEY);
    expect(hForce.cachesObj.delete).toHaveBeenCalledWith('workbox-precache-v2');
    expect(hForce.logger.flush).toHaveBeenCalledWith({ keepalive: true });
    expect(hForce.windowObj.location.reload).toHaveBeenCalledTimes(1);
    expect(hForce.logger.info).toHaveBeenCalledWith(
      'pwa_update',
      'manual_update_applied',
      expect.stringContaining('forceClearCaches=true'),
    );
    hForce.controller.destroy();

    // 4. updateServiceWorkerFn throw 시 대기 리스너·타이머 누수 없이 즉시 정리됨
    const hThrow = createTestHarness({
      waitingSw: { postMessage: vi.fn() },
      swActivationTimeoutMs: 5_000,
    });
    hThrow.updateServiceWorker.mockRejectedValueOnce(new Error('SW message failed'));
    hThrow.controller.start();
    const beforeListeners = hThrow.swContainer.listenerCount('controllerchange');

    await hThrow.controller.applyUpdate({ manual: true });

    expect(hThrow.swContainer.listenerCount('controllerchange')).toBe(beforeListeners);
    expect(hThrow.cachesObj.delete).toHaveBeenCalledWith('workbox-precache-v2');
    expect(hThrow.logger.error).toHaveBeenCalledWith(
      'pwa_update',
      '서비스 워커 업데이트 적용 실패',
      expect.any(Error),
    );
    expect(hThrow.windowObj.location.reload).toHaveBeenCalledTimes(1);
    hThrow.controller.destroy();
  });

  it('가드 차단된 build-2는 작업 중 보류 시 reloadBlocked를 유지하고, 새 build-3가 보류되면 false로 초기화된다', async () => {
    let remoteBuildId = 'build-2';
    const h = createTestHarness({
      initialTime: 1_120_000,
      currentBuildInfo: { version: '2.18.0', buildId: 'build-1', builtAt: '' },
      fetchFn: vi.fn().mockImplementation(async () => ({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: remoteBuildId, builtAt: '' }),
      })),
    });
    h.storage.setItem(
      RELOAD_GUARD_STORAGE_KEY,
      JSON.stringify({ buildId: 'build-2', fromBuildId: 'build-1', timestamp: 1_000_000 }),
    );
    h.controller.start();

    await h.controller.checkForUpdate({ manual: false, reason: 'focus' });
    expect(h.controller.getState().reloadBlocked).toBe(true);

    // 동일 build-2가 입력 요소 포커스(busy) 상태에서 재확인되어도 reloadBlocked 유지
    h.documentObj.activeElement = { tagName: 'INPUT' };
    h.advanceTime(45_000);
    await h.controller.checkForUpdate({ manual: false, reason: 'focus' });
    expect(h.controller.getState().availableVersion.buildId).toBe('build-2');
    expect(h.controller.getState().deferred).toBe(true);
    expect(h.controller.getState().reloadBlocked).toBe(true);

    // 새 build-3 감지 + 입력 요소 포커스로 작업 중 보류 -> reloadBlocked 초기화
    remoteBuildId = 'build-3';
    h.advanceTime(45_000);
    await h.controller.checkForUpdate({ manual: false, reason: 'focus' });

    expect(h.controller.getState().availableVersion.buildId).toBe('build-3');
    expect(h.controller.getState().deferred).toBe(true);
    expect(h.controller.getState().reloadBlocked).toBe(false);
    h.controller.destroy();
  });

  it('handleSwNeedRefresh의 지연된 실패 응답은 checkForUpdate의 최신 빌드 확인 결과를 덮어쓰지 않는다', async () => {
    let rejectSwFetch;
    const fetchFn = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise((_, reject) => {
            rejectSwFetch = reject;
          }),
      )
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: 'build-current', builtAt: '' }),
      });

    const h = createTestHarness({
      currentBuildInfo: { version: '2.19.0', buildId: 'build-current', builtAt: '' },
      fetchFn,
    });
    h.controller.start();

    // 1. onNeedRefresh 시작 (응답 지연)
    h.getSwCallbacks().onNeedRefresh?.();
    // 2. 그 사이 checkForUpdate가 최신 빌드 확인 완료
    await h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    expect(h.controller.getState().status).toBe('up-to-date');

    // 3. 지연된 onNeedRefresh 요청이 뒤늦게 실패해도 최신 상태를 덮어쓰지 않아야 함
    rejectSwFetch(new Error('Stale network failure'));
    await new Promise((resolve) => setTimeout(resolve, 15));

    expect(h.controller.getState().status).toBe('up-to-date');
    expect(h.controller.getState().updateAvailable).toBe(false);
    expect(h.windowObj.location.reload).not.toHaveBeenCalled();
    h.controller.destroy();
  });

  it('checkForUpdate의 지연된 same 응답은 먼저 완료된 onNeedRefresh mismatch 상태를 덮어쓰지 않는다', async () => {
    let resolveStaleCheck;
    const fetchFn = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveStaleCheck = resolve;
          }),
      )
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: 'build-new', builtAt: '' }),
      });

    const h = createTestHarness({
      currentBuildInfo: { version: '2.18.0', buildId: 'build-old', builtAt: '' },
      activeElement: { tagName: 'INPUT' },
      fetchFn,
    });
    h.controller.start();

    // 1. checkForUpdate 시작 (응답 지연)
    const staleCheckPromise = h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    // 2. 그 사이 onNeedRefresh가 먼저 새 빌드(build-new) 감지 완료
    h.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 15));
    expect(h.controller.getState().updateAvailable).toBe(true);
    expect(h.controller.getState().availableVersion.buildId).toBe('build-new');

    // 3. 지연된 checkForUpdate가 구 buildId('build-old') same 응답을 반환해도 덮어쓰지 않아야 함
    resolveStaleCheck({
      ok: true,
      json: async () => ({ version: '2.18.0', buildId: 'build-old', builtAt: '' }),
    });
    await staleCheckPromise;

    expect(h.controller.getState().updateAvailable).toBe(true);
    expect(h.controller.getState().availableVersion.buildId).toBe('build-new');
    h.controller.destroy();
  });

  it('checkForUpdate의 지연된 실패는 먼저 갱신된 onNeedRefresh 상태와 배너를 덮어쓰지 않는다', async () => {
    let rejectStaleCheck;
    const fetchFn = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise((_, reject) => {
            rejectStaleCheck = reject;
          }),
      )
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: 'build-new', builtAt: '' }),
      });

    const h = createTestHarness({
      currentBuildInfo: { version: '2.18.0', buildId: 'build-old', builtAt: '' },
      activeElement: { tagName: 'INPUT' },
      fetchFn,
    });
    h.controller.start();

    // 1. manual checkForUpdate 시작 (응답 지연)
    const staleCheckPromise = h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    // 2. 그 사이 onNeedRefresh가 먼저 새 빌드(build-new) 감지 완료 (stateEpoch 증가)
    h.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 15));
    expect(h.controller.getState().status).toBe('update-available');
    expect(h.controller.getState().updateAvailable).toBe(true);

    // 3. 지연된 checkForUpdate가 실패해도 status/error를 덮어쓰지 않아야 함
    rejectStaleCheck(new Error('Stale network failure'));
    await staleCheckPromise;

    expect(h.controller.getState().status).toBe('update-available');
    expect(h.controller.getState().updateAvailable).toBe(true);
    expect(h.controller.getState().error).toBeNull();
    h.controller.destroy();
  });

  it('checkForUpdate가 same 확인 후 getRegistration 대기 중 새 빌드가 감지되면 조용한 SW 동기화를 실행하지 않는다', async () => {
    let resolveGetRegistration;
    const waitingSw = { postMessage: vi.fn() };
    const fetchFn = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ version: '2.18.0', buildId: 'build-old', builtAt: '' }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: 'build-new', builtAt: '' }),
      });

    const h = createTestHarness({
      currentBuildInfo: { version: '2.18.0', buildId: 'build-old', builtAt: '' },
      activeElement: { tagName: 'INPUT' },
      fetchFn,
    });
    h.swContainer.getRegistration = vi.fn(
      () =>
        new Promise((resolve) => {
          resolveGetRegistration = resolve;
        }),
    );
    h.controller.start();

    const checkPromise = h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    await new Promise((resolve) => setTimeout(resolve, 10));

    // getRegistration 대기 중 새 빌드 onNeedRefresh 완료 -> stateEpoch 증가
    h.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 15));
    expect(h.controller.getState().updateAvailable).toBe(true);
    expect(h.controller.getState().availableVersion.buildId).toBe('build-new');

    // 이제 getRegistration이 waiting SW를 반환해도 리로드 없는 조용한 동기화를 하면 안 됨
    resolveGetRegistration({ waiting: waitingSw });
    await checkPromise;
    await new Promise((resolve) => setTimeout(resolve, 15));

    expect(h.updateServiceWorker).not.toHaveBeenCalled();
    expect(waitingSw.postMessage).not.toHaveBeenCalled();
    expect(h.logger.info).not.toHaveBeenCalledWith(
      'pwa_update',
      'silent_sw_sync',
      expect.anything(),
    );
    h.controller.destroy();
  });

  it('동시 요청 중 checkForUpdate(same)가 먼저 끝나도 뒤이어 도착한 onNeedRefresh(mismatch)는 폐기되지 않는다', async () => {
    let resolveCheckFetch;
    let resolveSwFetch;
    const fetchFn = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveCheckFetch = resolve;
          }),
      )
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveSwFetch = resolve;
          }),
      );

    const h = createTestHarness({
      currentBuildInfo: { version: '2.18.0', buildId: 'build-old', builtAt: '' },
      activeElement: { tagName: 'INPUT' },
      fetchFn,
    });
    h.controller.start();

    const checkPromise = h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    h.getSwCallbacks().onNeedRefresh?.();

    // t0 checkForUpdate가 먼저 same으로 완료되어 stateEpoch를 증가시킴
    resolveCheckFetch({
      ok: true,
      json: async () => ({ version: '2.18.0', buildId: 'build-old', builtAt: '' }),
    });
    await checkPromise;
    expect(h.controller.getState().status).toBe('up-to-date');

    // t1 onNeedRefresh가 뒤늦게 실제 mismatch를 반환해도 반영되어야 함
    resolveSwFetch({
      ok: true,
      json: async () => ({ version: '2.19.0', buildId: 'build-new', builtAt: '' }),
    });
    await new Promise((resolve) => setTimeout(resolve, 15));

    expect(h.controller.getState().updateAvailable).toBe(true);
    expect(h.controller.getState().availableVersion.buildId).toBe('build-new');
    h.controller.destroy();
  });

  it('performSilentSwSync 완료 후 applyUpdate는 새 SW 프리캐시를 지우지 않고, destroy()는 진행 중인 리로드를 취소한다', async () => {
    // 1. silent sync 진행 중 applyUpdate 진입 -> controllerchange 완료 후 프리캐시 보존 + 리로드
    const hSync = createTestHarness({
      waitingSw: { postMessage: vi.fn() },
      swActivationTimeoutMs: 500,
      currentBuildInfo: { version: '2.19.0', buildId: 'build-current', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: 'build-current', builtAt: '' }),
      }),
    });
    hSync.controller.start();
    hSync.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 10));

    const applyDuringSync = hSync.controller.applyUpdate({ manual: true });
    await new Promise((resolve) => setTimeout(resolve, 10));
    hSync.swContainer.dispatch('controllerchange');
    await applyDuringSync;

    expect(hSync.cachesObj.delete).not.toHaveBeenCalled();
    expect(hSync.windowObj.location.reload).toHaveBeenCalledTimes(1);
    hSync.controller.destroy();

    // 2. destroy()가 applyUpdate 대기 중 호출되면 캐시 정리 및 reload 미호출
    const hDestroy = createTestHarness({
      waitingSw: { postMessage: vi.fn() },
      swActivationTimeoutMs: 500,
    });
    hDestroy.controller.start();
    const pendingApply = hDestroy.controller.applyUpdate({ manual: true });
    await new Promise((resolve) => setTimeout(resolve, 10));

    hDestroy.controller.destroy();
    await pendingApply;

    expect(hDestroy.cachesObj.delete).not.toHaveBeenCalled();
    expect(hDestroy.windowObj.location.reload).not.toHaveBeenCalled();
  });
});

describe('pwaUpdateController — 작업 중 보류 및 무한 리로드 방지 가드', () => {
  it('입력 요소 포커스(input/textarea/select/contenteditable) 시 자동 리로드를 보류하고 update-available/deferred 상태를 유지한다', async () => {
    for (const activeElement of [
      { tagName: 'INPUT' },
      { tagName: 'TEXTAREA' },
      { tagName: 'SELECT' },
      { tagName: 'DIV', isContentEditable: true },
    ]) {
      const h = createTestHarness({
        activeElement,
        currentBuildInfo: { version: '1.0.0', buildId: 'build-1', builtAt: '' },
        fetchFn: vi.fn().mockResolvedValue({
          ok: true,
          json: async () => ({ version: '1.0.0', buildId: 'build-2', builtAt: '' }),
        }),
      });

      h.controller.start();
      h.windowObj.dispatch('focus');
      await new Promise((resolve) => setTimeout(resolve, 0));

      const state = h.controller.getState();
      expect(state.status).toBe('update-available');
      expect(state.updateAvailable).toBe(true);
      expect(state.deferred).toBe(true);
      expect(h.windowObj.location.reload).not.toHaveBeenCalled();
      expect(h.logger.info).toHaveBeenCalledWith(
        'pwa_update',
        'auto_reload_deferred',
        expect.stringContaining('input_focused'),
      );

      h.controller.destroy();
    }
  });

  it('모달 열림(role="dialog") 또는 핵심 편집 경로(/db/snapshots/new) 체류 시 자동 리로드를 보류한다', async () => {
    const hModal = createTestHarness({
      openModalElement: { role: 'dialog' },
      currentBuildInfo: { version: '1.0.0', buildId: 'build-1', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '1.0.0', buildId: 'build-2', builtAt: '' }),
      }),
    });

    hModal.controller.start();
    hModal.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(hModal.controller.getState().status).toBe('update-available');
    expect(hModal.controller.getState().deferred).toBe(true);
    expect(hModal.windowObj.location.reload).not.toHaveBeenCalled();
    expect(hModal.logger.info).toHaveBeenCalledWith(
      'pwa_update',
      'auto_reload_deferred',
      expect.stringContaining('modal_open'),
    );
    hModal.controller.destroy();

    const hWizard = createTestHarness({
      initialPath: '/db/snapshots/new',
      currentBuildInfo: { version: '1.0.0', buildId: 'build-1', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '1.0.0', buildId: 'build-2', builtAt: '' }),
      }),
    });

    hWizard.controller.start();
    hWizard.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(hWizard.controller.getState().status).toBe('update-available');
    expect(hWizard.controller.getState().deferred).toBe(true);
    expect(hWizard.windowObj.location.reload).not.toHaveBeenCalled();
    expect(hWizard.logger.info).toHaveBeenCalledWith(
      'pwa_update',
      'auto_reload_deferred',
      expect.stringContaining('critical_route'),
    );
    hWizard.controller.destroy();
  });

  it('sessionStorage에 동일 buildId 또는 짧은 임계 시간(30초) 내 리로드 이력이 있으면 자동 리로드를 차단하고 배너 안내로 폴백한다', async () => {
    // 1. 동일 buildId 재시도 차단 (5분 TTL 이내)
    const hSameBuild = createTestHarness({
      initialTime: 1_120_000,
      currentBuildInfo: { version: '1.0.0', buildId: 'build-1', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '1.0.0', buildId: 'build-2', builtAt: '' }),
      }),
    });
    hSameBuild.storage.setItem(
      RELOAD_GUARD_STORAGE_KEY,
      JSON.stringify({ buildId: 'build-2', fromBuildId: 'build-1', timestamp: 1_000_000 }),
    );

    hSameBuild.controller.start();
    hSameBuild.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(hSameBuild.windowObj.location.reload).not.toHaveBeenCalled();
    expect(hSameBuild.controller.getState().status).toBe('update-available');
    expect(hSameBuild.controller.getState().reloadBlocked).toBe(true);
    expect(hSameBuild.controller.getState().deferred).toBe(true);
    expect(hSameBuild.logger.warn).toHaveBeenCalledWith(
      'pwa_update',
      'reload_guard_blocked',
      expect.stringContaining('build-2'),
    );
    hSameBuild.controller.destroy();

    // 2. 다른 buildId라도 직전 리로드 후 30초 이내면 차단
    const hTooSoon = createTestHarness({
      initialTime: 1_015_000,
      reloadGuardWindowMs: 30_000,
      currentBuildInfo: { version: '1.0.0', buildId: 'build-1', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '1.0.0', buildId: 'build-3', builtAt: '' }),
      }),
    });
    hTooSoon.storage.setItem(
      RELOAD_GUARD_STORAGE_KEY,
      JSON.stringify({ buildId: 'build-2', fromBuildId: 'build-1', timestamp: 1_000_000 }),
    );

    hTooSoon.controller.start();
    hTooSoon.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(hTooSoon.windowObj.location.reload).not.toHaveBeenCalled();
    expect(hTooSoon.controller.getState().reloadBlocked).toBe(true);
    hTooSoon.controller.destroy();
  });

  it('리로드 가드는 새 빌드 전환 확인 시 부팅 직후 즉시 삭제되고, 실패 유지 시 5분 TTL 경과 후 만료되어 재시도를 허용한다', async () => {
    // 1. target buildId 도달 -> 즉시 삭제
    const hTarget = createTestHarness({
      initialTime: 1_005_000,
      currentBuildInfo: { version: '2.19.0', buildId: 'build-2', builtAt: '' },
    });
    hTarget.storage.setItem(
      RELOAD_GUARD_STORAGE_KEY,
      JSON.stringify({ buildId: 'build-2', fromBuildId: 'build-1', timestamp: 1_000_000 }),
    );
    hTarget.controller.start();
    expect(hTarget.storage.removeItem).toHaveBeenCalledWith(RELOAD_GUARD_STORAGE_KEY);
    hTarget.controller.destroy();

    // 2. fromBuildId와 다른 새 빌드로 부팅 -> 'sw-update' 키였더라도 즉시 삭제
    const hFromDiff = createTestHarness({
      initialTime: 1_005_000,
      currentBuildInfo: { version: '2.19.0', buildId: 'build-2', builtAt: '' },
    });
    hFromDiff.storage.setItem(
      RELOAD_GUARD_STORAGE_KEY,
      JSON.stringify({ buildId: 'sw-update', fromBuildId: 'build-1', timestamp: 1_000_000 }),
    );
    hFromDiff.controller.start();
    expect(hFromDiff.storage.removeItem).toHaveBeenCalledWith(RELOAD_GUARD_STORAGE_KEY);
    hFromDiff.controller.destroy();

    // 3. 동일 빌드(실패 유지) 상태에서 5분 TTL 경과 -> 가드 만료·삭제 후 자동 리로드 재시도 허용
    const hExpired = createTestHarness({
      initialTime: 1_300_000, // timestamp 1_000_000 + 300_000ms
      reloadGuardTtlMs: 300_000,
      currentBuildInfo: { version: '2.18.0', buildId: 'build-1', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '2.19.0', buildId: 'build-2', builtAt: '' }),
      }),
    });
    hExpired.storage.setItem(
      RELOAD_GUARD_STORAGE_KEY,
      JSON.stringify({ buildId: 'build-2', fromBuildId: 'build-1', timestamp: 1_000_000 }),
    );
    hExpired.controller.start();
    expect(hExpired.storage.removeItem).toHaveBeenCalledWith(RELOAD_GUARD_STORAGE_KEY);
    hExpired.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 10));

    expect(hExpired.windowObj.location.reload).toHaveBeenCalledTimes(1);
    expect(hExpired.storage.setItem).toHaveBeenLastCalledWith(
      RELOAD_GUARD_STORAGE_KEY,
      expect.stringContaining('"fromBuildId":"build-1"'),
    );
    hExpired.controller.destroy();
  });
});

describe('pwaUpdateController — 개발 환경(HMR), 오프라인·오류 처리 및 수동 제어', () => {
  it('개발 서버(isDev=true) 환경에서는 SW 등록, version.json 요청 및 자동 리로드가 동작하지 않는다', async () => {
    const h = createTestHarness({ isDev: true });
    h.controller.start();
    h.windowObj.dispatch('focus');
    await h.controller.checkForUpdate({ manual: true });

    expect(h.registerSW).not.toHaveBeenCalled();
    expect(h.fetchFn).not.toHaveBeenCalled();
    expect(h.windowObj.location.reload).not.toHaveBeenCalled();
    h.controller.destroy();
  });

  it('오프라인 상태이거나 네트워크 오류 시 자동 확인은 조용히 실패하고 로그만 남기며, 수동 확인에서는 error 상태를 노출한다', async () => {
    const h = createTestHarness({
      fetchFn: vi.fn().mockRejectedValue(new Error('Network down')),
    });

    h.controller.start();
    h.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(h.controller.getState().status).toBe('idle');
    expect(h.controller.getState().error).toBeNull();
    expect(h.logger.error).toHaveBeenCalledWith(
      'pwa_update',
      expect.stringContaining('업데이트 확인 실패'),
      expect.any(Error),
    );

    // 수동 확인 시에는 error 상태와 메시지 노출
    await h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    expect(h.controller.getState().status).toBe('error');
    expect(h.controller.getState().error).toContain('Network down');

    h.controller.destroy();
  });

  it('dismissUpdate 후 동일 buildId는 dismissed 유지, 새로운 buildId 감지 시 다시 배너를 노출하며 applyUpdate로 수동 적용한다', async () => {
    let remoteBuildId = 'build-2';
    const h = createTestHarness({
      activeElement: { tagName: 'INPUT' },
      currentBuildInfo: { version: '1.0.0', buildId: 'build-1', builtAt: '' },
      fetchFn: vi.fn().mockImplementation(async () => ({
        ok: true,
        json: async () => ({ version: '1.0.0', buildId: remoteBuildId, builtAt: '' }),
      })),
    });

    h.controller.start();
    h.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(h.controller.getState().dismissed).toBe(false);

    // [나중에] 선택
    h.controller.dismissUpdate();
    expect(h.controller.getState().dismissed).toBe(true);

    // 45초 후 동일 build-2 재확인 시 dismissed 유지
    h.advanceTime(45_000);
    h.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(h.controller.getState().dismissed).toBe(true);

    // 명시적 수동 확인 시 동일 build-2라도 dismissed 해제되어 다시 안내 가능
    await h.controller.checkForUpdate({ manual: true, reason: 'manual' });
    expect(h.controller.getState().dismissed).toBe(false);

    // 다시 [나중에] 선택 후 새로운 build-3 배포 시 dismissed 초기화
    h.controller.dismissUpdate();
    expect(h.controller.getState().dismissed).toBe(true);
    remoteBuildId = 'build-3';
    h.advanceTime(45_000);
    h.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(h.controller.getState().dismissed).toBe(false);
    expect(h.controller.getState().availableVersion.buildId).toBe('build-3');

    // 수동 적용([업데이트] 버튼)
    await h.controller.applyUpdate({ manual: true });
    expect(h.logger.info).toHaveBeenCalledWith(
      'pwa_update',
      'manual_update_applied',
      expect.stringContaining('build-3'),
    );
    expect(h.updateServiceWorker).toHaveBeenCalledWith(true);
    expect(h.windowObj.location.reload).toHaveBeenCalledTimes(1);

    h.controller.destroy();
  });
});
