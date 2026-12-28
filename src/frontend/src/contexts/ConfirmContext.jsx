import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from 'react';
import { AlertTriangle, HelpCircle } from 'lucide-react';
import NativeDialog from '../components/NativeDialog';

const ConfirmContext = createContext(null);

const DEFAULT_OPTIONS = {
  title: '확인',
  message: '',
  confirmLabel: '확인',
  cancelLabel: '취소',
  destructive: false,
};

function attachAutofocusAttr(el) {
  // React 19의 autoFocus는 HTML autofocus 속성을 생략하므로 showModal() 포커싱 단계를 위해 명시 부여
  if (el) {
    el.setAttribute('autofocus', '');
  }
}

/**
 * 네이티브 `<dialog>` 래퍼(`NativeDialog`) 기반 전역 Confirm 모달을 제공하는 Provider입니다.
 *
 * @param {Object} props
 * @param {React.ReactNode} props.children
 */
export function ConfirmProvider({ children }) {
  const [request, setRequest] = useState(null);
  const resolverRef = useRef(null);
  const titleId = useId();
  const messageId = useId();

  const settle = useCallback((result) => {
    const resolve = resolverRef.current;
    resolverRef.current = null;
    setRequest(null);
    if (resolve) {
      resolve(result);
    }
  }, []);

  useEffect(() => {
    return () => {
      if (resolverRef.current) {
        const resolve = resolverRef.current;
        resolverRef.current = null;
        resolve(false);
      }
    };
  }, []);

  const confirm = useCallback((options) => {
    if (resolverRef.current) {
      const prevResolve = resolverRef.current;
      resolverRef.current = null;
      prevResolve(false);
    }

    const normalized =
      typeof options === 'string'
        ? { ...DEFAULT_OPTIONS, message: options }
        : { ...DEFAULT_OPTIONS, ...options };

    return new Promise((resolve) => {
      resolverRef.current = resolve;
      setRequest(normalized);
    });
  }, []);

  const contextValue = useMemo(() => ({ confirm }), [confirm]);

  const isOpen = request !== null;
  const isDestructive = Boolean(request?.destructive);
  const Icon = isDestructive ? AlertTriangle : HelpCircle;

  return (
    <ConfirmContext.Provider value={contextValue}>
      {children}
      <NativeDialog
        isOpen={isOpen}
        onClose={() => settle(false)}
        closedBy="any"
        ariaLabelledBy={titleId}
        aria-describedby={request?.message ? messageId : undefined}
        data-testid="confirm-dialog"
        className="m-auto w-[min(26rem,calc(100vw-2rem))] rounded-2xl border border-slate-200/80 bg-white p-0 text-slate-900 shadow-lg backdrop:bg-slate-900/40 backdrop:backdrop-blur-[1px]"
      >
        {request && (
          <div className="p-6">
            <div className="flex items-start gap-3.5">
              <div
                className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
                  isDestructive
                    ? 'bg-rose-50 text-rose-600'
                    : 'bg-blue-50 text-blue-600'
                }`}
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
              </div>
              <div className="min-w-0 flex-1 pt-0.5">
                <h1
                  id={titleId}
                  className="text-base font-bold tracking-tight text-slate-900"
                >
                  {request.title}
                </h1>
                {request.message && (
                  <p
                    id={messageId}
                    className="mt-1.5 whitespace-pre-line break-words text-sm leading-5 text-slate-600"
                  >
                    {request.message}
                  </p>
                )}
              </div>
            </div>

            <div className="mt-6 flex items-center justify-end gap-2">
              <button
                type="button"
                autoFocus={isDestructive}
                ref={isDestructive ? attachAutofocusAttr : undefined}
                onClick={() => settle(false)}
                className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600"
              >
                {request.cancelLabel}
              </button>
              <button
                type="button"
                autoFocus={!isDestructive}
                ref={!isDestructive ? attachAutofocusAttr : undefined}
                onClick={() => settle(true)}
                className={`rounded-xl px-4 py-2 text-sm font-semibold text-white transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 ${
                  isDestructive
                    ? 'bg-rose-600 hover:bg-rose-700 focus-visible:outline-rose-600'
                    : 'bg-blue-600 hover:bg-blue-700 focus-visible:outline-blue-600'
                }`}
              >
                {request.confirmLabel}
              </button>
            </div>
          </div>
        )}
      </NativeDialog>
    </ConfirmContext.Provider>
  );
}

/**
 * 전역 Confirm 모달 API를 반환하는 훅입니다.
 *
 * @returns {{
 *   confirm: (options: string | {
 *     title?: string,
 *     message: string,
 *     confirmLabel?: string,
 *     cancelLabel?: string,
 *     destructive?: boolean,
 *   }) => Promise<boolean>
 * }}
 */
// eslint-disable-next-line react-refresh/only-export-components
export function useConfirm() {
  const context = useContext(ConfirmContext);
  if (!context) {
    throw new Error('useConfirm must be used within a ConfirmProvider');
  }
  return context;
}
