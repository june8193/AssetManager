import { test, expect } from '@playwright/test';

const MOCK_VOLATILITY_RESPONSE = {
  period: '1Y',
  as_of_date: '2026-11-22',
  total_valuation_krw: 100000000,
  portfolio: {
    annualized_volatility: 14.82,
    daily_volatility_pct: 0.93,
    daily_volatility_krw: 930000,
    sp500_ratio: 1.09,
    nasdaq_ratio: 0.77,
    kospi_ratio: 0.56,
  },
  benchmarks: {
    sp500: { ticker: '^GSPC', name: 'S&P 500', annualized_volatility: 13.61, max_mdd: -8.4 },
    nasdaq: { ticker: '^IXIC', name: 'NASDAQ', annualized_volatility: 19.31, max_mdd: -13.2 },
    kospi: { ticker: '^KS11', name: 'KOSPI', annualized_volatility: 26.4, max_mdd: -18.5 },
  },
  assets: [
    {
      ticker: 'CASH',
      name: '현금 (원화·달러 예수금)',
      category_label: '현금',
      is_cash: true,
      is_added: false,
      valuation_krw: 20000000,
      weight: 20.0,
      annualized_volatility: 0.0,
      component_volatility: 0.0,
      volatility_share: 0.0,
    },
    {
      ticker: 'NVDA',
      name: 'NVIDIA',
      category_label: '알파(성장)',
      is_cash: false,
      is_added: false,
      valuation_krw: 50000000,
      weight: 50.0,
      annualized_volatility: 42.5,
      component_volatility: 12.1,
      volatility_share: 81.65,
    },
    {
      ticker: 'TLT',
      name: 'iShares 20+ Year Treasury',
      category_label: '미국장기채',
      is_cash: false,
      is_added: false,
      valuation_krw: 30000000,
      weight: 30.0,
      annualized_volatility: 12.0,
      component_volatility: 2.72,
      volatility_share: 18.35,
    },
  ],
  covariance_matrix: [
    [0, 0, 0],
    [0, 1806.25, 50],
    [0, 50, 144],
  ],
  drawdown_comparison: {
    dates: ['2026-01-01', '2026-06-01', '2026-11-22'],
    portfolio: [0, -5.2, -2.1],
    sp500: [0, -8.4, -3.0],
    nasdaq: [0, -13.2, -4.5],
    kospi: [0, -18.5, -7.2],
  },
};

async function expectWithinViewport(popover, { checkTriggerRight = false } = {}) {
  const bounds = await popover.evaluate((el) => {
    const rect = el.getBoundingClientRect();
    const triggerEl = document.querySelector(`[popovertarget="${el.id}"]`);
    const tRect = triggerEl?.getBoundingClientRect();
    return {
      left: rect.left,
      right: rect.right,
      top: rect.top,
      bottom: rect.bottom,
      vw: window.innerWidth,
      vh: window.innerHeight,
      isPopoverOpen: el.matches(':popover-open'),
      triggerRight: tRect?.right ?? 0,
    };
  });
  expect(bounds.isPopoverOpen).toBe(true);
  if (checkTriggerRight) {
    expect(bounds.triggerRight).toBeLessThanOrEqual(bounds.vw);
  }
  expect(bounds.left).toBeGreaterThanOrEqual(0);
  expect(bounds.right).toBeLessThanOrEqual(bounds.vw);
  expect(bounds.top).toBeGreaterThanOrEqual(0);
  expect(bounds.bottom).toBeLessThanOrEqual(bounds.vh);
}

