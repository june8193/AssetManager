import { test, expect } from '@playwright/test';

/**
 * 핵심 사용자 여정 5: 자산 비중 점검, 리밸런싱 목표 비중 영속화 및 리스크 진단
 */
test.describe('자산 비중 및 리스크 진단 여정', () => {
  test('계층 드릴다운 탐색 후 목표 비중 저장 영속화와 리스크 진단 화면을 검증한다', async ({ page }) => {
    page.on('dialog', (dialog) => dialog.accept());

    // 1. 자산 비중 점검 및 드릴다운
    await page.goto('/ratios/check');
    await expect(page.getByRole('heading', { name: '자산 비중 점검' })).toBeVisible();

    const stockRow = page.getByRole('button', { name: /주식/ }).first();
    await expect(stockRow).toBeVisible();
    await stockRow.click();
    await expect(page.getByRole('heading', { name: '주식 구성 비중' })).toBeVisible();

    await page.getByRole('button', { name: '전체 보기 (초기화)' }).click();
    await expect(page.getByRole('heading', { name: '전체 자산 구성 비중' })).toBeVisible();

    // 2. 투자 계산기 탭에서 목표 비중 설정·저장 및 새로고침 후 DB 영속화 확인
    await page.getByRole('button', { name: '투자 계산기' }).click();
    await page.getByPlaceholder('0').first().fill('1000000');

    const autoFillButtons = page.getByRole('button', { name: '자동채우기' });
    await expect(autoFillButtons.first()).toBeVisible();
    await autoFillButtons.first().click();

    await expect(page.getByText('100.0% / 100%')).toBeVisible();
    const saveButton = page.getByRole('button', { name: '목표 비중 저장' });
    await expect(saveButton).toBeEnabled();
    await saveButton.click();

    await page.reload();
    await expect(page.getByRole('heading', { name: '자산 비중 점검' })).toBeVisible();
    await page.getByRole('button', { name: '투자 계산기' }).click();
    await expect(page.getByText('100.0% / 100%')).toBeVisible();

    // 3. 리스크 관리(포트폴리오 내재 변동성 진단) 여정
    await page.getByRole('link', { name: '리스크 관리' }).click();
    await expect(page).toHaveURL(/\/performance$/);
    await expect(page.getByRole('heading', { name: '리스크 관리' })).toBeVisible();
    await expect(page.getByText('포트폴리오 내재 변동성').first()).toBeVisible();

    await page.getByRole('button', { name: '새로고침' }).click();
    await expect(page.getByRole('heading', { name: '리스크 관리' })).toBeVisible();
  });
});
