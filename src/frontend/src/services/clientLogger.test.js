import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { createClientLogger } from './clientLogger';
import { installFakeFetch } from '../test/fakeHttp';

describe('clientLogger', () => {
  let fakeHttp;

  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    fakeHttp?.restore();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('컨텍스트 메타데이터를 자동 부착하고 메시지/상세 길이를 안전 상한으로 절단해 배치 전송한다', async () => {
    fakeHttp = installFakeFetch({
      'POST /api/client-logs': { status: 202, body: { accepted: 1 } },
    });

    const logger = createClientLogger({
      userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
      isStandalone: true,
      appVersion: '2.15.0',
      getPathname: () => '/m/dashboard',
    });

    const longMessage = 'M'.repeat(600);
    const longDetail = 'D'.repeat(2500);

    logger.info('pwa', longMessage, longDetail);
    await logger.flush();

    expect(fakeHttp.requests).toHaveLength(1);
    expect(fakeHttp.requests[0].method).toBe('POST');
    expect(fakeHttp.requests[0].pathname).toBe('/api/client-logs');

    const { entries } = fakeHttp.requests[0].body;
    expect(entries).toHaveLength(1);

    const entry = entries[0];
    expect(entry.level).toBe('INFO');
    expect(entry.device_type).toBe('mobile');
    expect(entry.display_mode).toBe('pwa');
    expect(entry.app_version).toBe('2.15.0');
    expect(entry.category).toBe('pwa');
    expect(entry.path).toBe('/m/dashboard');
    expect(entry.message.length).toBeLessThanOrEqual(500);
    expect(entry.detail.length).toBeLessThanOrEqual(2000);
    expect(entry.detail).toContain('iOS/Safari');
    expect(entry.detail).toMatch(/did:[a-z0-9-]+/i);

    logger.destroy();
  });

  it('유휴 상태에서는 타이머를 가동하지 않고, INFO는 기본 지연 후, ERROR는 짧은 지연 후 빠르게 플러시한다', async () => {
    fakeHttp = installFakeFetch({
      'POST /api/client-logs': { status: 202, body: { accepted: 1 } },
    });

    const logger = createClientLogger({
      flushIntervalMs: 5000,
      errorFlushIntervalMs: 300,
    });

    // 유휴 상태에서는 타이머 0개
    expect(vi.getTimerCount()).toBe(0);

    // INFO 로깅 시 5000ms 타이머 1개 가동
    logger.info('pwa', 'SW registered');
    expect(vi.getTimerCount()).toBe(1);

    await vi.advanceTimersByTimeAsync(1000);
    expect(fakeHttp.requests).toHaveLength(0);

    await vi.advanceTimersByTimeAsync(4000);
    expect(fakeHttp.requests).toHaveLength(1);
    expect(fakeHttp.requests[0].body.entries[0].level).toBe('INFO');
    expect(vi.getTimerCount()).toBe(0);

    // ERROR 로깅 시 300ms 내 빠른 플러시
    logger.error('runtime', 'Uncaught TypeError');
    expect(vi.getTimerCount()).toBe(1);

    await vi.advanceTimersByTimeAsync(300);
    expect(fakeHttp.requests).toHaveLength(2);
    expect(fakeHttp.requests[1].body.entries[0].level).toBe('ERROR');
    expect(vi.getTimerCount()).toBe(0);

    logger.destroy();
  });

  it('동일 시그니처(카테고리+메시지)의 에러는 10초 윈도우 내 중복 억제하고 건수를 합산한다', async () => {
    fakeHttp = installFakeFetch({
      'POST /api/client-logs': { status: 202, body: { accepted: 1 } },
    });

    const logger = createClientLogger({
      dedupWindowMs: 10000,
      errorFlushIntervalMs: 300,
    });

    logger.error('runtime', 'Cannot read properties of undefined', 'stack-1');
    logger.error('runtime', 'Cannot read properties of undefined', 'stack-2');
    logger.error('runtime', 'Cannot read properties of undefined', 'stack-3');

    await vi.advanceTimersByTimeAsync(300);

    expect(fakeHttp.requests).toHaveLength(1);
    const entries = fakeHttp.requests[0].body.entries;
    expect(entries).toHaveLength(1);
    expect(entries[0].message).toContain('Cannot read properties of undefined');
    expect(entries[0].message).toContain('(x3)');

    // 10초 이내 추가 동일 에러는 억제됨
    await vi.advanceTimersByTimeAsync(5000);
    logger.error('runtime', 'Cannot read properties of undefined', 'stack-4');
    await vi.advanceTimersByTimeAsync(300);
    expect(fakeHttp.requests).toHaveLength(1);

    // 10초 윈도우 경과 후에는 새 에러로 정상 전송됨
    await vi.advanceTimersByTimeAsync(5000);
    logger.error('runtime', 'Cannot read properties of undefined', 'stack-5');
    await vi.advanceTimersByTimeAsync(300);
    expect(fakeHttp.requests).toHaveLength(2);
    expect(fakeHttp.requests[1].body.entries).toHaveLength(1);
    expect(fakeHttp.requests[1].body.entries[0].message).toBe('Cannot read properties of undefined');

    logger.destroy();
  });

  it('visibilitychange(hidden) 및 pagehide 이벤트 발생 시 keepalive: true로 잔여 버퍼를 즉시 전송한다', async () => {
    fakeHttp = installFakeFetch({
      'POST /api/client-logs': { status: 202, body: { accepted: 1 } },
    });

    const logger = createClientLogger();
    logger.info('pwa', 'before hide');

    // visibilityState === 'visible'일 때는 즉시 전송하지 않음
    Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));
    await Promise.resolve();
    expect(fakeHttp.requests).toHaveLength(0);

    // visibilityState === 'hidden'일 때 keepalive: true로 즉시 전송
    Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));
    await Promise.resolve();

    expect(fakeHttp.requests).toHaveLength(1);
    expect(fakeHttp.fetch.mock.calls[0][1]).toMatchObject({ keepalive: true });
    expect(fakeHttp.requests[0].body.entries[0].message).toBe('before hide');

    // pagehide 이벤트 발생 시에도 keepalive: true로 즉시 전송
    logger.warn('pwa', 'on pagehide');
    window.dispatchEvent(new Event('pagehide'));
    await Promise.resolve();

    expect(fakeHttp.requests).toHaveLength(2);
    expect(fakeHttp.fetch.mock.calls[1][1]).toMatchObject({ keepalive: true });
    expect(fakeHttp.requests[1].body.entries[0].message).toBe('on pagehide');

    Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
    logger.destroy();
  });

  it('오프라인 상태에서 localStorage 큐에 보관한 뒤 online 이벤트 시 자동 재전송한다', async () => {
    fakeHttp = installFakeFetch({
      'POST /api/client-logs': { status: 202, body: { accepted: 1 } },
    });

    let online = false;
    const logger = createClientLogger({
      isOnline: () => online,
      storageKey: 'test_client_log_queue',
    });

    logger.error('pwa', 'offline error');
    await logger.flush();

    // 오프라인 상태에서는 fetch를 호출하지 않고 localStorage에 저장
    expect(fakeHttp.requests).toHaveLength(0);
    const saved = JSON.parse(window.localStorage.getItem('test_client_log_queue'));
    expect(saved).toHaveLength(1);
    expect(saved[0].entry.message).toBe('offline error');

    // 온라인 복구 시 자동 재전송 후 큐 비움
    online = true;
    window.dispatchEvent(new Event('online'));
    await vi.waitFor(() => {
      expect(fakeHttp.requests).toHaveLength(1);
    });

    expect(fakeHttp.requests[0].body.entries[0].message).toBe('offline error');
    expect(window.localStorage.getItem('test_client_log_queue')).toBeNull();

    logger.destroy();
  });

  it('네트워크 오류·5xx·429 응답 시 오프라인 큐에 적재하고 다음 정상 전송 시 함께 재전송한다', async () => {
    let mode = 'network_error';
    fakeHttp = installFakeFetch({
      'POST /api/client-logs': () => {
        if (mode === 'network_error') throw new TypeError('Failed to fetch');
        if (mode === '503') return { status: 503, body: { detail: 'Service Unavailable' } };
        if (mode === '429') return { status: 429, body: { detail: 'Too Many Requests' } };
        return { status: 202, body: { accepted: 3 } };
      },
    });

    const logger = createClientLogger({
      storageKey: 'test_client_log_queue_retry',
      dedupWindowMs: 0,
    });

    logger.info('api', 'msg-1');
    await logger.flush();

    mode = '503';
    logger.info('api', 'msg-2');
    await logger.flush();

    mode = '429';
    logger.info('api', 'msg-3');
    await logger.flush();

    const queued = JSON.parse(window.localStorage.getItem('test_client_log_queue_retry'));
    expect(queued.map((q) => q.entry.message)).toEqual(['msg-1', 'msg-2', 'msg-3']);

    // 다음 정상 전송 시 큐에 있던 3건과 새 1건을 함께 전송 (총 4건)
    mode = 'ok';
    logger.info('api', 'msg-4');
    await logger.flush();

    expect(fakeHttp.requests).toHaveLength(4);
    expect(fakeHttp.requests[3].body.entries.map((e) => e.message)).toEqual([
      'msg-1',
      'msg-2',
      'msg-3',
      'msg-4',
    ]);
    expect(window.localStorage.getItem('test_client_log_queue_retry')).toBeNull();

    logger.destroy();
  });

  it('오프라인 큐는 24시간 TTL 만료 항목을 제거하고 유효 항목만 유지·재전송한다', async () => {
    fakeHttp = installFakeFetch({
      'POST /api/client-logs': { status: 202, body: { accepted: 2 } },
    });

    const currentTime = 100_000_000;
    const storageKey = 'test_client_log_queue_ttl';
    const twentyFiveHoursMs = 25 * 60 * 60 * 1000;
    const oneHourMs = 60 * 60 * 1000;

    window.localStorage.setItem(
      storageKey,
      JSON.stringify([
        { queuedAt: currentTime - twentyFiveHoursMs, entry: { level: 'INFO', message: 'expired-entry' } },
        { queuedAt: currentTime - oneHourMs, entry: { level: 'INFO', message: 'valid-old-entry' } },
      ]),
    );

    const logger = createClientLogger({
      storageKey,
      now: () => currentTime,
    });

    logger.info('runtime', 'fresh-entry');
    await logger.flush();

    expect(fakeHttp.requests).toHaveLength(1);
    expect(fakeHttp.requests[0].body.entries.map((e) => e.message)).toEqual([
      'valid-old-entry',
      'fresh-entry',
    ]);

    logger.destroy();
  });

  it('오프라인 큐는 최대 100건 상한(오래된 순 drop)을 적용한다', async () => {
    fakeHttp = installFakeFetch({
      'POST /api/client-logs': { status: 500, body: { detail: 'Server Error' } },
    });

    const currentTime = 1_000_000;
    const storageKey = 'test_client_log_queue_limit';

    const logger = createClientLogger({
      storageKey,
      now: () => currentTime,
      dedupWindowMs: 0,
    });

    // 105건 기록 후 500 실패로 큐 적재
    for (let i = 1; i <= 105; i += 1) {
      logger.info('runtime', `bulk-${i}`);
    }
    await logger.flush();

    const queued = JSON.parse(window.localStorage.getItem(storageKey));
    expect(queued).toHaveLength(100);
    // 가장 오래된 5건은 drop되고 최신 100건만 유지
    expect(queued[0].entry.message).toBe('bulk-6');
    expect(queued[99].entry.message).toBe('bulk-105');

    logger.destroy();
  });

  it('401 응답 시 오프라인 큐에 적재하지 않고 폐기하며, 전송 자체 실패 시 무한 루프 재로깅을 발생시키지 않는다', async () => {
    const storageKey = 'test_client_log_queue_401';
    window.localStorage.setItem(
      storageKey,
      JSON.stringify([{ queuedAt: Date.now(), entry: { level: 'INFO', message: 'stale-queued' } }]),
    );

    fakeHttp = installFakeFetch({
      'POST /api/client-logs': { status: 401, body: { detail: 'Unauthorized' } },
    });

    const logger = createClientLogger({
      storageKey,
      errorFlushIntervalMs: 300,
    });

    logger.error('api', 'unauthorized action');
    await logger.flush();

    // 401 수신 시 기존 큐와 신규 로그 모두 폐기되고 재요청하지 않음
    expect(fakeHttp.requests).toHaveLength(1);
    expect(window.localStorage.getItem(storageKey)).toBeNull();

    await vi.advanceTimersByTimeAsync(10000);
    expect(fakeHttp.requests).toHaveLength(1);
    expect(vi.getTimerCount()).toBe(0);

    // /api/client-logs 전송 자체가 네트워크 예외로 실패해도 재로깅(무한 루프)하지 않음
    fakeHttp.use('POST /api/client-logs', () => {
      throw new TypeError('Network failure on client-logs');
    });

    logger.error('runtime', 'initial error');
    await logger.flush();
    expect(fakeHttp.requests).toHaveLength(2);

    await vi.advanceTimersByTimeAsync(10000);
    expect(fakeHttp.requests).toHaveLength(2);

    logger.destroy();
  });
});
