import { useState, useRef, useEffect, useCallback, useMemo } from 'react';

/**
 * 열 정의 배열에서 기본 너비 맵을 생성합니다.
 *
 * @param {Array} columns - 열 정의 배열
 * @returns {Object<string, number>} 열 키별 기본 너비(px)
 */
function buildDefaultWidths(columns) {
  return columns.reduce((acc, col) => {
    acc[col.key] = col.defaultWidth;
    return acc;
  }, {});
}

/**
 * localStorage 접근 가능 여부를 확인한 뒤 스토리지 작업을 안전하게 실행합니다.
 *
 * @param {string} storageKey - localStorage 키
 * @param {Function} callback - window.localStorage를 인자로 받는 콜백
 * @param {*} fallback - 실행 불가 또는 예외 발생 시 반환할 기본값
 * @returns {*} 콜백 반환값 또는 fallback
 */
function withLocalStorage(storageKey, callback, fallback = undefined) {
  if (typeof window === 'undefined' || !window.localStorage || !storageKey) {
    return fallback;
  }

  try {
    return callback(window.localStorage);
  } catch {
    return fallback;
  }
}

/**
 * localStorage에서 저장된 열 너비를 안전하게 복원합니다.
 *
 * @param {Array} columns - 열 정의 배열
 * @param {string} storageKey - localStorage 키
 * @returns {Object<string, number>} 복원된 열 너비 맵
 */
function loadSavedWidths(columns, storageKey) {
  const defaults = buildDefaultWidths(columns);
  return withLocalStorage(
    storageKey,
    (storage) => {
      const raw = storage.getItem(storageKey);
      if (!raw) return defaults;

      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== 'object') return defaults;

      return columns.reduce((acc, col) => {
        const candidate = Number(parsed[col.key]);
        acc[col.key] = Number.isFinite(candidate) && candidate >= col.minWidth
          ? Math.round(candidate)
          : col.defaultWidth;
        return acc;
      }, {});
    },
    defaults
  );
}

/**
 * 테이블 열 너비 드래그 리사이즈, 최소 너비 제한, localStorage 영속화 및 초기화 훅입니다.
 *
 * @param {Array} columns - 열 정의 배열
 * @param {string} storageKey - 테이블별 독립된 localStorage 키
 * @returns {Object} 열 너비 상태 및 제어 함수
 */
export function useResizableColumns(columns, storageKey) {
  const [columnWidths, setColumnWidths] = useState(() => loadSavedWidths(columns, storageKey));
  const [resizingColumnKey, setResizingColumnKey] = useState(null);
  const latestWidthsRef = useRef(columnWidths);
  const cleanupListenersRef = useRef(null);

  useEffect(() => {
    latestWidthsRef.current = columnWidths;
  }, [columnWidths]);

  useEffect(() => {
    return () => {
      if (cleanupListenersRef.current) {
        cleanupListenersRef.current();
      }
    };
  }, []);

  const persistWidths = useCallback((widths) => {
    withLocalStorage(storageKey, (storage) => {
      storage.setItem(storageKey, JSON.stringify(widths));
    });
  }, [storageKey]);

  const startResize = useCallback((columnKey, event) => {
    const col = columns.find((item) => item.key === columnKey);
    if (!col || !col.resizable) return;

    event.preventDefault();
    event.stopPropagation();

    if (cleanupListenersRef.current) {
      cleanupListenersRef.current();
    }

    const startX = event.clientX;
    const startWidth = latestWidthsRef.current[columnKey] ?? col.defaultWidth;
    setResizingColumnKey(columnKey);

    const handleMouseMove = (moveEvent) => {
      const deltaX = moveEvent.clientX - startX;
      const nextWidth = Math.max(col.minWidth, Math.round(startWidth + deltaX));
      setColumnWidths((prev) => {
        if (prev[columnKey] === nextWidth) return prev;
        const next = { ...prev, [columnKey]: nextWidth };
        latestWidthsRef.current = next;
        return next;
      });
    };

    const cleanup = () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
      cleanupListenersRef.current = null;
    };

    const handleMouseUp = () => {
      cleanup();
      setResizingColumnKey(null);
      persistWidths(latestWidthsRef.current);
    };

    cleanupListenersRef.current = cleanup;
    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);
  }, [columns, persistWidths]);

  const resetColumnWidths = useCallback(() => {
    const defaults = buildDefaultWidths(columns);
    latestWidthsRef.current = defaults;
    setColumnWidths(defaults);
    withLocalStorage(storageKey, (storage) => {
      storage.removeItem(storageKey);
    });
  }, [columns, storageKey]);

  const totalWidth = useMemo(
    () => columns.reduce((sum, col) => sum + (columnWidths[col.key] ?? col.defaultWidth), 0),
    [columns, columnWidths]
  );

  return {
    columnWidths,
    totalWidth,
    resizingColumnKey,
    startResize,
    resetColumnWidths,
  };
}
