import { test, expect } from '@playwright/test';

/**
 * 핵심 사용자 여정 3: 스냅샷 5단계 위저드 정산 및 저장
 */
test.describe('스냅샷 5단계 위저드 여정', () => {
  test('기본정보 확인부터 증권 계좌 정산 및 최종 스냅샷 저장까지 완료한다', async ({ page }) => {
    page.on('dialog', (dialog) => dialog.accept());

    await page.goto('/db/snapshots/new');
    await expect(page.getByRole('heading', { name: '스냅샷 생성' })).toBeVisible();

    const progressNav = page.getByRole('navigation', { name: '스냅샷 생성 단계' });
    await expect(progressNav).toBeVisible();
    await expect(progressNav.locator('ol > li[aria-current="step"]')).toHaveCount(1);
    await expect(progressNav.locator('ol > li').nth(0)).toHaveAttribute('aria-current', 'step');

    // 1단계: 기본 정보 및 은행 계좌 선택 (시드 은행 계좌가 없으므로 Confirm 모달에서 건너뛰기 후 3단계로 이동)
    await expect(page.getByRole('heading', { name: '기본 정보 및 은행 계좌 선택' })).toBeVisible();
    await page.getByRole('button', { name: '다음' }).click();
    const skipDialog = page.getByTestId('confirm-dialog');
    await expect(skipDialog).toBeVisible();
    await skipDialog.getByRole('button', { name: '건너뛰기' }).click();
    await expect(skipDialog).not.toBeVisible();

    // 3단계: 증권 계좌 선택 (단계 전환 시 새 단계 제목으로 포커스 이동 및 진행바 갱신)
    const step3Heading = page.getByRole('heading', { name: '증권 계좌 선택' });
    await expect(step3Heading).toBeVisible();
    await expect(step3Heading).toBeFocused();
    await expect(progressNav.locator('ol > li').nth(2)).toHaveAttribute('aria-current', 'step');
    const brokerageCheckbox = page.getByRole('checkbox', { name: '999-0001-01 선택' });
    await expect(brokerageCheckbox).toBeVisible();
    if (!(await brokerageCheckbox.isChecked())) {
      await brokerageCheckbox.check();
    }
    await page.getByRole('button', { name: '다음' }).click();

    // 4단계: 증권사 상세 정보 입력 (PageShell max-w-7xl 확장 확인 및 전 거래 유형 입력·예상 예수금 대조)
    const step4Heading = page.getByRole('heading', { name: '증권사 상세 정보 입력' });
    await expect(step4Heading).toBeVisible();
    await expect(step4Heading).toBeFocused();
    await expect(progressNav.locator('ol > li').nth(3)).toHaveAttribute('aria-current', 'step');
    await expect(page.getByTestId('snapshot-wizard-page')).toHaveClass(/max-w-7xl/);

    // 1) 신규 BUY (삼성전자 2주 × 70,000 = 140,000원)
    const addTxButton = page.getByRole('button', { name: '신규 거래 추가' });
    await addTxButton.click();
    await page.getByLabel('거래 유형').nth(0).selectOption('BUY');
    await page.getByLabel('종목/자산').nth(0).selectOption({ label: '삼성전자 (005930)' });
    await page.getByLabel('수량').nth(0).fill('2');
    await page.getByLabel('단가').nth(0).fill('70000');
    await expect(page.getByLabel('총액').nth(0)).toHaveValue('140,000');
    await page.getByLabel('메모').nth(0).fill('E2E 신규 매수');

    // 2) 신규 INTEREST (삼성전자 배당 50,000원)
    await addTxButton.click();
    await page.getByLabel('거래 유형').nth(1).selectOption('INTEREST');
    await page.getByLabel('종목/자산').nth(1).selectOption({ label: '삼성전자 (005930)' });
    await page.getByLabel('금액').nth(0).fill('50000');
    await page.getByLabel('메모').nth(1).fill('E2E 배당금');

    // 3) 신규 TAX (삼성전자 배당세 7,700원)
    await addTxButton.click();
    await page.getByLabel('거래 유형').nth(2).selectOption('TAX');
    await page.getByLabel('종목/자산').nth(2).selectOption({ label: '삼성전자 (005930)' });
    await page.getByLabel('금액').nth(1).fill('7700');
    await page.getByLabel('메모').nth(2).fill('E2E 배당세');

    // 4) 신규 EXCHANGE (KRW -> USD: 도착 $100 × 1,350 = 지불 135,000원)
    await addTxButton.click();
    await page.getByLabel('거래 유형').nth(3).selectOption('EXCHANGE');
    await page.getByLabel('종목/자산').nth(3).selectOption({ label: '원화예수금 (KRW)' });
    await page.getByLabel('환전 도착 통화').selectOption({ label: '달러예수금 (USD)' });
    await page.getByLabel('도착 수량').fill('100');
    await page.getByLabel('환율').fill('1350');
    await expect(page.getByLabel('지불 총액')).toHaveValue('135,000');
    await page.getByLabel('메모').nth(3).fill('E2E 환전');

    // 예상 예수금 대조 카드 실시간 반영 확인:
    // KRW: 10,000,000 - 140,000 + 50,000 - 7,700 - 135,000 = 9,767,300원
    // USD: $100.00
    await expect(page.getByText('9,767,300원', { exact: true })).toBeVisible();
    await expect(page.getByText('$100.00', { exact: true })).toBeVisible();

    const applySameButtons = page.getByRole('button', { name: '동일 적용 →' });
    await applySameButtons.nth(0).click();
    await applySameButtons.nth(1).click();
    await page.getByRole('button', { name: '정산 결과 계산하기' }).click();

    await expect(page.getByRole('heading', { name: '계산 결과' })).toBeVisible();
    await page.getByRole('button', { name: '이 결과로 확정' }).click();
    await expect(page.getByRole('heading', { name: '정산 결과 확정 완료' })).toBeVisible();

    await page.getByRole('button', { name: '다음' }).click();

    // 5단계: 최종 확인 및 저장
    const step5Heading = page.getByRole('heading', { name: '모든 계좌 정산 완료' });
    await expect(step5Heading).toBeVisible();
    await expect(step5Heading).toBeFocused();
    await expect(progressNav.locator('ol > li').nth(4)).toHaveAttribute('aria-current', 'step');
    await page.getByRole('button', { name: '저장하기' }).click();

    // 저장 완료 후 DB 관리 페이지로 이동 및 스냅샷 탭 확인
    await expect(page).toHaveURL(/\/db$/);
    await page.getByRole('button', { name: '스냅샷' }).click();
    await expect(page.getByText('E2E 종합계좌')).toBeVisible();
  });
});
