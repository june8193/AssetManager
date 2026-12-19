import { test, expect } from '@playwright/test';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '../../..');
const devDbPath = path.join(rootDir, 'src', 'dev_assets.db');

function assertSecurityHeaders(headers) {
  expect(headers['x-content-type-options']).toBe('nosniff');
  expect(headers['x-frame-options']).toBe('DENY');
  expect(headers['referrer-policy']).toBe('strict-origin-when-cross-origin');
}

function snapshotFileState(filePath) {
  if (!fs.existsSync(filePath)) {
    return { exists: false, size: null, mtimeMs: null, sha256: null };
  }
  const stat = fs.statSync(filePath);
  const hash = crypto.createHash('sha256').update(fs.readFileSync(filePath)).digest('hex');
  return {
    exists: true,
    size: stat.size,
    mtimeMs: stat.mtimeMs,
    sha256: hash,
  };
}

test.describe('단일 포트(FastAPI + dist) 서빙 E2E 검증', () => {
  let beforeDevDb;

  test.beforeAll(() => {
    beforeDevDb = snapshotFileState(devDbPath);
  });

  test.afterAll(() => {
    const afterDevDb = snapshotFileState(devDbPath);
    expect(afterDevDb).toEqual(beforeDevDb);
  });

  test('단일 포트에서 SPA 대시보드·서브라우트·보안 헤더 및 미존재 API 404 JSON을 제공한다', async ({
    page,
    request,
  }) => {
    // 1. 루트 진입 및 보안 헤더 확인
    const rootResponse = await page.goto('/');
    expect(rootResponse).not.toBeNull();
    expect(rootResponse.status()).toBe(200);

    assertSecurityHeaders(rootResponse.headers());

    await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();
    await expect(page.getByText('E2E 종합계좌')).toBeVisible();

    // 2. SPA 클라이언트 라우팅 fallback 확인 (/expenses 직접 이동)
    const spaResponse = await page.goto('/expenses');
    expect(spaResponse).not.toBeNull();
    expect(spaResponse.status()).toBe(200);
    await expect(page.getByRole('heading', { name: '지출 관리' })).toBeVisible();

    // 3. 미존재 /api/* 경로는 HTML이 아닌 404 JSON 반환 확인
    const missingApiResponse = await request.get('/api/nonexistent-e2e-endpoint');
    expect(missingApiResponse.status()).toBe(404);
    expect(missingApiResponse.headers()['content-type']).toContain('application/json');
    expect(await missingApiResponse.json()).toEqual({ detail: 'Not Found' });
    assertSecurityHeaders(missingApiResponse.headers());
  });

  test('단일 포트 프로덕션 빌드에서 version.json 비캐시 헤더와 모바일 설정 수동 업데이트 확인 UI가 동작한다', async ({
    page,
    request,
  }) => {
    // 1. version.json 메타데이터 및 비캐시 헤더 확인
    const versionResponse = await request.get('/version.json');
    expect(versionResponse.status()).toBe(200);
    expect(versionResponse.headers()['cache-control']).toContain('no-cache');
    expect(versionResponse.headers()['cache-control']).toContain('no-store');
    expect(versionResponse.headers()['cache-control']).toContain('must-revalidate');

    const versionPayload = await versionResponse.json();
    expect(typeof versionPayload.version).toBe('string');
    expect(typeof versionPayload.buildId).toBe('string');
    expect(versionPayload.buildId.length).toBeGreaterThan(0);
    expect(typeof versionPayload.builtAt).toBe('string');

    // 2. 모바일 뷰포트로 설정 후 모바일 설정 페이지 진입 및 수동 업데이트 확인 클릭
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/m/settings');
    await expect(page.getByText('앱 정보')).toBeVisible();
    await expect(page.getByText(`v${versionPayload.version}`)).toBeVisible();

    const versionRequestPromise = page.waitForResponse(
      (res) => res.url().includes('/version.json') && res.status() === 200,
    );
    await page.getByRole('button', { name: '업데이트 확인' }).click();
    await versionRequestPromise;

    await expect(page.getByText('최신 버전입니다')).toBeVisible();
  });
});
