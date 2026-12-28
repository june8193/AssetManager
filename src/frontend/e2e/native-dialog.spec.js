import { test, expect } from '@playwright/test';

/**
 * 네이티브 <dialog> 모달 top-layer, ::backdrop, Esc/바깥 클릭 닫기, 포커스 복원 및 안전 버튼 autofocus 검증
 */
test.describe('네이티브 <dialog> 핵심 모달 E2E', () => {
  test('스냅샷 재계산 모달이 :modal top-layer로 열리고 Esc/바깥 클릭 닫기 및 트리거 포커스 복원이 동작한다', async ({ page }) => {
    await page.goto('/db');
    await expect(page.getByRole('heading', { name: '마스터 관리' })).toBeVisible();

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

test.describe('네이티브 <dialog> 지출 관리 모달 E2E', () => {
  test('결제수단·명세서 업로드·카테고리·규칙 모달이 :modal top-layer로 열리고 Esc/바깥 클릭/취소 및 포커스 복원이 동작한다', async ({ page }) => {
    await page.goto('/expenses');
    await expect(page.getByRole('heading', { name: '지출 관리' })).toBeVisible();

    const assertNativeModal = async (dialog) => {
      const check = await dialog.evaluate((el) => ({
        tagName: el.tagName,
        isModal: el.matches(':modal'),
        hasRoleAttr: el.hasAttribute('role'),
        hasAriaModalAttr: el.hasAttribute('aria-modal'),
      }));
      expect(check).toEqual({
        tagName: 'DIALOG',
        isModal: true,
        hasRoleAttr: false,
        hasAriaModalAttr: false,
      });
    };

    const modalCases = [
      { button: '결제수단 관리', title: '결제수단 관리', closeButton: '닫기' },
      { button: '명세서 업로드', title: '명세서 업로드 및 검토', closeButton: '취소' },
      { button: '카테고리 관리', title: '지출 카테고리 관리', closeButton: '닫기' },
      { button: '자동분류 규칙', title: '자동분류 규칙 관리', closeButton: '닫기' },
    ];

    for (const { button, title, closeButton } of modalCases) {
      const trigger = page.getByRole('button', { name: button });
      await trigger.click();
      const dialog = page.getByRole('dialog', { name: title });
      await expect(dialog).toBeVisible();
      await assertNativeModal(dialog);

      // Esc 닫기 및 포커스 복원
      await page.keyboard.press('Escape');
      await expect(dialog).not.toBeVisible();
      await expect(trigger).toBeFocused();

      // 바깥(::backdrop) 클릭 닫기 및 포커스 복원
      await trigger.click();
      await expect(dialog).toBeVisible();
      await page.mouse.click(5, 5);
      await expect(dialog).not.toBeVisible();
      await expect(trigger).toBeFocused();

      // 닫기/취소 버튼 닫기 및 포커스 복원
      await trigger.click();
      await expect(dialog).toBeVisible();
      await dialog.getByRole('button', { name: closeButton }).first().click();
      await expect(dialog).not.toBeVisible();
      await expect(trigger).toBeFocused();
    }
  });
});

test.describe('네이티브 <dialog> 동적 프리셋·관심종목·시스템 설정 모달 E2E', () => {
  test('동적 리밸런싱 프리셋 저장·수정·삭제 모달이 :modal로 열리고 제출·취소·Esc·안전 버튼 autofocus가 동작한다', async ({ page }) => {
    let presets = [
      {
        id: 1,
        name: '기본 추천 전략',
        description: '기본 설명',
        base_stock_ratio: 60,
        rebalancing_period: 'monthly',
        investment_mode: 'recurring',
        annual_deposit: 20000000,
        period: '5Y',
        is_default: true,
        tiers: [{ tier: 1, dd_threshold: -10, vix_threshold: 25, target_stock_ratio: 75 }],
      },
      {
        id: 2,
        name: '테스트 맞춤 전략',
        description: '기존 설명',
        base_stock_ratio: 70,
        rebalancing_period: 'monthly',
        investment_mode: 'recurring',
        annual_deposit: 10000000,
        period: '5Y',
        is_default: false,
        tiers: [{ tier: 1, dd_threshold: -15, vix_threshold: 28, target_stock_ratio: 85 }],
      },
    ];

    await page.route('**/api/simulation/presets**', async (route) => {
      const req = route.request();
      const method = req.method();
      if (method === 'GET') {
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(presets) });
        return;
      }
      if (method === 'POST') {
        const body = req.postDataJSON();
        const created = { ...body, id: 3, is_default: false };
        presets = [...presets, created];
        await route.fulfill({ status: 201, contentType: 'application/json', body: JSON.stringify(created) });
        return;
      }
      if (method === 'PUT') {
        const id = Number(req.url().split('/').pop());
        const body = req.postDataJSON();
        const updated = { ...presets.find((p) => p.id === id), ...body, id };
        presets = presets.map((p) => (p.id === id ? updated : p));
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(updated) });
        return;
      }
      if (method === 'DELETE') {
        const id = Number(req.url().split('/').pop());
        presets = presets.filter((p) => p.id !== id);
        await route.fulfill({ status: 204 });
        return;
      }
      await route.continue();
    });

    await page.goto('/simulation/asset-allocation');
    await page.getByRole('button', { name: /동적 리밸런싱/ }).click();
    await expect(page.getByRole('combobox', { name: '전략 프리셋 선택' })).toBeVisible();

    // 1. 저장 모달: 열기 -> Esc 닫기 -> 열기 -> 제출
    const saveTrigger = page.getByRole('button', { name: '현재 설정 프리셋 저장' });
    await saveTrigger.click();
    const saveDialog = page.getByRole('dialog', { name: '새 전략 프리셋으로 저장' });
    await expect(saveDialog).toBeVisible();
    expect(await saveDialog.evaluate((el) => el.tagName === 'DIALOG' && el.matches(':modal'))).toBe(true);
    await page.keyboard.press('Escape');
    await expect(saveDialog).not.toBeVisible();
    await expect(saveTrigger).toBeFocused();

    await saveTrigger.click();
    await saveDialog.getByLabel('새 프리셋 명칭').fill('E2E 신규 전략');
    await saveDialog.getByRole('button', { name: '저장하기' }).click();
    await expect(saveDialog).not.toBeVisible();

    // 2. 수정 모달: 커스텀 프리셋 선택 -> 열기 -> 수정 제출
    await page.getByRole('combobox', { name: '전략 프리셋 선택' }).selectOption('2');
    const editTrigger = page.getByRole('button', { name: '현재 프리셋 수정' });
    await editTrigger.click();
    const editDialog = page.getByRole('dialog', { name: '전략 프리셋 수정' });
    await expect(editDialog).toBeVisible();
    await editDialog.getByLabel('수정할 프리셋 명칭').fill('E2E 수정 전략');
    await editDialog.getByRole('button', { name: '수정 완료' }).click();
    await expect(editDialog).not.toBeVisible();

    // 3. 삭제 모달: 열기 -> 안전 버튼(취소) autofocus 확인 -> 취소 닫기 -> 재열기 후 삭제 제출
    const deleteTrigger = page.getByRole('button', { name: '현재 프리셋 삭제' });
    await deleteTrigger.click();
    const deleteDialog = page.getByRole('dialog', { name: '프리셋 삭제' });
    await expect(deleteDialog).toBeVisible();
    await expect(deleteDialog.getByRole('button', { name: '취소' })).toBeFocused();
    await deleteDialog.getByRole('button', { name: '취소' }).click();
    await expect(deleteDialog).not.toBeVisible();
    await expect(deleteTrigger).toBeFocused();

    await deleteTrigger.click();
    await expect(deleteDialog).toBeVisible();
    await deleteDialog.getByRole('button', { name: '삭제 확인' }).click();
    await expect(deleteDialog).not.toBeVisible();
  });

  test('관심종목/섹터 추가 모달이 :modal로 열리고 Esc/취소/제출 및 포커스 복원이 동작한다', async ({ page }) => {
    await page.route('**/api/sector/custom?country=*', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([{ id: 1, name: 'IT/반도체', country: 'KR', stocks: [] }]),
      });
    });
    await page.route('**/api/stocks/search?*', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([{ stock_code: '005930', stock_name: '삼성전자', market: 'KOSPI' }]),
      });
    });
    await page.route('**/api/sector/custom/1/stock', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ stock_code: '005930', stock_name: '삼성전자', shares_outstanding: 1000 }),
      });
    });

    await page.goto('/db/watchlist-sector');
    await page.getByPlaceholder(/종목명 또는 6자리 종목코드를 입력하세요/).fill('삼성');
    await page.getByRole('button', { name: '검색' }).click();

    const trigger = page.getByRole('button', { name: '섹터 추가' }).first();
    await expect(trigger).toBeVisible();
    await trigger.click();

    const dialog = page.getByRole('dialog', { name: '커스텀 섹터에 종목 추가' });
    await expect(dialog).toBeVisible();
    expect(await dialog.evaluate((el) => el.tagName === 'DIALOG' && el.matches(':modal'))).toBe(true);

    await page.keyboard.press('Escape');
    await expect(dialog).not.toBeVisible();
    await expect(trigger).toBeFocused();

    await trigger.click();
    await dialog.getByRole('combobox').selectOption('1');
    await dialog.getByRole('button', { name: '섹터에 추가' }).click();
    await expect(dialog).not.toBeVisible();
  });

  test('시스템 설정 서버 재기동 모달은 closedby="none"으로 Esc/바깥 클릭에 닫히지 않고 헬스체크 완료 후 닫힌다', async ({ page }) => {
    let statusCalls = 0;
    await page.route('**/api/v1/system/restart', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ status: 'restarting', message: '서버 재시작 중' }),
      });
    });
    await page.route('**/api/v1/system/tasks/status', async (route) => {
      statusCalls += 1;
      if (statusCalls <= 2) {
        await route.abort('failed');
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ is_running: false, tasks: [] }),
      });
    });

    await page.goto('/system/settings');
    await expect(page.getByRole('heading', { name: '환경 설정' })).toBeVisible();

    await page.getByRole('button', { name: '서버 재시작' }).first().click();
    const restartConfirm = page.getByTestId('confirm-dialog');
    await expect(restartConfirm).toBeVisible();
    await restartConfirm.getByRole('button', { name: '재시작' }).click();
    await expect(restartConfirm).not.toBeVisible();

    const dialog = page.getByRole('dialog', { name: '서버 재기동 중...' });
    await expect(dialog).toBeVisible();

    const attrs = await dialog.evaluate((el) => ({
      tagName: el.tagName,
      isModal: el.matches(':modal'),
      closedby: el.getAttribute('closedby'),
      hasRoleAttr: el.hasAttribute('role'),
      hasAriaModalAttr: el.hasAttribute('aria-modal'),
    }));
    expect(attrs).toEqual({
      tagName: 'DIALOG',
      isModal: true,
      closedby: 'none',
      hasRoleAttr: false,
      hasAriaModalAttr: false,
    });

    // Esc와 바깥 클릭으로도 닫히지 않아야 함
    await page.keyboard.press('Escape');
    await page.mouse.click(5, 5);
    await expect(dialog).toBeVisible();

    // 헬스체크 폴링 복구 시 자동 닫힘
    await expect(dialog).not.toBeVisible({ timeout: 10000 });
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
