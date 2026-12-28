import { test, expect } from '@playwright/test';

/**
 * 네이티브 <dialog> 모달 top-layer, ::backdrop, Esc/바깥 클릭 닫기, 포커스 복원 및 안전 버튼 autofocus 검증
 */
test.describe('네이티브 <dialog> 핵심 모달 E2E', () => {
  test('스냅샷 재계산 모달이 :modal top-layer로 열리고 Esc/바깥 클릭 닫기 및 트리거 포커스 복원이 동작한다', async ({ page }) => {
    await page.goto('/db');
    await expect(page.getByRole('heading', { name: '데이터베이스 관리' })).toBeVisible();

    await page.getByRole('button', { name: '스냅샷' }).click();
    const triggerBtn = page.getByRole('button', { name: '스냅샷 재계산' });
    await expect(triggerBtn).toBeVisible();

    await triggerBtn.click();
    const dialog = page.getByRole('dialog', { name: '스냅샷 일괄 재계산' });
    await expect(dialog).toBeVisible();

    const modalCheck = await dialog.evaluate((el) => {
      const backdropStyle = getComputedStyle(el, '::backdrop');
      return {
        tagName: el.tagName,
        isModal: el.matches(':modal'),
        hasRoleAttr: el.hasAttribute('role'),
        hasAriaModalAttr: el.hasAttribute('aria-modal'),
        backdropOverflow: backdropStyle.overflow,
        overscroll: getComputedStyle(el).overscrollBehavior,
      };
    });
    expect(modalCheck).toEqual({
      tagName: 'DIALOG',
      isModal: true,
      hasRoleAttr: false,
      hasAriaModalAttr: false,
      backdropOverflow: 'hidden',
      overscroll: 'contain',
    });

    // Esc로 닫힌 뒤 트리거 버튼으로 포커스가 복원되어야 함
    await page.keyboard.press('Escape');
    await expect(dialog).not.toBeVisible();
    await expect(triggerBtn).toBeFocused();

    // 다시 열고 바깥(::backdrop) 클릭 시 closedby="any"로 닫혀야 함
    await triggerBtn.click();
    await expect(dialog).toBeVisible();
    await page.mouse.click(5, 5);
    await expect(dialog).not.toBeVisible();
    await expect(triggerBtn).toBeFocused();
  });

  test('과거 거래 경고 모달은 열릴 때 안전 버튼(취소)에 autofocus되고 Esc로 안전하게 닫힌다', async ({ page }) => {
    await page.route('**/api/db/snapshots/latest', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ latest_date: '2026-12-31' }),
      });
    });

    await page.goto('/db');
    await page.getByRole('button', { name: '거래 내역' }).click();
    await expect(page.getByRole('heading', { name: '신규 거래 다중 입력' })).toBeVisible();

    await page.getByTestId('draft-date-input-0').fill('2026-01-15');
    await page.getByTestId('draft-type-select-0').selectOption('DEPOSIT');
    await page.getByTestId('draft-total-input-0').fill('50000');

    const submitBtn = page.getByRole('button', { name: /일괄 등록/ });
    await submitBtn.click();

    const dialog = page.getByTestId('past-tx-warning-modal');
    await expect(dialog).toBeVisible();

    const isModal = await dialog.evaluate((el) => el.tagName === 'DIALOG' && el.matches(':modal'));
    expect(isModal).toBe(true);

    const cancelBtn = page.getByTestId('past-tx-cancel-btn');
    await expect(cancelBtn).toBeFocused();

    await page.keyboard.press('Escape');
    await expect(dialog).not.toBeVisible();
  });
});

test.describe('모바일 리스크 바텀시트 네이티브 <dialog> E2E', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('모바일 리스크 지표 설명 바텀시트가 하단 네이티브 <dialog>로 열리고 바깥 클릭/Esc로 닫힌다', async ({ page }) => {
    await page.goto('/m/ratios');
    const riskTab = page.getByRole('tab', { name: /리스크/i }).or(page.getByRole('button', { name: /리스크/i }));
    await expect(riskTab.first()).toBeVisible();
    await riskTab.first().click();

    const infoBtn = page.getByRole('button', { name: /설명 보기/i }).first();
    await expect(infoBtn).toBeVisible({ timeout: 15000 });
    await infoBtn.click();

    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();

    const isBottomModal = await dialog.evaluate((el) => {
      const rect = el.getBoundingClientRect();
      return (
        el.tagName === 'DIALOG' &&
        el.matches(':modal') &&
        !el.hasAttribute('role') &&
        !el.hasAttribute('aria-modal') &&
        Math.abs(rect.bottom - window.innerHeight) <= 2
      );
    });
    expect(isBottomModal).toBe(true);

    // 시트 상단 바깥(::backdrop) 클릭 시 닫혀야 함
    await page.mouse.click(195, 20);
    await expect(dialog).not.toBeVisible();
    await expect(infoBtn).toBeFocused();

    // 다시 열고 Esc 키로도 닫히며 트리거 버튼으로 포커스가 복원되어야 함
    await infoBtn.click();
    await expect(dialog).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(dialog).not.toBeVisible();
    await expect(infoBtn).toBeFocused();
  });
});