test.describe('네이티브 Popover API 및 CSS Anchor Positioning E2E', () => {
  test.beforeEach(async ({ context, page }) => {
    await context.grantPermissions(['clipboard-read', 'clipboard-write']);
    await page.route('**/api/v1/risk/volatility**', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(MOCK_VOLATILITY_RESPONSE),
      });
    });
  });

  test('PC 리스크 지표 팝오버가 네이티브 popover="auto" top-layer로 열리고 복사·닫기·호버 고정·포커스 복원이 동작한다', async ({ page }) => {
    await page.goto('/performance');
    await expect(page.getByText('14.82%').first()).toBeVisible();

    // 모든 PC 팝오버 트리거가 고유한 popovertarget ID를 가지며 popover="auto" 요소와 연결되는지 확인
    const triggerCheck = await page.evaluate(() => {
      const buttons = [...document.querySelectorAll('button[data-metric-key][popovertarget]')];
      const ids = buttons.map((b) => b.getAttribute('popovertarget'));
      const uniqueIds = new Set(ids);
      const validTargets = ids.every((id) => {
        const target = document.getElementById(id);
        return target && target.getAttribute('popover') === 'auto';
      });
      return { count: buttons.length, uniqueCount: uniqueIds.size, validTargets };
    });
    expect(triggerCheck.count).toBeGreaterThanOrEqual(7);
    expect(triggerCheck.uniqueCount).toBe(triggerCheck.count);
    expect(triggerCheck.validTargets).toBe(true);

    const kpiTrigger = page.getByRole('button', { name: /포트폴리오 내재 변동성 설명 보기/i });
    const popoverId = await kpiTrigger.getAttribute('popovertarget');
    const popover = page.locator(`[id="${popoverId}"]`);

    // 클릭으로 열기 및 top-layer(:popover-open) + Anchor Positioning 스타일 확인
    await kpiTrigger.click();
    await expect(popover).toBeVisible();
    await expect(kpiTrigger).toHaveAttribute('aria-expanded', 'true');

    const popoverState = await popover.evaluate((el) => {
      const cs = getComputedStyle(el);
      return {
        isPopoverOpen: el.matches(':popover-open'),
        popoverAttr: el.getAttribute('popover'),
        positionArea: cs.positionArea || cs.getPropertyValue('position-area'),
        positionTryFallbacks: cs.positionTryFallbacks || cs.getPropertyValue('position-try-fallbacks'),
        supportsPositionArea: CSS.supports('position-area: block-end'),
      };
    });
    expect(popoverState.isPopoverOpen).toBe(true);
    expect(popoverState.popoverAttr).toBe('auto');
    expect(popoverState.supportsPositionArea).toBe(true);
    expect(popoverState.positionArea).toMatch(/^(block-end span-inline-end|end span-end)$/);
    expect(popoverState.positionTryFallbacks).toContain('flip-block');
    expect(popoverState.positionTryFallbacks).toContain('flip-inline');
    expect(popoverState.positionTryFallbacks).toContain('flip-block flip-inline');

    // 복사 버튼 클릭 시 팝오버가 열린 채로 유지되고 클립보드 복사 및 피드백 표시
    await popover.getByRole('button', { name: /설명 복사/i }).click();
    await expect(popover.getByRole('button', { name: /복사됨/i })).toBeVisible();
    await expect(popover).toBeVisible();
    const clipboardText = await page.evaluate(() => navigator.clipboard.readText());
    expect(clipboardText).toContain('[포트폴리오 내재 변동성]');

    // Esc로 닫기
    await page.keyboard.press('Escape');
    await expect(popover).not.toBeVisible();
    await expect(kpiTrigger).toHaveAttribute('aria-expanded', 'false');

    // 바깥 클릭(light-dismiss)으로 닫기
    await kpiTrigger.click();
    await expect(popover).toBeVisible();
    await page.mouse.click(5, 5);
    await expect(popover).not.toBeVisible();

    // 내부 닫기(X) 버튼 클릭 시 닫히고 트리거로 포커스 복원
    await kpiTrigger.click();
    await expect(popover).toBeVisible();
    await popover.getByRole('button', { name: '닫기' }).click();
    await expect(popover).not.toBeVisible();
    await expect(kpiTrigger).toBeFocused();

    // 호버로 열고 뷰포트 경계 내 배치 확인 후 클릭으로 고정 시 마우스를 떼어도 열려 있음
    await kpiTrigger.hover();
    await expect(popover).toBeVisible();
    await expectWithinViewport(popover);
    await kpiTrigger.click();
    await page.mouse.move(5, 5);
    await expect(popover).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(popover).not.toBeVisible();
  });

  test('테이블 우측 끝 및 뷰포트 경계 근처 팝오버가 잘리지 않고 뷰포트 내에 표시된다', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/performance');
    await expect(page.getByText('14.82%').first()).toBeVisible();

    const rightEdgeTrigger = page.getByRole('button', { name: /흔들림 기여도.*설명 보기/i });
    await rightEdgeTrigger.scrollIntoViewIfNeeded();
    await rightEdgeTrigger.click();

    const popover = page.getByRole('dialog', { name: /흔들림 기여도/i });
    await expect(popover).toBeVisible();
    await expectWithinViewport(popover);

    // 좁은/낮은 뷰포트에서도 하단·우측 경계에서 자동 반전되어 잘리지 않음
    await page.keyboard.press('Escape');
    await page.setViewportSize({ width: 900, height: 420 });
    await rightEdgeTrigger.scrollIntoViewIfNeeded();
    await rightEdgeTrigger.click();
    await expect(popover).toBeVisible();
    await expectWithinViewport(popover, { checkTriggerRight: true });
  });
});
