import { test, expect } from '@playwright/test';

/**
 * 핵심 사용자 여정 2: 원장 거래 등록, 수정, DB 영속화 및 삭제
 */
test.describe('원장 거래 관리 여정', () => {
  test('신규 입금 거래를 등록·수정하고 새로고침 후 DB 영속화를 확인한 뒤 삭제한다', async ({ page }) => {
    const uniqueMemo = `E2E 원장 테스트 입금 ${Date.now()}`;
    const updatedMemo = `${uniqueMemo} 수정됨`;

    await page.goto('/db');
    await expect(page.getByRole('heading', { name: '데이터베이스 관리' })).toBeVisible();

    await page.getByRole('button', { name: '거래 내역' }).click();
    await expect(page.getByRole('heading', { name: '신규 거래 다중 입력' })).toBeVisible();

    const memoInput = page.getByPlaceholder('메모 입력 (Enter: 행 추가)');
    await expect(memoInput).toBeVisible();

    // 기본 행(첫 번째 계좌, KRW 현금, DEPOSIT)에 수량과 고유 메모 입력
    const draftRow = page.getByRole('row').filter({ has: memoInput });
    const textboxes = draftRow.getByRole('textbox');
    // textboxes: [0]=transaction_date, [1]=quantity, [2]=price, [3]=total_amount, [4]=memo
    await textboxes.nth(1).fill('100000');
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
    page.once('dialog', (dialog) => dialog.accept());
    await persistedRow.getByRole('button', { name: '삭제' }).click();
    await expect(persistedRow).toHaveCount(0);
  });
});
