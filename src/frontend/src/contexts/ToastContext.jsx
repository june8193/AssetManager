import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';

const ToastContext = createContext(null);
let nextToastId = 1;

const TOAST_VARIANTS = {
  success: {
    icon: CheckCircle2,
    iconClass: 'text-emerald-600',
    borderClass: 'border-emerald-200/80',
    role: 'status',
    ariaLive: 'polite',
    defaultDuration: 4000,
  },
  info: {
    icon: Info,
    iconClass: 'text-blue-600',
    borderClass: 'border-slate-200/80',
    role: 'status',
    ariaLive: 'polite',
    defaultDuration: 4000,
  },
  warning: {
    icon: AlertTriangle,
    iconClass: 'text-amber-600',
    borderClass: 'border-amber-200/80',
    role: 'alert',
    ariaLive: 'assertive',
    defaultDuration: 5000,
  },
  error: {
    icon: AlertCircle,
    iconClass: 'text-rose-600',
    borderClass: 'border-rose-200/80',
    role: 'alert',
    ariaLive: 'assertive',
    defaultDuration: 6000,
  },
};

function ToastItem({ item, onDismiss }) {
  const variant = TOAST_VARIANTS[item.type] || TOAST_VARIANTS.info;
  const Icon = variant.icon;
  const [isPaused, setIsPaused] = useState(false);

  useEffect(() => {
    if (!item.duration || item.duration <= 0 || isPaused) {
      return undefined;
    }

    const timerId = window.setTimeout(() => {
      onDismiss(item.id);
    }, item.duration);

    return () => {
      window.clearTimeout(timerId);
    };
  }, [item.id, item.duration, isPaused, onDismiss]);

  return (
    <div
      role={variant.role}
      aria-live={variant.ariaLive}
      aria-atomic="true"
      data-toast-id={item.id}
      data-toast-type={item.type}
      onMouseEnter={() => setIsPaused(true)}
      onMouseLeave={() => setIsPaused(false)}
      onFocusCapture={() => setIsPaused(true)}
      onBlurCapture={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) {
          setIsPaused(false);
        }
      }}
      className={`toast-item pointer-events-auto flex items-start gap-3 rounded-xl border bg-white px-4 py-3 text-slate-900 shadow-md ${variant.borderClass}`}
    >
      <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${variant.iconClass}`} aria-hidden="true" />
      <p className="min-w-0 flex-1 whitespace-pre-line break-words text-sm leading-5 text-slate-800">
        {item.message}
      </p>
      <button
        type="button"
        aria-label="알림 닫기"
        onClick={() => onDismiss(item.id, true)}
        className="-mr-1 -mt-0.5 shrink-0 rounded-lg p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-blue-600"
      >
        <X className="h-4 w-4" aria-hidden="true" />
      </button>
    </div>
  );
}

/**
 * 앱 전역 Toast 알림 상태와 우측 하단 `popover="manual"` 뷰포트를 제공하는 Provider입니다.
 *
 * @param {Object} props
 * @param {React.ReactNode} props.children
 */
export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const toastsRef = useRef(toasts);
  const viewportRef = useRef(null);
  const previousFocusRef = useRef(null);

  useEffect(() => {
    toastsRef.current = toasts;
  }, [toasts]);

  const dismissToast = useCallback((id, manual = false) => {
    const current = toastsRef.current;
    const idx = current.findIndex((item) => item.id === id);
    if (idx === -1) return;

    const next = current.filter((item) => item.id !== id);

    if (manual && viewportRef.current) {
      const active = document.activeElement;
      const closingEl = viewportRef.current.querySelector(`[data-toast-id="${id}"]`);
      if (closingEl && active && closingEl.contains(active)) {
        const fallbackTarget = next[idx] || next[idx - 1];
        window.queueMicrotask(() => {
          if (fallbackTarget) {
            const nextBtn = viewportRef.current?.querySelector(
              `[data-toast-id="${fallbackTarget.id}"] button[aria-label="알림 닫기"]`
            );
            nextBtn?.focus();
          } else if (previousFocusRef.current?.isConnected) {
            previousFocusRef.current.focus();
            previousFocusRef.current = null;
          }
        });
      }
    }

    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const clearToasts = useCallback(() => {
    setToasts([]);
  }, []);

  const addToast = useCallback((message, options = {}) => {
    const type = TOAST_VARIANTS[options.type] ? options.type : 'info';
    const defaultDuration = TOAST_VARIANTS[type].defaultDuration;
    const duration = options.duration === undefined ? defaultDuration : Number(options.duration) || 0;
    const id = nextToastId++;

    setToasts((prev) => [...prev, { id, type, message: String(message ?? ''), duration }]);

    return id;
  }, []);

  useEffect(() => {
    const viewport = viewportRef.current;
    if (!viewport) return;

    const supportsPopover =
      typeof viewport.showPopover === 'function' &&
      typeof viewport.hidePopover === 'function';
    if (!supportsPopover) return;

    const isOpen = viewport.matches?.(':popover-open');
    if (toasts.length > 0 && !isOpen) {
      if (document.activeElement instanceof HTMLElement && !viewport.contains(document.activeElement)) {
        previousFocusRef.current = document.activeElement;
      }
      viewport.showPopover();
    } else if (toasts.length === 0 && isOpen) {
      viewport.hidePopover();
    }
  }, [toasts.length]);

  const contextValue = useMemo(
    () => ({ addToast, dismissToast, clearToasts }),
    [addToast, dismissToast, clearToasts]
  );

  return (
    <ToastContext.Provider value={contextValue}>
      {children}
      <div role="region" aria-label="알림">
        <div
          ref={viewportRef}
          popover="manual"
          className="toast-viewport"
        >
          {toasts.map((item) => (
            <ToastItem key={item.id} item={item} onDismiss={dismissToast} />
          ))}
        </div>
      </div>
    </ToastContext.Provider>
  );
}

/**
 * 전역 Toast 알림 API를 반환하는 훅입니다.
 *
 * @returns {{
 *   toast: ((message: string, options?: { type?: 'success'|'info'|'warning'|'error', duration?: number|false|null }) => number) & {
 *     success: (message: string, options?: { duration?: number|false|null }) => number,
 *     info: (message: string, options?: { duration?: number|false|null }) => number,
 *     warning: (message: string, options?: { duration?: number|false|null }) => number,
 *     error: (message: string, options?: { duration?: number|false|null }) => number,
 *   },
 *   dismissToast: (id: number) => void,
 *   clearToasts: () => void,
 * }}
 */
// eslint-disable-next-line react-refresh/only-export-components
export function useToast() {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error('useToast must be used within a ToastProvider');
  }
  const { addToast, dismissToast, clearToasts } = context;
  const toast = useMemo(() => {
    const fn = (message, options) => addToast(message, options);
    return Object.assign(fn, {
      success: (message, options) => addToast(message, { ...options, type: 'success' }),
      info: (message, options) => addToast(message, { ...options, type: 'info' }),
      warning: (message, options) => addToast(message, { ...options, type: 'warning' }),
      error: (message, options) => addToast(message, { ...options, type: 'error' }),
    });
  }, [addToast]);

  return useMemo(
    () => ({ toast, dismissToast, clearToasts }),
    [toast, dismissToast, clearToasts]
  );
}
