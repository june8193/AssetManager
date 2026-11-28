import { test, expect } from '@playwright/test';

/**
 * 핵심 사용자 여정 3: 스냅샷 5단계 위저드 정산 및 저장
 */
test.describe('스냅샷 5단계 위저드 여정', () => {
  test('기본정보 확인부터 증권 계좌 정산 및 최종 스냅샷 저장까지 완료한다', async ({ page }) => {
    page.on('dialog', (dialog) => dialog.accept());

    await page.goto('/db/snapshots/new');
    await expect(page.getByRole('heading', { name: '신규 스냅샷 생성' })).toBeVisible();

    // 1단계: 기본 정보 및 은행 계좌 선택 (시드 은행 계좌가 없으므로 확인 후 3단계로 이동)
    await expect(page.getByRole('heading', { name: '기본 정보 및 은행 계좌 선택' })).toBeVisible();
    await page.getByRole('button', { name: '다음' }).click();

    // 3단계: 증권 계좌 선택
    await expect(page.getByRole('heading', { name: '증권 계좌 선택' })).toBeVisible();
    const brokerageCheckbox = page.getByRole('checkbox', { name: '999-0001-01 선택' });
    await expect(brokerageCheckbox).toBeVisible();
    if (!(await brokerageCheckbox.isChecked())) {
      await brokerageCheckbox.check();
    }
    await page.getByRole('button', { name: '다음' }).click();

    // 4단계: 증권사 상세 정보 입력 및 정산 계산/확정
    await expect(page.getByRole('heading', { name: '증권사 상세 정보 입력' })).toBeVisible();
    await page.getByRole('button', { name: '동일 적용 →' }).first().click();
    await page.getByRole('button', { name: '정산 결과 계산하기' }).click();

    await expect(page.getByRole('heading', { name: '계산 결과' })).toBeVisible();
    await page.getByRole('button', { name: '이 결과로 확정' }).click();
    await expect(page.getByRole('heading', { name: '정산 결과 확정 완료' })).toBeVisible();

    await page.getByRole('button', { name: '다음' }).click();

    // 5단계: 최종 확인 및 저장
    await expect(page.getByText('모든 계좌 정산 완료')).toBeVisible();
    await page.getByRole('button', { name: '저장하기' }).click();

    // 저장 완료 후 DB 관리 페이지로 이동 및 스냅샷 탭 확인
    await expect(page).toHaveURL(/\/db$/);
    await page.getByRole('button', { name: '스냅샷' }).click();
    await expect(page.getByText('E2E 종합계좌')).toBeVisible();
  });
});
