import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { createPwaUpdateController } from '../services/pwaUpdateController';

const PwaUpdateContext = createContext(null);

/**
 * 프로덕션 브라우저 환경용 PWA 업데이트 컨트롤러를 생성합니다.
 * @returns {object}
 */
function createDefaultController() {
  return createPwaUpdateController({
    registerSW: async (swOptions) => {
      if (import.meta.env?.DEV || import.meta.env?.VITEST) {
        return async () => {};
      }
      const { registerSW } = await import('virtual:pwa-register');
      return registerSW(swOptions);
    },
  });
}

/**
 * 앱 전역에 PWA 업데이트 상태와 제어 액션을 제공하는 Provider입니다.
 * @param {object} props
 * @param {React.ReactNode} props.children - 하위 컴포넌트
 * @param {object} [props.controller] - 테스트용 주입 컨트롤러
 */
export function PwaUpdateProvider({ children, controller: injectedController = null }) {
  const controller = useMemo(
    () => injectedController || createDefaultController(),
    [injectedController],
  );
  const [state, setState] = useState(() => controller.getState());
  const location = useLocation();
  const prevPathnameRef = useRef(location.pathname);

  useEffect(() => {
    setState(controller.getState());
    const unsubscribe = controller.subscribe(setState);
    controller.start();
    return () => {
      unsubscribe();
      controller.destroy();
    };
  }, [controller]);

  useEffect(() => {
    if (prevPathnameRef.current !== location.pathname) {
      prevPathnameRef.current = location.pathname;
      controller.notifyRouteChange(location.pathname);
    }
  }, [controller, location.pathname]);

  const value = useMemo(
    () => ({
      ...state,
      checkForUpdate: (opts) => controller.checkForUpdate(opts),
      applyUpdate: (opts) => controller.applyUpdate(opts),
      dismissUpdate: () => controller.dismissUpdate(),
    }),
    [controller, state],
  );

  return (
    <PwaUpdateContext.Provider value={value}>
      {children}
    </PwaUpdateContext.Provider>
  );
}

/**
 * PWA 업데이트 상태 및 제어 액션을 조회하는 훅입니다.
 * @returns {object}
 */
export function usePwaUpdate() {
  const ctx = useContext(PwaUpdateContext);
  if (!ctx) {
    throw new Error('usePwaUpdate는 PwaUpdateProvider 내부에서만 사용할 수 있습니다.');
  }
  return ctx;
}
