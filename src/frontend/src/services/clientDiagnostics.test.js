// @vitest-environment node
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { initClientDiagnostics } from './clientDiagnostics';

function createFakeEventTarget() {
  const listeners = new Map();
  return {
    addEventListener(type, fn) {
      if (!listeners.has(type)) {
        listeners.set(type, new Set());
      }
      listeners.get(type).add(fn);
    },
    removeEventListener(type, fn) {
      listeners.get(type)?.delete(fn);
    },
    dispatch(type, event) {
      const handlers = listeners.get(type);
      if (!handlers) return;
      for (const fn of handlers) {
        fn(event);
      }
    },
    listenerCount(type) {
      return listeners.get(type)?.size || 0;
    },
  };
}

function createFakeLogger() {
  return {
    info: vi.fn(),
    warn: vi.fn(),
    error: vi.fn(),
    flush: vi.fn().mockResolvedValue(undefined),
  };
}

describe('clientDiagnostics — 전역 에러 리스너', () => {
  let fakeWindow;
  let fakeLogger;

  beforeEach(() => {
    fakeWindow = Object.assign(createFakeEventTarget(), {
      navigator: { onLine: true },
      matchMedia: vi.fn().mockReturnValue({ matches: false }),
    });
    fakeLogger = createFakeLogger();
  });

  it('전역 error 이벤트 발생 시 메시지와 스택 정보를 포함해 logger.error를 호출한다', () => {
    const cleanup = initClientDiagnostics({
      logger: fakeLogger,
      windowObj: fakeWindow,
      navigatorObj: fakeWindow.navigator,
    });

    const err = new Error('예기치 않은 런타임 오류');
    fakeWindow.dispatch('error', {
      message: 'Uncaught Error: 예기치 않은 런타임 오류',
      filename: 'https://example.com/assets/index.js',
      lineno: 42,
      colno: 13,
      error: err,
    });

    expect(fakeLogger.error).toHaveBeenCalledWith(
      'window_error',
      'Uncaught Error: 예기치 않은 런타임 오류',
      expect.stringContaining('예기치 않은 런타임 오류'),
    );
    expect(fakeLogger.error.mock.calls[0][2]).toContain('https://example.com/assets/index.js:42:13');

    cleanup();
  });

  it('unhandledrejection 이벤트 발생 시 Error 객체와 원시 reason을 모두 안전하게 로깅한다', () => {
    const cleanup = initClientDiagnostics({
      logger: fakeLogger,
      windowObj: fakeWindow,
      navigatorObj: fakeWindow.navigator,
    });

    const rejectionErr = new Error('비동기 Promise 실패');
    fakeWindow.dispatch('unhandledrejection', { reason: rejectionErr });

    expect(fakeLogger.error).toHaveBeenCalledWith(
      'unhandled_rejection',
      '비동기 Promise 실패',
      expect.stringContaining('비동기 Promise 실패'),
    );

    fakeWindow.dispatch('unhandledrejection', { reason: '문자열 거부 사유' });
    expect(fakeLogger.error).toHaveBeenCalledWith(
      'unhandled_rejection',
      '문자열 거부 사유',
      '문자열 거부 사유',
    );

    cleanup();
    expect(fakeWindow.listenerCount('error')).toBe(0);
    expect(fakeWindow.listenerCount('unhandledrejection')).toBe(0);
  });

  it('앱 기동 시 PWA 실행 모드(pwa/browser)와 네트워크 전환(online/offline) 진단 로그를 기록한다', () => {
    fakeWindow.matchMedia = vi.fn().mockImplementation((q) => ({
      matches: q === '(display-mode: standalone)',
    }));

    const cleanup = initClientDiagnostics({
      logger: fakeLogger,
      windowObj: fakeWindow,
      navigatorObj: fakeWindow.navigator,
    });

    expect(fakeLogger.info).toHaveBeenCalledWith(
      'pwa_startup',
      'App started in pwa mode',
      expect.stringContaining('online=true'),
    );

    fakeWindow.dispatch('offline', {});
    expect(fakeLogger.warn).toHaveBeenCalledWith(
      'network',
      'Network status changed to offline',
      null,
    );

    fakeWindow.dispatch('online', {});
    expect(fakeLogger.info).toHaveBeenCalledWith(
      'network',
      'Network status changed to online',
      null,
    );

    cleanup();
    expect(fakeWindow.listenerCount('online')).toBe(0);
    expect(fakeWindow.listenerCount('offline')).toBe(0);
  });

  it('Service Worker 등록, 업데이트 감지(updatefound/statechange), controllerchange 및 오류를 로깅한다', async () => {
    const swTarget = createFakeEventTarget();
    const regTarget = createFakeEventTarget();
    const installingWorker = Object.assign(createFakeEventTarget(), { state: 'installing' });

    regTarget.scope = 'https://example.com/';
    regTarget.active = { state: 'activated' };
    regTarget.installing = null;

    swTarget.getRegistration = vi.fn().mockResolvedValue(regTarget);

    const cleanup = initClientDiagnostics({
      logger: fakeLogger,
      windowObj: fakeWindow,
      navigatorObj: { onLine: true, serviceWorker: swTarget },
    });

    // getRegistration 비동기 처리 대기
    await Promise.resolve();
    await Promise.resolve();

    expect(fakeLogger.info).toHaveBeenCalledWith(
      'pwa_sw',
      'Service worker registered',
      expect.stringContaining('https://example.com/'),
    );

    // updatefound -> statechange(installed)
    regTarget.installing = installingWorker;
    regTarget.dispatch('updatefound', {});
    expect(fakeLogger.info).toHaveBeenCalledWith(
      'pwa_sw',
      'Service worker update found',
      expect.stringContaining('https://example.com/'),
    );

    installingWorker.state = 'installed';
    installingWorker.dispatch('statechange', {});
    expect(fakeLogger.info).toHaveBeenCalledWith(
      'pwa_sw',
      'Service worker update installed',
      expect.stringContaining('installed'),
    );

    // controllerchange 및 sw error
    swTarget.dispatch('controllerchange', {});
    expect(fakeLogger.info).toHaveBeenCalledWith(
      'pwa_sw',
      'Service worker controller changed',
      null,
    );

    swTarget.dispatch('error', { error: new Error('SW runtime crash') });
    expect(fakeLogger.error).toHaveBeenCalledWith(
      'pwa_sw',
      'Service worker runtime error',
      expect.stringContaining('SW runtime crash'),
    );

    cleanup();
    expect(swTarget.listenerCount('controllerchange')).toBe(0);
    expect(swTarget.listenerCount('error')).toBe(0);
    expect(regTarget.listenerCount('updatefound')).toBe(0);
  });

  it('Service Worker 등록 조회 실패 시 logger.error를 기록한다', async () => {
    const swTarget = Object.assign(createFakeEventTarget(), {
      getRegistration: vi.fn().mockRejectedValue(new Error('SW registration failed')),
    });

    const cleanup = initClientDiagnostics({
      logger: fakeLogger,
      windowObj: fakeWindow,
      navigatorObj: { onLine: true, serviceWorker: swTarget },
    });

    await Promise.resolve();
    await Promise.resolve();

    expect(fakeLogger.error).toHaveBeenCalledWith(
      'pwa_sw',
      'Service worker registration check failed',
      expect.stringContaining('SW registration failed'),
    );

    cleanup();
  });
});
