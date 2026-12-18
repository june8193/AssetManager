/**
 * 전역 JS 에러, 미처리 Promise 거부, PWA·Service Worker·네트워크 진단 훅을 등록하는 모듈입니다.
 */
import { clientLogger } from './clientLogger';

/**
 * 오류/거부 사유 객체에서 메시지와 상세 스택 문자열을 안전하게 추출합니다.
 * @param {unknown} reason - 오류 또는 거부 사유
 * @returns {{ message: string, detail: string }}
 */
function formatErrorPayload(reason) {
  if (reason instanceof Error) {
    return {
      message: reason.message || reason.name || '알 수 없는 오류',
      detail: reason.stack || reason.message || String(reason),
    };
  }
  if (typeof reason === 'string') {
    return {
      message: reason || '알 수 없는 오류',
      detail: reason,
    };
  }
  try {
    const serialized = JSON.stringify(reason);
    return {
      message: serialized || '알 수 없는 오류',
      detail: serialized || String(reason),
    };
  } catch {
    const str = String(reason ?? '알 수 없는 오류');
    return { message: str, detail: str };
  }
}

/**
 * 현재 PWA 실행 모드(pwa/browser)를 판별합니다.
 * @param {Window} win - window 객체
 * @param {Navigator | null} nav - navigator 객체
 * @returns {'pwa'|'browser'}
 */
function resolveDisplayMode(win, nav) {
  if (nav?.standalone === true) {
    return 'pwa';
  }
  if (typeof win.matchMedia === 'function' && win.matchMedia('(display-mode: standalone)')?.matches) {
    return 'pwa';
  }
  return 'browser';
}

/**
 * 전역 에러 및 PWA·네트워크 진단 리스너를 초기화합니다.
 * @param {object} [options] - 의존성 주입 옵션(테스트용)
 * @param {typeof clientLogger} [options.logger] - 클라이언트 로거 인스턴스
 * @param {Window} [options.windowObj] - window 객체
 * @param {Navigator} [options.navigatorObj] - navigator 객체
 * @returns {() => void} 등록된 리스너를 해제하는 정리 함수
 */
export function initClientDiagnostics(options = {}) {
  const logger = options.logger || clientLogger;
  const win = options.windowObj || (typeof window !== 'undefined' ? window : null);
  const nav = options.navigatorObj || win?.navigator || (typeof navigator !== 'undefined' ? navigator : null);

  if (!win || typeof win.addEventListener !== 'function') {
    return () => {};
  }

  let disposed = false;
  const cleanupCallbacks = [];

  const handleError = (event) => {
    const message = event?.message || event?.error?.message || '전역 런타임 오류';
    const location = event?.filename
      ? `${event.filename}:${event.lineno ?? 0}:${event.colno ?? 0}`
      : '';
    const stack = event?.error?.stack || '';
    const detail = [location, stack || message].filter(Boolean).join('\n');
    logger.error('window_error', message, detail);
  };

  const handleUnhandledRejection = (event) => {
    const { message, detail } = formatErrorPayload(event?.reason);
    logger.error('unhandled_rejection', message, detail);
  };

  const handleOnline = () => {
    logger.info('network', 'Network status changed to online', null);
  };

  const handleOffline = () => {
    logger.warn('network', 'Network status changed to offline', null);
  };

  win.addEventListener('error', handleError);
  win.addEventListener('unhandledrejection', handleUnhandledRejection);
  win.addEventListener('online', handleOnline);
  win.addEventListener('offline', handleOffline);

  cleanupCallbacks.push(() => {
    win.removeEventListener('error', handleError);
    win.removeEventListener('unhandledrejection', handleUnhandledRejection);
    win.removeEventListener('online', handleOnline);
    win.removeEventListener('offline', handleOffline);
  });

  // 앱 기동 시 PWA 실행 모드 진단 로그 기록
  const displayMode = resolveDisplayMode(win, nav);
  const onlineState = nav?.onLine !== false;
  logger.info('pwa_startup', `App started in ${displayMode} mode`, `online=${onlineState}`);

  // Service Worker 수명주기 및 오류 추적
  const swContainer = nav?.serviceWorker;
  if (swContainer && typeof swContainer.addEventListener === 'function') {
    const handleControllerChange = () => {
      logger.info('pwa_sw', 'Service worker controller changed', null);
    };
    const handleSwError = (event) => {
      const { detail } = formatErrorPayload(event?.error || event?.message || event);
      logger.error('pwa_sw', 'Service worker runtime error', detail);
    };
    swContainer.addEventListener('controllerchange', handleControllerChange);
    swContainer.addEventListener('error', handleSwError);
    cleanupCallbacks.push(() => {
      swContainer.removeEventListener('controllerchange', handleControllerChange);
      swContainer.removeEventListener('error', handleSwError);
    });

    if (typeof swContainer.getRegistration === 'function') {
      swContainer
        .getRegistration()
        .then((registration) => {
          if (disposed || !registration) {
            return;
          }
          logger.info(
            'pwa_sw',
            'Service worker registered',
            `scope=${registration.scope || '/'}`,
          );

          if (typeof registration.addEventListener === 'function') {
            const handleUpdateFound = () => {
              logger.info(
                'pwa_sw',
                'Service worker update found',
                `scope=${registration.scope || '/'}`,
              );
              const installing = registration.installing;
              if (installing && typeof installing.addEventListener === 'function') {
                const handleStateChange = () => {
                  if (installing.state === 'installed') {
                    logger.info(
                      'pwa_sw',
                      'Service worker update installed',
                      `state=${installing.state}`,
                    );
                  }
                };
                installing.addEventListener('statechange', handleStateChange);
                cleanupCallbacks.push(() => {
                  installing.removeEventListener('statechange', handleStateChange);
                });
              }
            };
            registration.addEventListener('updatefound', handleUpdateFound);
            cleanupCallbacks.push(() => {
              registration.removeEventListener('updatefound', handleUpdateFound);
            });
          }
        })
        .catch((err) => {
          if (disposed) {
            return;
          }
          const { detail } = formatErrorPayload(err);
          logger.error('pwa_sw', 'Service worker registration check failed', detail);
        });
    }
  }

  return () => {
    disposed = true;
    for (const fn of cleanupCallbacks) {
      fn();
    }
  };
}
