import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import { describe, expect, it } from 'vitest';
import { navigateFallbackDenylist } from '../vite.config.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, '..');

const EXCLUDED_PATHS = [
  '/api',
  '/api/auth/google/login?next=%2Foauth%2Fauthorize',
  '/oauth',
  '/oauth/authorize?client_id=test&redirect_uri=https%3A%2F%2Fexample.com',
  '/mcp',
  '/mcp/',
  '/mcp?session=1',
  '/.well-known',
  '/.well-known/oauth-protected-resource',
  '/.well-known/oauth-authorization-server',
  '/guide',
  '/guide/',
  '/guide?section=calc',
];

const SPA_FALLBACK_PATHS = [
  '/',
  '/expenses',
  '/m/settings',
  '/api-guide',
  '/oauth-helper',
  '/mcp-status',
  '/guide-helper',
];

function makeStrategyStub(strategy) {
  return class {
    constructor(options) {
      this.strategy = strategy;
      this.cacheName = options?.cacheName;
      this.plugins = options?.plugins ?? [];
    }
  };
}

function makePluginStub(name) {
  return class {
    constructor(options) {
      this.name = name;
      this.options = options;
    }
  };
}

function readViteConfig() {
  return fs.readFileSync(path.join(frontendRoot, 'vite.config.js'), 'utf-8');
}

function readBuiltSw() {
  const swPath = path.join(frontendRoot, 'dist', 'sw.js');
  return fs.existsSync(swPath) ? fs.readFileSync(swPath, 'utf-8') : null;
}

function loadBuiltSw(swText) {
  let capturedDenylist = [];
  let capturedPrecacheEntries = [];
  const capturedHandlers = [];
  const workboxStub = {
    precacheAndRoute: (entries) => {
      capturedPrecacheEntries = entries ?? [];
    },
    cleanupOutdatedCaches: () => {},
    createHandlerBoundToURL: () => () => {},
    NavigationRoute: class {
      constructor(_handler, options) {
        capturedDenylist = options?.denylist ?? [];
      }
    },
    registerRoute: (_matcher, handler) => {
      if (handler && typeof handler === 'object' && 'cacheName' in handler) {
        capturedHandlers.push(handler);
      }
    },
    StaleWhileRevalidate: makeStrategyStub('StaleWhileRevalidate'),
    CacheFirst: makeStrategyStub('CacheFirst'),
    ExpirationPlugin: makePluginStub('ExpirationPlugin'),
    CacheableResponsePlugin: makePluginStub('CacheableResponsePlugin'),
  };
  const define = (_deps, factory) => factory(workboxStub);
  vm.runInNewContext(swText, {
    define,
    self: { define, addEventListener: () => {} },
  });
  return {
    denylist: capturedDenylist,
    handlers: capturedHandlers,
    precacheEntries: capturedPrecacheEntries,
  };
}

function assertDenylistMatchesExpectedPaths(regexps) {
  expect(regexps.length).toBeGreaterThan(0);

  for (const excludedPath of EXCLUDED_PATHS) {
    const matched = regexps.some((regex) => regex.test(excludedPath));
    expect(matched, `제외 대상 경로가 denylist에서 제외되지 않음: ${excludedPath}`).toBe(true);
  }

  for (const spaPath of SPA_FALLBACK_PATHS) {
    const matched = regexps.some((regex) => regex.test(spaPath));
    expect(matched, `SPA 경로가 denylist에 잘못 포함됨: ${spaPath}`).toBe(false);
  }
}

