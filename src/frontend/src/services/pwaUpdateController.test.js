// @vitest-environment node
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { createPwaUpdateController } from './pwaUpdateController';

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
  };

  const swRegistration = {
    update: vi.fn().mockResolvedValue(undefined),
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
    logger,
    now: () => currentTime,
    throttleMs: overrides.throttleMs ?? 45_000,
    reloadGuardWindowMs: overrides.reloadGuardWindowMs ?? 30_000,
    getPathname: () => currentPath,
  });

  return {
    controller,
    windowObj,
    documentObj,
    swContainer,
    swRegistration,
    storage,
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

  it('SW onNeedRefresh 또는 controllerchange 발생 시 update-available로 전이하고 안전 상태에서 SW 활성화 후 리로드한다', async () => {
    const h = createTestHarness();
    h.controller.start();

    h.getSwCallbacks().onNeedRefresh?.();
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(h.controller.getState().updateAvailable).toBe(true);
    expect(h.controller.getState().source).toBe('sw');
    expect(h.updateServiceWorker).toHaveBeenCalledWith(true);
    expect(h.windowObj.location.reload).toHaveBeenCalledTimes(1);

    h.controller.destroy();

    // controllerchange 테스트 (기존 컨트롤러가 있던 경우만 업데이트로 간주)
    const h2 = createTestHarness({ initialController: { scriptURL: '/sw.js' } });
    h2.controller.start();
    h2.swContainer.dispatch('controllerchange');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(h2.controller.getState().updateAvailable).toBe(true);
    expect(h2.controller.getState().source).toBe('sw');
    expect(h2.windowObj.location.reload).toHaveBeenCalledTimes(1);
    h2.controller.destroy();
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
    // 1. 동일 buildId 재시도 차단
    const hSameBuild = createTestHarness({
      initialTime: 2_000_000,
      currentBuildInfo: { version: '1.0.0', buildId: 'build-1', builtAt: '' },
      fetchFn: vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ version: '1.0.0', buildId: 'build-2', builtAt: '' }),
      }),
    });
    hSameBuild.storage.setItem(
      'assetmanager_pwa_reload_guard',
      JSON.stringify({ buildId: 'build-2', timestamp: 1_000_000 }),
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
      'assetmanager_pwa_reload_guard',
      JSON.stringify({ buildId: 'build-2', timestamp: 1_000_000 }),
    );

    hTooSoon.controller.start();
    hTooSoon.windowObj.dispatch('focus');
    await new Promise((resolve) => setTimeout(resolve, 0));

    expect(hTooSoon.windowObj.location.reload).not.toHaveBeenCalled();
    expect(hTooSoon.controller.getState().reloadBlocked).toBe(true);
    hTooSoon.controller.destroy();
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
