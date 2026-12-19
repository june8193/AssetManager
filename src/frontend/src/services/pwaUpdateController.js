/**
 * 이벤트 기반 이중 업데이트 감지(Service Worker + version.json) 및
 * 하이브리드 자동 리로드(작업 중 보류 + 무한 리로드 방지 가드)를 담당하는 컨트롤러 모듈입니다.
 */
import { APP_BUILD_INFO } from '../config';
import { clientLogger } from './clientLogger';

export const DEFAULT_THROTTLE_MS = 45_000;
export const DEFAULT_RELOAD_GUARD_WINDOW_MS = 30_000;
export const RELOAD_GUARD_STORAGE_KEY = 'assetmanager_pwa_reload_guard';
export const DEFAULT_CRITICAL_EDIT_PATHS = ['/db/snapshots/new'];

const EDITABLE_TAG_NAMES = new Set(['INPUT', 'TEXTAREA', 'SELECT']);

/**
 * 현재 사용자가 입력/편집 작업 중인지 판별합니다.
 * @param {Document | null} documentObj - document 객체
 * @param {string} pathname - 현재 라우트 경로
 * @param {string[]} criticalEditPaths - 핵심 편집 경로 목록
 * @returns {{ busy: boolean, reason: string | null }}
 */
function evaluateBusyState(documentObj, pathname, criticalEditPaths) {
  const activeEl = documentObj?.activeElement;
  if (activeEl) {
    const tagName = String(activeEl.tagName || '').toUpperCase();
    const isContentEditable =
      activeEl.isContentEditable === true ||
      activeEl.getAttribute?.('contenteditable') === 'true' ||
      activeEl.getAttribute?.('contenteditable') === '';
    if (EDITABLE_TAG_NAMES.has(tagName) || isContentEditable) {
      return { busy: true, reason: 'input_focused' };
    }
  }

  const openModal = documentObj?.querySelector?.(
    '[role="dialog"], [aria-modal="true"], [data-modal-open="true"]',
  );
  if (openModal) {
    return { busy: true, reason: 'modal_open' };
  }

  const normalizedPath = String(pathname || '/');
  const isCriticalRoute = criticalEditPaths.some(
    (prefix) => normalizedPath === prefix || normalizedPath.startsWith(`${prefix}/`),
  );
  if (isCriticalRoute) {
    return { busy: true, reason: 'critical_route' };
  }

  return { busy: false, reason: null };
}

/**
 * PWA 업데이트 컨트롤러 인스턴스를 생성합니다.
 * @param {object} [options] - 의존성 주입 및 설정 옵션
 * @returns {object} 업데이트 컨트롤러 API
 */
