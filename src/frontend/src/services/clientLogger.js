/**
 * PC 및 모바일 PWA 환경에서 경량·비블로킹으로 동작하는 클라이언트 로거 모듈입니다.
 */
import { API_BASE_URL } from '../config';

const MAX_MESSAGE_LENGTH = 500;
const MAX_DETAIL_LENGTH = 2000;
const MAX_BATCH_SIZE = 50;
const DEFAULT_FLUSH_INTERVAL_MS = 5000;
const DEFAULT_ERROR_FLUSH_INTERVAL_MS = 300;
const DEFAULT_DEDUP_WINDOW_MS = 10000;
const DEFAULT_STORAGE_KEY = 'assetmanager_client_log_queue';
const MAX_OFFLINE_QUEUE_SIZE = 100;
const OFFLINE_QUEUE_TTL_MS = 24 * 60 * 60 * 1000;

/**
 * 접미사를 포함해도 최대 길이를 넘지 않도록 문자열을 절단해 결합합니다.
 * @param {string} base - 기본 문자열
 * @param {string} suffix - 끝에 붙일 접미사
 * @param {number} maxLength - 전체 최대 길이
 * @returns {string}
 */
function truncateWithSuffix(base, suffix, maxLength) {
  const allowedBaseLen = Math.max(0, maxLength - suffix.length);
  return `${base.slice(0, allowedBaseLen)}${suffix}`.slice(0, maxLength);
}

/**
 * 문자열을 지정된 최대 길이로 안전하게 절단합니다.
 * @param {string} value - 원본 문자열
 * @param {number} maxLength - 최대 길이
 * @returns {string}
 */
function truncateText(value, maxLength) {
  const str = String(value ?? '');
  if (str.length <= maxLength) {
    return str;
  }
  return str.slice(0, maxLength);
}

/**
 * User-Agent 문자열로부터 기기 유형(pc/mobile/tablet)을 판별합니다.
 * @param {string} ua - User-Agent 문자열
 * @returns {'pc'|'mobile'|'tablet'}
 */
function detectDeviceType(ua) {
  if (/ipad|tablet|playbook|silk|(android(?!.*mobi))/i.test(ua)) {
    return 'tablet';
  }
  if (/mobi|iphone|ipod|android.*mobile|windows phone|blackberry/i.test(ua)) {
    return 'mobile';
  }
  return 'pc';
}

/**
 * User-Agent 문자열로부터 간결한 OS/브라우저 요약을 생성합니다.
 * @param {string} ua - User-Agent 문자열
 * @returns {string}
 */
function summarizeOsBrowser(ua) {
  let os = 'Unknown';
  if (/iphone|ipad|ipod/i.test(ua)) os = 'iOS';
  else if (/android/i.test(ua)) os = 'Android';
  else if (/windows/i.test(ua)) os = 'Windows';
  else if (/mac os x|macintosh/i.test(ua)) os = 'macOS';
  else if (/linux/i.test(ua)) os = 'Linux';

  let browser = 'Unknown';
  if (/edg\//i.test(ua)) browser = 'Edge';
  else if (/chrome|crios/i.test(ua) && !/edg\//i.test(ua)) browser = 'Chrome';
  else if (/firefox|fxios/i.test(ua)) browser = 'Firefox';
  else if (/safari/i.test(ua) && !/chrome|crios/i.test(ua)) browser = 'Safari';

  return `${os}/${browser}`;
}

/**
 * 현재 PWA 실행 모드(pwa/browser)를 판별합니다.
 * @param {boolean | undefined} overrideStandalone - 테스트용 standalone 강제 값
 * @returns {'pwa'|'browser'}
 */
function detectDisplayMode(overrideStandalone) {
  if (typeof overrideStandalone === 'boolean') {
    return overrideStandalone ? 'pwa' : 'browser';
  }
  if (typeof window !== 'undefined') {
    if (window.navigator?.standalone === true) {
      return 'pwa';
    }
    if (typeof window.matchMedia === 'function' && window.matchMedia('(display-mode: standalone)').matches) {
      return 'pwa';
    }
  }
  return 'browser';
}

/**
 * 익명 기기/세션 식별자를 생성합니다.
 * @returns {string}
 */
function createAnonymousDeviceId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID().slice(0, 8);
  }
  return Math.random().toString(36).slice(2, 10);
}

/**
 * 클라이언트 로거 엔드포인트 URL을 계산합니다.
 * @returns {string}
 */
