import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

// https://vite.dev/config/
const backendPort = process.env.ASSET_MANAGER_BACKEND_PORT || '8000';
const frontendPort = process.env.ASSET_MANAGER_FRONTEND_PORT || '5173';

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

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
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
        runtimeCaching: [
          {
            urlPattern: /\/api\/.*$/,
            handler: 'NetworkFirst',
            options: {
              cacheName: 'api-cache',
              expiration: {
                maxEntries: 100,
                maxAgeSeconds: 86400, // 24시간
              },
              cacheableResponse: {
                statuses: [0, 200],
              },
            },
          },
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
              cacheableResponse: {
                statuses: [0, 200],
              },
            },
          },
        ],
      },
    }),
  ],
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
})