export function createPwaUpdateController(options = {}) {
  const isDev = options.isDev ?? Boolean(import.meta.env?.DEV);
  const currentBuildInfo = options.currentBuildInfo ?? APP_BUILD_INFO;
  const registerSWFn = options.registerSW ?? null;
  const fetchFn = options.fetchFn ?? (typeof fetch === 'function' ? fetch.bind(globalThis) : null);
  const versionUrl = options.versionUrl ?? '/version.json';
  const windowObj = options.windowObj ?? (typeof window !== 'undefined' ? window : null);
  const documentObj = options.documentObj ?? (typeof document !== 'undefined' ? document : null);
  const storage = options.storage ?? windowObj?.sessionStorage ?? null;
  const cachesObj = options.cachesObj ?? (typeof caches !== 'undefined' ? caches : null);
  const logger = options.logger ?? clientLogger;
  const nowFn = options.now ?? (() => Date.now());
  const throttleMs = options.throttleMs ?? DEFAULT_THROTTLE_MS;
  const reloadGuardWindowMs = options.reloadGuardWindowMs ?? DEFAULT_RELOAD_GUARD_WINDOW_MS;
  const criticalEditPaths = options.criticalEditPaths ?? DEFAULT_CRITICAL_EDIT_PATHS;
  const getPathname = options.getPathname ?? (() => windowObj?.location?.pathname || '/');

  let state = {
    status: 'idle',
    updateAvailable: false,
    deferred: false,
    dismissed: false,
    reloadBlocked: false,
    source: null,
    currentBuildInfo,
    availableVersion: null,
    lastCheckedAt: null,
    error: null,
  };

  const listeners = new Set();
  const cleanupCallbacks = [];
  let started = false;
  let swRegistration = null;
  let updateServiceWorkerFn = null;
  let swRegisterPromise = null;
  let swUpdateDetected = false;
  let versionMismatchDetected = false;
  let lastLoggedDetectedKey = null;
  let dismissedBuildId = null;
  let lastCheckAttemptAt = null;
  let activeCheckPromise = null;
  let isApplying = false;
  let hadSwController = Boolean(windowObj?.navigator?.serviceWorker?.controller);
  let lastRoutePathname = null;

  function addManagedListener(target, type, handler) {
    if (!target || typeof target.addEventListener !== 'function') {
      return;
    }
    target.addEventListener(type, handler);
    cleanupCallbacks.push(() => {
      target.removeEventListener(type, handler);
    });
  }

  function notifyListeners() {
    for (const listener of listeners) {
      listener(state);
    }
  }

  function setState(patch) {
    state = { ...state, ...patch };
    notifyListeners();
  }

  function resolveUpdateSource() {
    if (swUpdateDetected && versionMismatchDetected) {
      return 'both';
    }
    if (swUpdateDetected) {
      return 'sw';
    }
    if (versionMismatchDetected) {
      return 'version';
    }
    return null;
  }

  function resolveTargetBuildId(remoteMetadata = state.availableVersion) {
    return remoteMetadata?.buildId || 'sw-update';
  }

  function readReloadGuard() {
    if (!storage || typeof storage.getItem !== 'function') {
      return null;
    }
    try {
      const raw = storage.getItem(RELOAD_GUARD_STORAGE_KEY);
      if (!raw) {
        return null;
      }
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === 'object') {
        return parsed;
      }
    } catch {
      // sessionStorage 파싱 실패 시 무시
    }
    return null;
  }

  function writeReloadGuard(targetBuildId, timestamp) {
    if (!storage || typeof storage.setItem !== 'function') {
      return;
    }
    try {
      storage.setItem(
        RELOAD_GUARD_STORAGE_KEY,
        JSON.stringify({ buildId: targetBuildId, timestamp }),
      );
    } catch {
      // sessionStorage 쓰기 실패 시 무시
    }
  }

  function isReloadGuarded(targetBuildId, currentTime) {
    const guard = readReloadGuard();
    if (!guard) {
      return false;
    }
    if (guard.buildId && guard.buildId === targetBuildId) {
      return true;
    }
    if (typeof guard.timestamp === 'number' && currentTime - guard.timestamp < reloadGuardWindowMs) {
      return true;
    }
    return false;
  }

  async function clearRuntimeCachesIfNeeded() {
    if (!cachesObj || typeof cachesObj.keys !== 'function' || typeof cachesObj.delete !== 'function') {
      return;
    }
    try {
      const keys = await cachesObj.keys();
      await Promise.all(
        keys
          .filter((key) => !key.startsWith('google-fonts-'))
          .map((key) => cachesObj.delete(key)),
      );
    } catch {
      // Cache Storage 접근 실패 시 무시
    }
  }

  async function applyUpdate({ manual = true } = {}) {
    if (isDev || isApplying) {
      return;
    }
    isApplying = true;
    const targetBuildId = resolveTargetBuildId();
    setState({
      status: 'applying',
      updateAvailable: true,
      deferred: false,
    });

    if (manual) {
      logger?.info?.('pwa_update', 'manual_update_applied', `buildId=${targetBuildId}`);
    }

    try {
      if (swRegisterPromise) {
        await swRegisterPromise;
      }
      if (typeof updateServiceWorkerFn === 'function') {
        await updateServiceWorkerFn(true);
      }
      if (!swUpdateDetected) {
        await clearRuntimeCachesIfNeeded();
      }
    } catch (err) {
      logger?.error?.('pwa_update', '서비스 워커 업데이트 적용 실패', err);
    } finally {
      windowObj?.location?.reload?.();
    }
  }

  async function evaluateAndApplyUpdate() {
    const targetBuildId = resolveTargetBuildId();
    const currentPath = lastRoutePathname ?? getPathname();
    const { busy, reason } = evaluateBusyState(documentObj, currentPath, criticalEditPaths);
    if (busy) {
      setState({
        status: 'update-available',
        updateAvailable: true,
        deferred: true,
      });
      logger?.info?.(
        'pwa_update',
        'auto_reload_deferred',
        `reason=${reason}, buildId=${targetBuildId}`,
      );
      return { action: 'deferred', reason };
    }

    const currentTime = nowFn();
    if (isReloadGuarded(targetBuildId, currentTime)) {
      setState({
        status: 'update-available',
        updateAvailable: true,
        deferred: true,
        reloadBlocked: true,
      });
      logger?.warn?.('pwa_update', 'reload_guard_blocked', `buildId=${targetBuildId}`);
      return { action: 'blocked' };
    }

    writeReloadGuard(targetBuildId, currentTime);
    logger?.info?.('pwa_update', 'auto_reload_triggered', `buildId=${targetBuildId}`);
    await applyUpdate({ manual: false });
    return { action: 'reloaded' };
  }

  function markUpdateAvailable({
    sourceKind,
    remoteMetadata = null,
    shouldAutoEvaluate = true,
    resetDismissed = false,
  }) {
    if (sourceKind === 'sw') {
      swUpdateDetected = true;
    } else if (sourceKind === 'version') {
      versionMismatchDetected = true;
    }

    const nextAvailableVersion = remoteMetadata || state.availableVersion;
    const targetBuildId = resolveTargetBuildId(nextAvailableVersion);
    const source = resolveUpdateSource();
    if (resetDismissed) {
      dismissedBuildId = null;
    }
    const isDismissedSameBuild = dismissedBuildId !== null && dismissedBuildId === targetBuildId;

    const detectedKey = `${source}:${targetBuildId}`;
    if (lastLoggedDetectedKey !== detectedKey) {
      lastLoggedDetectedKey = detectedKey;
      logger?.info?.(
        'pwa_update',
        'update_detected',
        `source=${source}, buildId=${targetBuildId}`,
      );
    }

    setState({
      status: 'update-available',
      updateAvailable: true,
      source,
      availableVersion: nextAvailableVersion,
      dismissed: isDismissedSameBuild,
      lastCheckedAt: nowFn(),
    });

    if (shouldAutoEvaluate) {
      return evaluateAndApplyUpdate();
    }
    return Promise.resolve({ action: 'detected' });
  }

  async function fetchVersionMetadata() {
    if (!fetchFn) {
      return null;
    }
    const separator = versionUrl.includes('?') ? '&' : '?';
    const response = await fetchFn(`${versionUrl}${separator}t=${nowFn()}`, {
      cache: 'no-store',
    });
    if (!response || !response.ok) {
      throw new Error(`version.json 요청 실패: ${response?.status ?? 'unknown'}`);
    }
    return response.json();
  }

  async function checkForUpdate({ manual = false, reason = 'auto' } = {}) {
    if (isDev) {
      return state;
    }
    if (activeCheckPromise) {
      return activeCheckPromise;
    }

    const currentTime = nowFn();
    if (!manual && lastCheckAttemptAt !== null && currentTime - lastCheckAttemptAt < throttleMs) {
      return state;
    }
    lastCheckAttemptAt = currentTime;

    const runCheck = async () => {
      setState({ status: 'checking', error: null });
      try {
        if (windowObj?.navigator?.onLine === false) {
          throw new Error('오프라인 상태에서는 업데이트를 확인할 수 없습니다.');
        }

        const [, remoteMetadata] = await Promise.all([
          swRegistration?.update ? swRegistration.update().catch(() => undefined) : Promise.resolve(),
          fetchVersionMetadata(),
        ]);

        const hasBuildMismatch = Boolean(
          remoteMetadata?.buildId &&
            currentBuildInfo?.buildId &&
            remoteMetadata.buildId !== currentBuildInfo.buildId,
        );

        if (hasBuildMismatch || swUpdateDetected) {
          if (hasBuildMismatch) {
            versionMismatchDetected = true;
          }
          await markUpdateAvailable({
            sourceKind: hasBuildMismatch ? 'version' : 'sw',
            remoteMetadata: hasBuildMismatch ? remoteMetadata : state.availableVersion,
            shouldAutoEvaluate: !manual,
            resetDismissed: manual,
          });
        } else {
          setState({
            status: 'up-to-date',
            updateAvailable: false,
            deferred: false,
            lastCheckedAt: nowFn(),
          });
        }
      } catch (err) {
        logger?.error?.('pwa_update', `업데이트 확인 실패(${reason})`, err);
        setState({
          status: manual ? 'error' : (state.updateAvailable ? 'update-available' : 'idle'),
          error: manual ? (err?.message || '업데이트 확인 중 오류가 발생했습니다.') : null,
        });
      } finally {
        activeCheckPromise = null;
      }
      return state;
    };

    activeCheckPromise = runCheck();
    return activeCheckPromise;
  }

  function dismissUpdate() {
    dismissedBuildId = resolveTargetBuildId();
    setState({ dismissed: true });
  }

  function notifyRouteChange(pathname) {
    if (!started || isDev) {
      return;
    }
    if (typeof pathname === 'string') {
      lastRoutePathname = pathname;
    }
    void checkForUpdate({ manual: false, reason: 'route' });
  }

  function start() {
    if (started || isDev) {
      return () => {};
    }
    started = true;

    if (typeof registerSWFn === 'function') {
      const registerResult = registerSWFn({
        immediate: true,
        onRegisteredSW(_swUrl, registration) {
          swRegistration = registration || null;
        },
        onNeedRefresh() {
          void markUpdateAvailable({
            sourceKind: 'sw',
            shouldAutoEvaluate: true,
          });
        },
        onNeedReload() {
          // 리로드는 applyUpdate()에서 가드 및 상태 전이와 함께 제어합니다.
        },
      });
      if (registerResult && typeof registerResult.then === 'function') {
        swRegisterPromise = registerResult
          .then((fn) => {
            updateServiceWorkerFn = typeof fn === 'function' ? fn : null;
            return updateServiceWorkerFn;
          })
          .catch((err) => {
            logger?.error?.('pwa_update', 'Service Worker 등록 실패', err);
            return null;
          });
      } else {
        updateServiceWorkerFn = typeof registerResult === 'function' ? registerResult : null;
      }
    }

    const swContainer = windowObj?.navigator?.serviceWorker;
    addManagedListener(swContainer, 'controllerchange', () => {
      if (!hadSwController) {
        hadSwController = true;
        return;
      }
      if (isApplying) {
        return;
      }
      void markUpdateAvailable({
        sourceKind: 'sw',
        shouldAutoEvaluate: true,
      });
    });

    addManagedListener(documentObj, 'visibilitychange', () => {
      if (documentObj?.visibilityState === 'visible') {
        void checkForUpdate({ manual: false, reason: 'visibilitychange' });
      }
    });
    addManagedListener(windowObj, 'focus', () => {
      void checkForUpdate({ manual: false, reason: 'focus' });
    });
    addManagedListener(windowObj, 'online', () => {
      void checkForUpdate({ manual: false, reason: 'online' });
    });

    return destroy;
  }

  function destroy() {
    started = false;
    while (cleanupCallbacks.length > 0) {
      const fn = cleanupCallbacks.pop();
      fn();
    }
  }

  return {
    getState: () => state,
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    start,
    destroy,
    checkForUpdate,
    applyUpdate,
    dismissUpdate,
    notifyRouteChange,
  };
}
