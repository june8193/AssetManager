import { test, expect } from '@playwright/test';

/**
 * 핵심 사용자 여정 6: 모바일 주요 화면 하단 탭 탐색, 마스킹 토글 및 경로 가드
 */
test.describe('모바일 주요 화면 여정', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('모바일 5대 탭, 환경 설정, 금액 마스킹 및 데스크톱 경로 리다이렉트를 검증한다', async ({ page }) => {
    await page.goto('/');

    await expect(page.getByRole('heading', { name: '자산 현황' })).toBeVisible();
    const bottomNav = page.getByRole('navigation', { name: '모바일 하단 메뉴' });
    await expect(bottomNav).toBeVisible();

    // 5대 하단 탭 순회
    await bottomNav.getByRole('link', { name: '자산' }).click();
    await expect(page).toHaveURL(/\/m\/assets$/);
    await expect(page.getByRole('heading', { name: '보유 자산' })).toBeVisible();

    await bottomNav.getByRole('link', { name: '지출' }).click();
    await expect(page).toHaveURL(/\/m\/expenses$/);
    await expect(page.getByRole('heading', { name: '지출 관리' })).toBeVisible();

    await bottomNav.getByRole('link', { name: '시장' }).click();
    await expect(page).toHaveURL(/\/m\/market$/);
    await expect(page.getByRole('heading', { name: '시장 지수' })).toBeVisible();

    await bottomNav.getByRole('link', { name: '관리' }).click();
    await expect(page).toHaveURL(/\/m\/ratios$/);
    await expect(page.getByRole('heading', { name: '포트폴리오 관리' })).toBeVisible();

    await bottomNav.getByRole('link', { name: '홈' }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole('heading', { name: '자산 현황' })).toBeVisible();

    // 금액 마스킹 토글
    await page.getByRole('button', { name: '금액 마스킹 적용' }).click();
    await expect(page.getByRole('button', { name: '금액 마스킹 해제' })).toBeVisible();
    await page.getByRole('button', { name: '금액 마스킹 해제' }).click();

    // 환경 설정 페이지 이동
    await page.getByRole('link', { name: '환경 설정' }).click();
    await expect(page).toHaveURL(/\/m\/settings$/);
    await expect(page.getByRole('heading', { name: '환경 설정' })).toBeVisible();

    // 데스크톱 전용 경로(/db) 접근 시 모바일 루트(/)로 리다이렉트
    await page.goto('/db');
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole('heading', { name: '자산 현황' })).toBeVisible();
  });
});
