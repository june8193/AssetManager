import { test, expect } from '@playwright/test';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '../../..');
const devDbPath = path.join(rootDir, 'src', 'dev_assets.db');
const e2eDbPath = path.join(rootDir, '.e2e', 'e2e_assets.db');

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

test.describe('격리 DB 기반 공식 E2E 스모크 테스트', () => {
  let beforeDevDb;

  test.beforeAll(() => {
    beforeDevDb = snapshotFileState(devDbPath);
  });

  test.afterAll(() => {
    const afterDevDb = snapshotFileState(devDbPath);
    expect(afterDevDb).toEqual(beforeDevDb);
  });

  test('격리된 e2e_assets.db와 FakeMarketAdapter로 대시보드를 렌더링한다', async ({ page }) => {
    expect(fs.existsSync(e2eDbPath)).toBe(true);

    await page.goto('/');

    await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();
    await expect(page.getByText('E2E 종합계좌')).toBeVisible();
    await expect(page.getByText('1,350')).toBeVisible();
  });
});
