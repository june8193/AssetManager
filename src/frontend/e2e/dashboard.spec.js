import { test, expect } from '@playwright/test';

/**
 * 핵심 사용자 여정 1: 데스크톱 대시보드 조회 및 실시간 시세 새로고침
 */
test.describe('대시보드 조회 및 시세 갱신 여정', () => {
  test('총 평가자산, 적용 환율, 계좌 현황, 자산 비중을 렌더링하고 시세를 새로고침한다', async ({ page }) => {
    await page.goto('/');

    await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();
    await expect(page.getByTestId('dashboard-kpi-strip')).toBeVisible();
    await expect(page.getByText('총 평가 자산')).toBeVisible();
    await expect(page.getByText('적용 환율 (USD/KRW)')).toBeVisible();
    await expect(page.getByText('1,350')).toBeVisible();
    await expect(page.getByText('E2E 종합계좌')).toBeVisible();

    await expect(page.getByRole('heading', { name: '자산 비중' })).toBeVisible();

    const refreshButton = page.getByRole('button', { name: '실시간 시세 새로고침' });
    await expect(refreshButton).toBeEnabled();
    await refreshButton.click();

    await expect(refreshButton).toBeEnabled();
    await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();
  });
});
