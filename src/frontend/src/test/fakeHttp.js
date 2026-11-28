import { vi } from 'vitest';

/**
 * Response.text() / Response.json() 계약을 만족하는 Fake HTTP Response를 생성합니다.
 *
 * @param {any} body - 응답 본문
 * @param {number} [status=200] - HTTP 상태 코드
 * @param {Record<string, string>} [headers] - 응답 헤더
 * @returns {Response}
 */
export function jsonResponse(body, status = 200, headers = {}) {
  const isNoContent = status === 204 || body === null || body === undefined;
  const serialized = isNoContent
    ? ''
    : typeof body === 'string'
      ? body
      : JSON.stringify(body);

  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status >= 400 ? 'Error' : 'OK',
    headers: new Headers({
      'content-type': 'application/json',
      ...headers,
    }),
    text: async () => serialized,
    json: async () => (isNoContent ? null : typeof body === 'string' ? JSON.parse(body) : body),
  };
}

/**
 * URL과 메서드를 기반으로 라우트 테이블을 매칭하는 단일 Fake HTTP 어댑터를 생성합니다.
 *
 * 라우트 키 형식:
 * - `'GET /api/dashboard/summary'` (메서드 + 경로)
 * - `'/api/dashboard/summary'` (메서드 무관 경로 매칭)
 *
 * 라우트 값:
 * - 함수 `(req) => data | { status, body, headers } | Response`
 * - `{ status, body, headers }` 객체 (status/body 키가 명시된 경우)
 * - 일반 JSON 데이터(객체/배열/원시값)
 * - `Error` 인스턴스 (네트워크 예외 시뮬레이션)
 *
 * @param {Record<string, any>} [routes={}]
 * @returns {{ fetch: Function, requests: Array<any>, use: Function, reset: Function }}
 */
export function createFakeFetch(routes = {}) {
  const requests = [];
  const entries = [];

  const addRoute = (key, handler) => {
    const spaceIdx = key.indexOf(' ');
    if (spaceIdx > 0 && /^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)$/i.test(key.slice(0, spaceIdx))) {
      entries.push({
        method: key.slice(0, spaceIdx).toUpperCase(),
        path: key.slice(spaceIdx + 1),
        handler,
      });
    } else {
      entries.push({ method: null, path: key, handler });
    }
  };

  Object.entries(routes).forEach(([key, handler]) => addRoute(key, handler));

  const fakeFetch = vi.fn(async (input, init = {}) => {
    const rawUrl = typeof input === 'string' ? input : input?.url || '';
    const method = (init?.method || 'GET').toUpperCase();
    const parsedUrl = new URL(rawUrl, 'http://localhost');
    const pathname = parsedUrl.pathname;

    let parsedBody = init?.body;
    if (typeof init?.body === 'string') {
      try {
        parsedBody = JSON.parse(init.body);
      } catch {
        parsedBody = init.body;
      }
    }

    const req = {
      method,
      url: rawUrl,
      pathname,
      searchParams: parsedUrl.searchParams,
      headers: init?.headers || {},
      body: parsedBody,
      rawBody: init?.body,
    };
    requests.push(req);

    // 뒤에서 등록된 라우트가 우선하도록 역순 탐색 (테스트별 오버라이드 지원)
    let matched = null;
    for (let i = entries.length - 1; i >= 0; i -= 1) {
      const entry = entries[i];
      if (entry.method && entry.method !== method) continue;
      if (entry.path === pathname || rawUrl === entry.path) {
        matched = entry;
        break;
      }
    }

    if (!matched) {
      throw new Error(`[FakeHTTP] 매칭되는 라우트가 없습니다: ${method} ${pathname}${parsedUrl.search}`);
    }

    const { handler } = matched;
    const resolved = typeof handler === 'function' ? await handler(req) : handler;

    if (resolved instanceof Error) {
      throw resolved;
    }

    if (resolved && typeof resolved === 'object' && typeof resolved.text === 'function' && 'ok' in resolved) {
      return resolved;
    }

    if (
      resolved &&
      typeof resolved === 'object' &&
      !Array.isArray(resolved) &&
      typeof resolved.status === 'number' &&
      'body' in resolved
    ) {
      return jsonResponse(resolved.body, resolved.status, resolved.headers);
    }

    return jsonResponse(resolved, 200);
  });

  return {
    fetch: fakeFetch,
    requests,
    use(key, handler) {
      addRoute(key, handler);
    },
    reset() {
      requests.length = 0;
      fakeFetch.mockClear();
    },
  };
}

/**
 * `globalThis.fetch`에 Fake HTTP 어댑터를 설치하고 복원 함수를 반환합니다.
 *
 * @param {Record<string, any>} [routes={}]
 * @returns {{ fetch: Function, requests: Array<any>, use: Function, reset: Function, restore: Function }}
 */
export function installFakeFetch(routes = {}) {
  const originalFetch = globalThis.fetch;
  const fake = createFakeFetch(routes);
  globalThis.fetch = fake.fetch;
  return {
    ...fake,
    restore() {
      globalThis.fetch = originalFetch;
    },
  };
}
