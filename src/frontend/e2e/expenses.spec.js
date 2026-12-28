import { test, expect } from '@playwright/test';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const hyundaiCardFixture = path.resolve(__dirname, '../../../tests/fixtures/statements/hyundaicard_2608.html');

/**
 * 핵심 사용자 여정 4: 지출 모니터링 대시보드, 명세서 업로드·분류·통계 및 결제수단 관리
 */
test.describe('지출 모니터링 여정', () => {
  test('결제수단을 등록한 뒤 명세서를 업로드·분류·저장하고 통계 및 DB 영속화를 확인한다', async ({ page }) => {
    const institutionName = '현대카드';

    await page.goto('/expenses');
    await expect(page.getByRole('heading', { name: '지출 관리' })).toBeVisible();
    await expect(page.getByRole('heading', { name: /월별 지출 추이/ })).toBeVisible();
    await expect(page.getByRole('heading', { name: '카테고리별 비중' })).toBeVisible();

    // 소유주 필터 전환 확인
    await page.getByRole('button', { name: '장준' }).click();
    await expect(page.getByText('장준 단독 집계 기준')).toBeVisible();
    await page.getByRole('button', { name: '전체', exact: true }).click();
    await expect(page.getByText('가구 전체 집계 기준')).toBeVisible();

    // 1. 결제수단 등록
    await page.getByRole('button', { name: '결제수단 관리' }).click();
    await expect(page.getByRole('heading', { name: '결제수단 관리' })).toBeVisible();

    await page.getByRole('button', { name: '결제수단 추가' }).click();
    await page.getByPlaceholder('예: 현대카드, 카카오뱅크').fill(institutionName);
    await page.getByRole('button', { name: '등록하기' }).click();

    const createdPmRow = page.getByRole('row').filter({ hasText: institutionName });
    await expect(createdPmRow).toBeVisible();
    await page.getByRole('button', { name: '닫기' }).first().click();

    // 2. 명세서 업로드 -> 파싱 미리보기 -> 미분류 항목 카테고리 분류 -> 확정 저장
    await page.getByRole('button', { name: '명세서 업로드' }).click();
    await expect(page.getByRole('heading', { name: '명세서 업로드 및 검토' })).toBeVisible();

    await page.getByLabel('업로드 대상 월').selectOption('2026-08');
    await page.getByLabel('결제수단 선택 (필수)').selectOption({ index: 1 });
    await page.getByLabel('복호화 비밀번호 (선택)').fill('950811');

    const [fileChooser] = await Promise.all([
      page.waitForEvent('filechooser'),
      page.getByText('파일을 드래그하여 놓거나 클릭하여 선택하세요').click(),
    ]);
    await fileChooser.setFiles(hyundaiCardFixture);

    await page.getByRole('button', { name: '미리보기 파싱' }).click();
    await expect(page.getByRole('heading', { name: '명세서 거래 미리보기 및 확정' })).toBeVisible();
    await expect(page.getByRole('button', { name: '확정 및 저장' })).toBeVisible();

    // 미분류 항목이 존재하면 첫 번째 시드 카테고리로 분류
    const categorySelects = page.getByRole('table').getByRole('combobox');
    const selectCount = await categorySelects.count();
    for (let i = 0; i < selectCount; i++) {
      const sel = categorySelects.nth(i);
      if ((await sel.isEnabled()) && (await sel.inputValue()) === '') {
        await sel.selectOption({ index: 1 });
      }
    }

    await page.getByRole('button', { name: '확정 및 저장' }).click();
    await expect(page.getByRole('heading', { name: '명세서 거래 미리보기 및 확정' })).toHaveCount(0);

    // 3. 새로고침 후 거래 내역 및 결제수단 DB 영속화 확인
    await page.reload();
    await expect(page.getByRole('heading', { name: '지출 관리' })).toBeVisible();
    await expect(page.getByRole('table').getByRole('row').nth(1)).toBeVisible();

    // 4. 테스트 데이터 정리 (업로드된 거래 삭제 및 결제수단 삭제)
    await page.getByRole('button', { name: '현재 조건 전체 삭제' }).click();
    const clearDialog = page.getByTestId('confirm-dialog');
    await expect(clearDialog).toBeVisible();
    await clearDialog.getByRole('button', { name: '삭제' }).click();
    await expect(clearDialog).not.toBeVisible();

    await page.getByRole('button', { name: '결제수단 관리' }).click();
    const persistedPmRow = page.getByRole('row').filter({ hasText: institutionName });
    await expect(persistedPmRow).toBeVisible();
    await persistedPmRow.getByRole('button', { name: /삭제/ }).click();
    const pmDeleteDialog = page.getByTestId('confirm-dialog');
    await expect(pmDeleteDialog).toBeVisible();
    await pmDeleteDialog.getByRole('button', { name: '삭제' }).click();
    await expect(pmDeleteDialog).not.toBeVisible();
    await expect(persistedPmRow).toHaveCount(0);
  });
});