describe('PWA Workbox 보안 설정', () => {
  it('vite.config.js에서 /api/ 런타임 캐시(api-cache)가 제거되어 있어야 한다', () => {
    const viteConfigText = readViteConfig();

    expect(viteConfigText).not.toContain('api-cache');
    expect(viteConfigText).not.toMatch(/\/api\/\.\*\$/);
    // Google Fonts 정적 캐시는 유지
    expect(viteConfigText).toContain('google-fonts-stylesheets');
    expect(viteConfigText).toContain('google-fonts-webfonts');
  });

  it('빌드된 dist/sw.js가 존재할 경우 api-cache 런타임 캐시가 포함되지 않아야 한다', () => {
    const swText = readBuiltSw();
    if (!swText) {
      return;
    }
    expect(swText).not.toContain('api-cache');
  });

  it('vite.config.js의 navigateFallbackDenylist가 백엔드 전용 경로와 /guide만 제외해야 한다', () => {
    const viteConfigText = readViteConfig();
    const workboxBlock =
      viteConfigText.split(/\bworkbox:\s*\{/)[1]?.split(/\b(?:server|preview|test):\s*\{/)[0] ?? '';

    expect(workboxBlock).toMatch(/^\s*navigateFallbackDenylist\s*,/m);
    assertDenylistMatchesExpectedPaths(navigateFallbackDenylist);
  });

  it('빌드된 dist/sw.js가 존재할 경우 NavigationRoute denylist가 백엔드 전용 경로와 /guide만 제외해야 한다', () => {
    const swText = readBuiltSw();
    if (!swText) {
      return;
    }
    const { denylist } = loadBuiltSw(swText);

    assertDenylistMatchesExpectedPaths(denylist);
  });

  it('빌드된 dist/sw.js가 존재할 경우 /guide 엔트리·에셋·OG 이미지는 프리캐시에서 제외되어야 한다', () => {
    const swText = readBuiltSw();
    if (!swText) {
      return;
    }
    const { precacheEntries } = loadBuiltSw(swText);
    const urls = precacheEntries.map((entry) => (typeof entry === 'string' ? entry : entry?.url));

    expect(urls.length).toBeGreaterThan(0);
    expect(urls.some((url) => url === 'guide/index.html' || url?.startsWith('guide/'))).toBe(false);
    expect(urls.some((url) => url?.startsWith('guide-shots/'))).toBe(false);
    expect(urls.some((url) => url === 'og-guide.png')).toBe(false);
    expect(urls.some((url) => /^assets\/guide-.*\.(js|css)$/.test(url ?? ''))).toBe(false);
  });

  it('vite.config.js의 폰트 런타임 캐싱은 CacheFirst에 opaque 응답(status: 0)을 허용하지 않아야 한다', () => {
    const viteConfigText = readViteConfig();
    const webfontsBlock =
      viteConfigText.split(/cacheName:\s*['"]google-fonts-webfonts['"]/)[1]?.split(/\}\s*,?\s*\]/)[0] ?? '';

    expect(webfontsBlock).toContain('cacheableResponse');
    expect(webfontsBlock).toMatch(/statuses:\s*\[\s*200\s*\]/);
    expect(webfontsBlock).not.toMatch(/statuses:\s*\[[^\]]*\b0\b[^\]]*\]/);
  });

  it('빌드된 dist/sw.js가 존재할 경우 모든 CacheFirst 라우트가 opaque 응답(status: 0)을 캐싱하지 않아야 한다', () => {
    const swText = readBuiltSw();
    if (!swText) {
      return;
    }
    const { handlers } = loadBuiltSw(swText);
    const cacheFirstHandlers = handlers.filter((handler) => handler.strategy === 'CacheFirst');

    expect(cacheFirstHandlers.length).toBeGreaterThan(0);
    for (const handler of cacheFirstHandlers) {
      const cacheablePlugin = handler.plugins.find(
        (plugin) => plugin.name === 'CacheableResponsePlugin',
      );
      expect(cacheablePlugin, `${handler.cacheName}에 CacheableResponsePlugin 필요`).toBeDefined();
      expect(cacheablePlugin.options?.statuses).not.toContain(0);
      expect(cacheablePlugin.options?.statuses).toContain(200);
    }
  });
});
