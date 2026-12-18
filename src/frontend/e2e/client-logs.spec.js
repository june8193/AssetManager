import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '../../..');

test.describe('클라이언트(PWA) 로그 수집 및 시스템 로그 뷰어 E2E', () => {
  test('전역 에러 및 PWA 진단 이벤트가 client-pwa.log에 기록되고 시스템 로그 뷰어에서 조회·필터링된다', async ({ page }) => {
    const marker = `E2E_CLIENT_ERR_${Date.now()}`;

    await page.goto('/');
    await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();

    // 의도적 전역 JS 에러 및 미처리 Promise 거부 발생
    await page.evaluate((errMarker) => {
      window.dispatchEvent(
        new ErrorEvent('error', {
          message: errMarker,
          filename: 'e2e-trigger.js',
          lineno: 10,
          colno: 5,
          error: new Error(errMarker),
        }),
      );
      void Promise.reject(new Error(`${errMarker}_REJECTION`));
    }, marker);

    // ERROR 빠른 플러시(300ms) 및 서버 기록 대기
    await page.waitForTimeout(1200);

    // 시스템 로그 뷰어로 이동
    await page.goto('/system/logs');
    await expect(page.getByRole('heading', { name: /시스템 로그/i })).toBeVisible();

    // client-pwa.log 선택
    const fileSelect = page.locator('select').first();
    await expect(fileSelect).toBeVisible();
    await expect(fileSelect.locator('option', { hasText: 'client-pwa.log' })).toHaveCount(1);
    await fileSelect.selectOption('client-pwa.log');

    // 로그 라인 로드 대기 및 확인
    await expect(page.getByText(marker).first()).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(`${marker}_REJECTION`).first()).toBeVisible({ timeout: 10000 });

    // 키워드 필터링 검증
    const searchInput = page.getByPlaceholder(/검색|키워드/i);
    if (await searchInput.count()) {
      await searchInput.fill(marker);
      await searchInput.press('Enter');
      await expect(page.getByText(marker).first()).toBeVisible();
    }

    // 스크린샷 저장
    const now = new Date();
    const stamp = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}_${String(now.getHours()).padStart(2, '0')}${String(now.getMinutes()).padStart(2, '0')}${String(now.getSeconds()).padStart(2, '0')}`;
    const screenshotDir = path.join(rootDir, 'screenshots', `${stamp}_client_pwa_logs`);
    fs.mkdirSync(screenshotDir, { recursive: true });
    await page.screenshot({
      path: path.join(screenshotDir, 'system_log_viewer_client_pwa.png'),
      fullPage: true,
    });
  });
});
