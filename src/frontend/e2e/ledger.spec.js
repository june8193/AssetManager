import { test, expect } from '@playwright/test';

/**
 * 핵심 사용자 여정 2: 원장 거래 등록, 수정, DB 영속화 및 삭제
 */
test.describe('원장 거래 관리 여정', () => {
  test('신규 입금 거래를 등록·수정하고 새로고침 후 DB 영속화를 확인한 뒤 삭제한다', async ({ page }) => {
    const uniqueMemo = `E2E 원장 테스트 입금 ${Date.now()}`;
    const updatedMemo = `${uniqueMemo} 수정됨`;

    await page.goto('/db');
    await expect(page.getByRole('heading', { name: '마스터 관리' })).toBeVisible();

    await page.getByRole('button', { name: '거래 내역' }).click();
    await expect(page.getByRole('heading', { name: '신규 거래 다중 입력' })).toBeVisible();

    const memoInput = page.getByPlaceholder('메모 입력 (Enter: 행 추가)');
    await expect(memoInput).toBeVisible();

    // 기본 행을 입금(DEPOSIT)으로 선택하면 금액 전용 입력 모드: 수량/단가는 '-' 표시, 총액 1칸만 입력
    const draftRow = page.getByRole('row').filter({ has: memoInput });
    await draftRow.getByTestId('draft-type-select-0').selectOption('DEPOSIT');
    await expect(draftRow.getByTestId('draft-quantity-dash-0')).toHaveText('-');
    await expect(draftRow.getByTestId('draft-price-dash-0')).toHaveText('-');
    await draftRow.getByTestId('draft-total-input-0').fill('100000');
    await memoInput.fill(uniqueMemo);

    await page.getByRole('button', { name: /일괄 등록/ }).click();

    const createdRow = page.getByRole('row').filter({ hasText: uniqueMemo });
    await expect(createdRow).toBeVisible();

    // 거래 수정 및 새로고침 후 수정 내용 DB 영속화 검증
    await createdRow.getByRole('button', { name: '수정' }).click();
    const inlineMemoInput = page.getByPlaceholder('메모 입력', { exact: true });
    await expect(inlineMemoInput).toBeVisible();
    await inlineMemoInput.fill(updatedMemo);
    await page.getByRole('button', { name: '인라인 저장' }).click();

    const updatedRow = page.getByRole('row').filter({ hasText: updatedMemo });
    await expect(updatedRow).toBeVisible();

    await page.reload();
    await page.getByRole('button', { name: '거래 내역' }).click();
    const persistedRow = page.getByRole('row').filter({ hasText: updatedMemo });
    await expect(persistedRow).toBeVisible();

    // 테스트 데이터 정리 (삭제)
    await persistedRow.getByRole('button', { name: '삭제' }).click();
    const deleteDialog = page.getByTestId('confirm-dialog');
    await expect(deleteDialog).toBeVisible();
    await deleteDialog.getByRole('button', { name: '삭제' }).click();
    await expect(deleteDialog).not.toBeVisible();
    await expect(persistedRow).toHaveCount(0);
  });

  test('비현금 종목 배당(INTEREST)을 단독 금액 입력으로 등록하고 새로고침 후 영속화를 확인한 뒤 삭제한다', async ({ page }) => {
    const uniqueMemo = `E2E 삼성전자 배당 ${Date.now()}`;

    await page.goto('/db');
    await page.getByRole('button', { name: '거래 내역' }).click();
    await expect(page.getByRole('heading', { name: '신규 거래 다중 입력' })).toBeVisible();

    const typeSelect = page.getByTestId('draft-type-select-0');
    await typeSelect.selectOption('INTEREST');
    await expect(typeSelect.locator('option[value="DIVIDEND"]')).toHaveCount(0);

    const assetSelect = page.getByTestId('draft-asset-select-0');
    await assetSelect.selectOption({ label: '005930 (삼성전자)' });

    await expect(page.getByTestId('draft-quantity-dash-0')).toHaveText('-');
    await expect(page.getByTestId('draft-price-dash-0')).toHaveText('-');

    await page.getByTestId('draft-total-input-0').fill('125000');
    await expect(page.getByTestId('draft-total-korean-0')).toContainText('12만 5,000원');
    await page.getByTestId('draft-memo-input-0').fill(uniqueMemo);

    await page.getByRole('button', { name: /일괄 등록/ }).click();

    const createdRow = page.getByRole('row').filter({ hasText: uniqueMemo });
    await expect(createdRow).toBeVisible();
    await expect(createdRow).toContainText('삼성전자');

    await page.reload();
    await page.getByRole('button', { name: '거래 내역' }).click();
    const persistedRow = page.getByRole('row').filter({ hasText: uniqueMemo });
    await expect(persistedRow).toBeVisible();

    // 테스트 데이터 정리 (삭제)
    await persistedRow.getByRole('button', { name: '삭제' }).click();
    const deleteDialog = page.getByTestId('confirm-dialog');
    await expect(deleteDialog).toBeVisible();
    await deleteDialog.getByRole('button', { name: '삭제' }).click();
    await expect(deleteDialog).not.toBeVisible();
    await expect(persistedRow).toHaveCount(0);
  });
});
