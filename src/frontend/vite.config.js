import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

// https://vite.dev/config/
const currentDir = path.dirname(fileURLToPath(import.meta.url));
const backendPort = process.env.ASSET_MANAGER_BACKEND_PORT || '8000';
const frontendPort = process.env.ASSET_MANAGER_FRONTEND_PORT || '5173';

function resolveAppVersion() {
  const envVersion = process.env.VITE_APP_VERSION?.trim();
  if (envVersion) {
    return envVersion;
  }
  try {
    const pyprojectPath = path.resolve(currentDir, '../../pyproject.toml');
    if (fs.existsSync(pyprojectPath)) {
      const content = fs.readFileSync(pyprojectPath, 'utf-8');
      const match = content.match(/^version\s*=\s*["']([^"']+)["']/m);
      if (match?.[1]) {
        return match[1].trim();
      }
    }
  } catch {
    // pyproject.toml 읽기 실패 시 기본 버전 폴백
  }
  return '0.0.0';
}

function createBuildVersionPlugin(buildMetadata) {
  return {
    name: 'emit-build-version-metadata',
    apply: 'build',
    generateBundle() {
      this.emitFile({
        type: 'asset',
        fileName: 'version.json',
        source: JSON.stringify(buildMetadata, null, 2),
      });
    },
  };
}

const sharedAllowedHosts = ['.ts.net'];
const sharedProxy = {
  '/api': {
    target: `http://localhost:${backendPort}`,
    changeOrigin: true,
  },
  '/ws': {
    target: `ws://localhost:${backendPort}`,
    ws: true,
  },
};

// 백엔드 전용 경로(api, oauth, mcp, .well-known)와 분리된 정적 매뉴얼(/guide)은 SPA fallback에서 제외
export const navigateFallbackDenylist = [
  /^\/(?:api|oauth|mcp|\.well-known|guide)(?:\/|\?|$)/,
];

/**
 * 핵심 벤더 라이브러리를 별도 청크로 분리하여 초기 엔트리 번들 크기와 캐시 효율을 개선합니다.
 * Rolldown codeSplitting 그룹 우선순위를 명시해 React 코어가 다른 벤더 청크로 끌려가지 않도록 보호합니다.
 */
const vendorChunkGroups = [
  {
    name: 'vendor-react',
    test: /[\\/]node_modules[\\/](?:react|react-dom|scheduler|react-router|react-router-dom)[\\/]/,
    priority: 30,
  },
  {
    name: 'vendor-recharts',
    test: /[\\/]node_modules[\\/](?:recharts|d3-[^\\/]+|victory-vendor)[\\/]/,
    priority: 20,
  },
  {
    name: 'vendor-motion',
    test: /[\\/]node_modules[\\/](?:framer-motion|motion-dom|motion-utils)[\\/]/,
    priority: 10,
  },
];

export default defineConfig(() => {
  const buildMetadata = {
    version: resolveAppVersion(),
    buildId: crypto.randomUUID(),
    builtAt: new Date().toISOString(),
  };

  return {
    define: {
      'import.meta.env.VITE_APP_VERSION': JSON.stringify(buildMetadata.version),
      'import.meta.env.VITE_APP_BUILD_ID': JSON.stringify(buildMetadata.buildId),
      'import.meta.env.VITE_APP_BUILT_AT': JSON.stringify(buildMetadata.builtAt),
    },
    plugins: [
      react(),
      createBuildVersionPlugin(buildMetadata),
      VitePWA({
      registerType: 'prompt',
      includeAssets: [
        'favicon.svg',
        'apple-touch-icon.svg',
        'apple-touch-icon.png',
        'icons.svg',
        'pwa-192x192.svg',
        'pwa-512x512.svg',
        'pwa-192x192.png',
        'pwa-512x512.png',
      ],
      manifest: {
        name: 'AssetManager',
        short_name: 'AssetManager',
        description: 'AssetManager - 개인 자산 관리 시스템',
        theme_color: '#ffffff',
        background_color: '#f2f4f6',
        display: 'standalone',
        orientation: 'portrait',
        icons: [
          {
            src: '/pwa-192x192.png',
            sizes: '192x192',
            type: 'image/png',
          },
          {
            src: '/pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
          },
          {
            src: '/pwa-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any maskable',
          },
          {
            src: '/pwa-192x192.svg',
            sizes: '192x192',
            type: 'image/svg+xml',
          },
          {
            src: '/pwa-512x512.svg',
            sizes: '512x512',
            type: 'image/svg+xml',
          },
          {
            src: '/pwa-512x512.svg',
            sizes: '512x512',
            type: 'image/svg+xml',
            purpose: 'any maskable',
          },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,ico,woff,woff2}'],
        // /guide MPA 엔트리, 스크린샷 및 OG 이미지는 서버 응답 헤더(no-cache, X-Robots-Tag)를 우회하거나 본 앱 프리캐시를 키우지 않도록 제외
        globIgnores: ['guide/**', 'guide-shots/**', 'og-guide.png', 'assets/guide-*.{js,css}'],
        navigateFallbackDenylist,
        runtimeCaching: [
          {
            urlPattern: /^https:\/\/fonts\.googleapis\.com\/.*/i,
            handler: 'StaleWhileRevalidate',
            options: {
              cacheName: 'google-fonts-stylesheets',
            },
          },
          {
            urlPattern: /^https:\/\/fonts\.gstatic\.com\/.*/i,
            handler: 'CacheFirst',
            options: {
              cacheName: 'google-fonts-webfonts',
              expiration: {
                maxEntries: 30,
                maxAgeSeconds: 60 * 60 * 24 * 365, // 1년
              },
              // opaque 응답(status: 0) 저장 방지 — CORS 폰트(200) 응답만 캐시
              cacheableResponse: {
                statuses: [200],
              },
            },
          },
        ],
      },
    }),
  ],
  build: {
    rolldownOptions: {
      input: {
        main: path.resolve(currentDir, 'index.html'),
        guide: path.resolve(currentDir, 'guide/index.html'),
      },
      output: {
        codeSplitting: {
          groups: vendorChunkGroups,
        },
      },
    },
  },
  server: {
    port: parseInt(frontendPort),
    allowedHosts: sharedAllowedHosts,
    proxy: sharedProxy,
  },
  preview: {
    port: parseInt(frontendPort),
    allowedHosts: sharedAllowedHosts,
    proxy: sharedProxy,
  },
  test: {
    environment: 'happy-dom',
    environmentMatchGlobs: [
      ['src/services/**', 'node'],
      ['src/utils/**', 'node'],
    ],
    globals: true,
    setupFiles: './src/test/setup.js',
    css: false,
    pool: 'forks',
    exclude: ['node_modules/**', 'dist/**', 'e2e/**'],
  },
  };
})
