import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, '..');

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

  it('vite.config.js에 /api/ 내비게이션 요청을 제외하는 navigateFallbackDenylist가 설정되어 있어야 한다', () => {
    const viteConfigText = fs.readFileSync(path.join(frontendRoot, 'vite.config.js'), 'utf-8');

    expect(viteConfigText).toContain('navigateFallbackDenylist');
    expect(viteConfigText).toContain('/^\\/api\\//');
  });

  it('빌드된 dist/sw.js가 존재할 경우 NavigationRoute denylist에 /api/ 제외 규칙이 포함되어야 한다', () => {
    const swPath = path.join(frontendRoot, 'dist', 'sw.js');
    if (!fs.existsSync(swPath)) {
      return;
    }
    const swText = fs.readFileSync(swPath, 'utf-8');
    expect(swText).toContain('denylist');
    expect(swText).toContain('/^\\/api\\//');
  });
});