function getClientLogEndpoint() {
  const base = (API_BASE_URL || '/api').replace(/\/+$/, '');
  return `${base}/client-logs`;
}

/**
 * localStorage에서 만료되지 않은 오프라인 로그 큐를 읽어옵니다.
 * @param {string} storageKey - localStorage 키
 * @param {number} currentTime - 현재 타임스탬프(ms)
 * @returns {Array<{ queuedAt: number, entry: object }>}
 */
function readOfflineQueue(storageKey, currentTime) {
  if (typeof window === 'undefined' || !window.localStorage) {
    return [];
  }
  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed.filter(
      (item) =>
        item &&
        typeof item === 'object' &&
        typeof item.queuedAt === 'number' &&
        item.entry &&
        currentTime - item.queuedAt < OFFLINE_QUEUE_TTL_MS,
    );
  } catch {
    return [];
  }
}

/**
 * 오프라인 로그 큐를 최대 상한(100건, 오래된 순 drop)을 적용해 localStorage에 저장합니다.
 * @param {string} storageKey - localStorage 키
 * @param {Array<{ queuedAt: number, entry: object }>} items - 저장할 큐 항목 목록
 */
function writeOfflineQueue(storageKey, items) {
  if (typeof window === 'undefined' || !window.localStorage) {
    return;
  }
  try {
    if (!items || items.length === 0) {
      window.localStorage.removeItem(storageKey);
      return;
    }
    const trimmed = items.slice(-MAX_OFFLINE_QUEUE_SIZE);
    window.localStorage.setItem(storageKey, JSON.stringify(trimmed));
  } catch {
    // 스토리지 용량 초과 또는 비활성화 시 조용히 무시
  }
}

/**
 * 경량 클라이언트 로거 인스턴스를 생성합니다.
 * @param {object} [options] - 로거 설정 옵션
 * @returns {object} 로거 인스턴스
 */
