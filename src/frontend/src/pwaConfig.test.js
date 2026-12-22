import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import { describe, expect, it } from 'vitest';
import { navigateFallbackDenylist } from '../vite.config.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, '..');

const EXCLUDED_BACKEND_PATHS = [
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
];

const SPA_FALLBACK_PATHS = [
  '/',
  '/expenses',
  '/m/settings',
  '/api-guide',
  '/oauth-helper',
  '/mcp-status',
];

function loadBuiltSwDenylist(swText) {
  let capturedDenylist = [];
  const workboxStub = {
    precacheAndRoute: () => {},
    cleanupOutdatedCaches: () => {},
    createHandlerBoundToURL: () => () => {},
    NavigationRoute: class {
      constructor(_handler, options) {
        capturedDenylist = options?.denylist ?? [];
      }
    },
    registerRoute: () => {},
    StaleWhileRevalidate: class {},
    CacheFirst: class {},
    ExpirationPlugin: class {},
    CacheableResponsePlugin: class {},
  };
  const define = (_deps, factory) => factory(workboxStub);
  vm.runInNewContext(swText, {
    define,
    self: { define, addEventListener: () => {} },
  });
  return capturedDenylist;
}

function assertDenylistMatchesExpectedPaths(regexps) {
  expect(regexps.length).toBeGreaterThan(0);

  for (const excludedPath of EXCLUDED_BACKEND_PATHS) {
    const matched = regexps.some((regex) => regex.test(excludedPath));
    expect(matched, `백엔드 경로가 denylist에서 제외되지 않음: ${excludedPath}`).toBe(true);
  }

  for (const spaPath of SPA_FALLBACK_PATHS) {
    const matched = regexps.some((regex) => regex.test(spaPath));
    expect(matched, `SPA 경로가 denylist에 잘못 포함됨: ${spaPath}`).toBe(false);
  }
}

describe('PWA Workbox 보안 설정', () => {
  it('vite.config.js에서 /api/ 런타임 캐시(api-cache)가 제거되어 있어야 한다', () => {
    const viteConfigText = fs.readFileSync(path.join(frontendRoot, 'vite.config.js'), 'utf-8');

    expect(viteConfigText).not.toContain('api-cache');
    expect(viteConfigText).not.toMatch(/\/api\/\.\*\$/);
    // Google Fonts 정적 캐시는 유지
    expect(viteConfigText).toContain('google-fonts-stylesheets');
    expect(viteConfigText).toContain('google-fonts-webfonts');
  });

  it('빌드된 dist/sw.js가 존재할 경우 api-cache 런타임 캐시가 포함되지 않아야 한다', () => {
    const swPath = path.join(frontendRoot, 'dist', 'sw.js');
    if (!fs.existsSync(swPath)) {
      return;
    }
    const swText = fs.readFileSync(swPath, 'utf-8');
    expect(swText).not.toContain('api-cache');
  });

  it('vite.config.js의 navigateFallbackDenylist가 백엔드 전용 경로만 제외해야 한다', () => {
    const viteConfigText = fs.readFileSync(path.join(frontendRoot, 'vite.config.js'), 'utf-8');
    const workboxBlock =
      viteConfigText.split(/\bworkbox:\s*\{/)[1]?.split(/\b(?:server|preview|test):\s*\{/)[0] ?? '';

    expect(workboxBlock).toMatch(/^\s*navigateFallbackDenylist\s*,/m);
    assertDenylistMatchesExpectedPaths(navigateFallbackDenylist);
  });

  it('빌드된 dist/sw.js가 존재할 경우 NavigationRoute denylist가 백엔드 전용 경로만 제외해야 한다', () => {
    const swPath = path.join(frontendRoot, 'dist', 'sw.js');
    if (!fs.existsSync(swPath)) {
      return;
    }
    const swText = fs.readFileSync(swPath, 'utf-8');
    const regexps = loadBuiltSwDenylist(swText);

    assertDenylistMatchesExpectedPaths(regexps);
  });
});