export function createClientLogger(options = {}) {
  const ua = options.userAgent ?? (typeof navigator !== 'undefined' ? navigator.userAgent || '' : '');
  const deviceType = detectDeviceType(ua);
  const displayMode = detectDisplayMode(options.isStandalone);
  const osBrowser = summarizeOsBrowser(ua);
  const appVersion = options.appVersion ?? (import.meta.env?.VITE_APP_VERSION || '0.0.0');
  const deviceId = options.deviceId || createAnonymousDeviceId();
  const getPathname = options.getPathname || (() => (
    typeof window !== 'undefined' && window.location?.pathname ? window.location.pathname : '/'
  ));
  const endpoint = options.endpoint || getClientLogEndpoint();
  const flushIntervalMs = options.flushIntervalMs ?? DEFAULT_FLUSH_INTERVAL_MS;
  const errorFlushIntervalMs = options.errorFlushIntervalMs ?? DEFAULT_ERROR_FLUSH_INTERVAL_MS;
  const dedupWindowMs = options.dedupWindowMs ?? DEFAULT_DEDUP_WINDOW_MS;
  const storageKey = options.storageKey || DEFAULT_STORAGE_KEY;
  const isOnline = options.isOnline || (() => (typeof navigator !== 'undefined' ? navigator.onLine !== false : true));
  const nowFn = options.now || (() => Date.now());
  const autoFlush = options.autoFlush ?? true;

  const buffer = [];
  const dedupMap = new Map();
  let flushTimerId = null;
  let scheduledErrorFlush = false;
  let isFlushing = false;
  let batchFlushQueued = false;
  let queueRevision = 0;
  let flushQueue = Promise.resolve();

  /**
   * 만료된 중복 억제 윈도우 항목을 지연 정리합니다.
   * @param {number} currentTime - 현재 타임스탬프(ms)
   */
  function pruneExpiredDedup(currentTime) {
    for (const [sig, record] of dedupMap.entries()) {
      if (currentTime - record.firstSeenAt >= dedupWindowMs) {
        dedupMap.delete(sig);
      }
    }
  }

  /**
   * 대기 중인 플러시 타이머를 해제합니다.
   */
  function clearFlushTimer() {
    if (flushTimerId !== null) {
      clearTimeout(flushTimerId);
      flushTimerId = null;
      scheduledErrorFlush = false;
    }
  }

  /**
   * 지정된 지연 시간으로 플러시 타이머를 설정합니다.
   * @param {number} delayMs - 지연 시간(ms)
   * @param {boolean} isErrorFlag - ERROR 빠른 플러시 여부
   */
  function armFlushTimer(delayMs, isErrorFlag) {
    clearFlushTimer();
    scheduledErrorFlush = isErrorFlag;
    flushTimerId = setTimeout(() => {
      flushTimerId = null;
      scheduledErrorFlush = false;
      void flush();
    }, delayMs);
  }

  /**
   * 로그 레벨에 따라 플러시 타이머를 가동합니다 (유휴 시 타이머 0개 유지).
   * @param {boolean} isError - ERROR 레벨 여부
   */
  function scheduleFlush(isError) {
    if (!autoFlush) {
      return;
    }
    if (buffer.length >= MAX_BATCH_SIZE) {
      clearFlushTimer();
      if (!isFlushing && !batchFlushQueued) {
        batchFlushQueued = true;
        void flush();
      }
      return;
    }

    if (isError) {
      if (flushTimerId !== null && scheduledErrorFlush) {
        return;
      }
      armFlushTimer(errorFlushIntervalMs, true);
      return;
    }

    if (flushTimerId === null) {
      armFlushTimer(flushIntervalMs, false);
    }
  }

  /**
   * 로그 이벤트를 정규화하여 메모리 버퍼에 적재합니다.
   * @param {'INFO'|'WARN'|'ERROR'} level - 로그 레벨
   * @param {string} category - 이벤트 카테고리
   * @param {string} message - 로그 메시지
   * @param {string | Error | null} [detail] - 상세 정보 또는 에러 객체
   */
  function log(level, category, message, detail = null) {
    const normalizedLevel = String(level || 'INFO').toUpperCase();
    const safeCategory = truncateText(category || 'runtime', 64);
    const safeMessage = truncateText(message || 'unknown error', MAX_MESSAGE_LENGTH);
    const rawDetail = detail instanceof Error
      ? (detail.stack || detail.message)
      : (detail !== null && detail !== undefined ? String(detail) : '');

    const envPrefix = `[${osBrowser} | did:${deviceId}]`;
    const combinedDetail = rawDetail ? `${envPrefix} ${rawDetail}` : envPrefix;
    const safeDetail = truncateText(combinedDetail, MAX_DETAIL_LENGTH);

    const currentTime = nowFn();
    pruneExpiredDedup(currentTime);

    let dedupSignature = null;
    if (normalizedLevel === 'ERROR') {
      dedupSignature = `${safeCategory}::${safeMessage}`;
      const existing = dedupMap.get(dedupSignature);
      if (existing && currentTime - existing.firstSeenAt < dedupWindowMs) {
        existing.count += 1;
        if (existing.entryRef) {
          existing.entryRef.message = truncateWithSuffix(
            existing.baseMessage,
            ` (x${existing.count})`,
            MAX_MESSAGE_LENGTH,
          );
        }
        return;
      }
    }

    const entry = {
      level: normalizedLevel,
      device_type: deviceType,
      display_mode: displayMode,
      app_version: truncateText(appVersion, 64),
      category: safeCategory,
      path: truncateText(getPathname(), 256),
      message: safeMessage,
      detail: safeDetail,
    };

    if (dedupSignature) {
      dedupMap.set(dedupSignature, {
        firstSeenAt: currentTime,
        count: 1,
        baseMessage: safeMessage,
        entryRef: entry,
      });
    }

    buffer.push(entry);

    scheduleFlush(normalizedLevel === 'ERROR');
  }

  /**
   * 버퍼 및 오프라인 큐에 적재된 로그를 서버로 실제 전송합니다.
   * @param {object} [flushOptions] - 플러시 옵션
   * @param {boolean} [flushOptions.keepalive] - 페이지 이탈 시 keepalive 전송 여부
   * @param {boolean} [flushOptions.bufferOnly] - 진행 중인 플러시와 경합하지 않도록 버퍼만 전송할지 여부
   * @returns {Promise<void>}
   */
  async function executeFlush(flushOptions = {}) {
    batchFlushQueued = false;
    clearFlushTimer();
    const currentTime = nowFn();

    const pendingEntries = buffer.splice(0, buffer.length);
    if (pendingEntries.length > 0) {
      const pendingSet = new Set(pendingEntries);
      for (const record of dedupMap.values()) {
        if (record.entryRef && pendingSet.has(record.entryRef)) {
          record.entryRef = null;
        }
      }
    }

    const pendingItems = pendingEntries.map((entry) => ({ queuedAt: currentTime, entry }));
    const queuedItems = flushOptions.bufferOnly ? [] : readOfflineQueue(storageKey, currentTime);

    if (!isOnline()) {
      if (pendingItems.length > 0) {
        const existing = flushOptions.bufferOnly ? readOfflineQueue(storageKey, currentTime) : queuedItems;
        writeOfflineQueue(storageKey, [...existing, ...pendingItems]);
      }
      return;
    }

    let remaining = [...queuedItems, ...pendingItems];
    if (remaining.length === 0) {
      return;
    }

    const manageOwnLock = !flushOptions.bufferOnly;
    const startRevision = queueRevision;
    if (manageOwnLock) {
      isFlushing = true;
    }

    let retryableFailure = false;
    try {
      while (remaining.length > 0) {
        const chunk = remaining.slice(0, MAX_BATCH_SIZE);
        try {
          const response = await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ entries: chunk.map((item) => item.entry) }),
            keepalive: Boolean(flushOptions.keepalive),
          });

          if (response.ok) {
            remaining = remaining.slice(chunk.length);
            continue;
          }

          if (response.status === 401) {
            remaining = [];
            break;
          }

          if (response.status === 429 || response.status >= 500) {
            retryableFailure = true;
            break;
          }

          // 기타 영구 4xx 오류는 해당 배치만 폐기하고 다음 배치 진행
          remaining = remaining.slice(chunk.length);
        } catch {
          retryableFailure = true;
          break;
        }
      }

      if (retryableFailure && remaining.length > 0) {
        const baseQueue = flushOptions.bufferOnly ? readOfflineQueue(storageKey, currentTime) : [];
        queueRevision += 1;
        writeOfflineQueue(storageKey, [...baseQueue, ...remaining]);
      } else if (queuedItems.length > 0) {
        if (queueRevision === startRevision) {
          writeOfflineQueue(storageKey, []);
        } else {
          // 진행 중이던 동시 keepalive 플러시가 실패 항목을 추가한 경우 해당 항목은 보존
          const latest = readOfflineQueue(storageKey, nowFn());
          writeOfflineQueue(storageKey, latest.slice(queuedItems.length));
        }
      }
    } finally {
      if (manageOwnLock) {
        isFlushing = false;
        if (buffer.length > 0) {
          scheduleFlush(buffer.some((item) => item.level === 'ERROR'));
        }
      }
    }
  }

  /**
   * 버퍼 및 오프라인 큐에 적재된 로그를 직렬화하여 서버로 전송합니다.
   * @param {object} [flushOptions] - 플러시 옵션
   * @returns {Promise<void>}
   */
  function flush(flushOptions = {}) {
    if (flushOptions.keepalive) {
      if (isFlushing) {
        return buffer.length > 0 ? executeFlush({ ...flushOptions, bufferOnly: true }) : Promise.resolve();
      }
      return executeFlush(flushOptions);
    }
    flushQueue = flushQueue.then(() => executeFlush(flushOptions));
    return flushQueue;
  }

  const handleVisibilityChange = () => {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
      void flush({ keepalive: true });
    }
  };

  const handlePageHide = () => {
    void flush({ keepalive: true });
  };

  const handleOnline = () => {
    void flush();
  };

  if (typeof document !== 'undefined' && typeof document.addEventListener === 'function') {
    document.addEventListener('visibilitychange', handleVisibilityChange);
  }
  if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
    window.addEventListener('pagehide', handlePageHide);
    window.addEventListener('online', handleOnline);
  }

  /**
   * 리스너 및 타이머를 정리합니다.
   */
  function destroy() {
    clearFlushTimer();
    buffer.length = 0;
    dedupMap.clear();
    if (typeof document !== 'undefined' && typeof document.removeEventListener === 'function') {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    }
    if (typeof window !== 'undefined' && typeof window.removeEventListener === 'function') {
      window.removeEventListener('pagehide', handlePageHide);
      window.removeEventListener('online', handleOnline);
    }
  }

  return {
    log,
    info: (category, message, detail) => log('INFO', category, message, detail),
    warn: (category, message, detail) => log('WARN', category, message, detail),
    error: (category, message, detail) => log('ERROR', category, message, detail),
    flush,
    destroy,
  };
}

const isVitestEnv = Boolean(import.meta.env?.VITEST);
export const clientLogger = createClientLogger({ autoFlush: !isVitestEnv });
