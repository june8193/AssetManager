import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '../../..');

function createScreenshotDir() {
  const now = new Date();
  const stamp = [
    now.getFullYear(),
    String(now.getMonth() + 1).padStart(2, '0'),
    String(now.getDate()).padStart(2, '0'),
    '_',
    String(now.getHours()).padStart(2, '0'),
    String(now.getMinutes()).padStart(2, '0'),
    String(now.getSeconds()).padStart(2, '0'),
  ].join('');
  const dir = path.join(rootDir, 'screenshots', `${stamp}_pc-ui-redesign`);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

const MOCK_REBALANCING_CONFIG = {
  enabled: true,
  check_time: '07:30',
  vix_lookback_days: 20,
  confirm_days: 3,
  initial_alert_cooldown_days: 5,
  recovery_mdd_threshold: -2.0,
  recovery_vix_threshold: 20.0,
  recovery_confirm_days: 20,
  stages: [
    { stage: 1, name: '조정장', mdd_threshold: -9.5, vix_threshold: 20.0, target_stock_ratio: 80.0 },
    { stage: 2, name: '약세장', mdd_threshold: -19.0, vix_threshold: 30.0, target_stock_ratio: 90.0 },
    { stage: 3, name: '패닉/위기', mdd_threshold: -29.0, vix_threshold: 40.0, target_stock_ratio: 95.0 },
  ],
};

/**
 * PC 웹 UI 리디자인(A안: 슬림 사이드바 + 상단 Sub-Nav 탭 + 클린 라이트) 종합 Playwright E2E
 */
test.describe('PC 웹 UI 리디자인 종합 E2E 및 시각 검증', () => {
  let screenshotDir;

  test.beforeAll(() => {
    screenshotDir = createScreenshotDir();
  });

  test('1280×800 및 1440×900에서 Admin 사이드바 스크롤 0을 실측하고 IA·팝오버·접힘 영속화를 검증한다', async ({ page }) => {
    // 1280×800 및 1440×900 뷰포트에서 Admin 사이드바 스크롤 0 실측 (단일 진입 + 리사이즈로 불필요한 auth 재조회 방지)
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/');
    await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();

    for (const viewport of [
      { width: 1280, height: 800 },
      { width: 1440, height: 900 },
    ]) {
      await page.setViewportSize(viewport);
      await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();

      const metrics = await page.evaluate(() => {
        const aside = document.querySelector('aside[aria-label="사이드바"]');
        const nav = document.querySelector('nav[aria-label="메인 메뉴"]');
        return {
          asideScroll: aside?.scrollHeight ?? -1,
          asideClient: aside?.clientHeight ?? -1,
          navScroll: nav?.scrollHeight ?? -1,
          navClient: nav?.clientHeight ?? -1,
        };
      });

      expect(metrics.asideScroll, `${viewport.width}x${viewport.height} aside scroll`).toBeLessThanOrEqual(
        metrics.asideClient
      );
      expect(metrics.navScroll, `${viewport.width}x${viewport.height} nav scroll`).toBeLessThanOrEqual(
        metrics.navClient
      );
    }

    // 1440×900 상태에서 섹션/메뉴 수 검증
    const nav = page.getByRole('navigation', { name: '메인 메뉴' });
    await expect(nav.locator('[data-sidebar-section-label]')).toHaveCount(4);
    await expect(nav.getByRole('link')).toHaveCount(7);

    // 버전 배지 -> /changelog 진입
    const versionLink = page.getByRole('link', { name: /업데이트 내역 \(v/ });
    await expect(versionLink).toBeVisible();
    await versionLink.click();
    await expect(page).toHaveURL(/\/changelog$/);
    await expect(page).toHaveTitle(/업데이트 내역/);

    // 사이드바 -> 상단 Sub-Nav 탭 전환 및 새로고침 활성 유지
    await nav.getByRole('link', { name: '포트폴리오 분석' }).click();
    await expect(page).toHaveURL(/\/ratios\/check$/);
    const subNav = page.getByRole('navigation', { name: '하위 메뉴' });
    await expect(subNav).toBeVisible();
    await expect(subNav.getByRole('link', { name: '비중 점검' })).toHaveAttribute('aria-current', 'page');

    await subNav.getByRole('link', { name: '리스크 관리' }).click();
    await expect(page).toHaveURL(/\/performance$/);
    await expect(subNav.getByRole('link', { name: '리스크 관리' })).toHaveAttribute('aria-current', 'page');
    await expect(nav.getByRole('link', { name: '포트폴리오 분석' })).toHaveAttribute('aria-current', 'page');

    // 새로고침 후 활성 상태 유지
    await page.reload();
    await expect(subNav.getByRole('link', { name: '리스크 관리' })).toHaveAttribute('aria-current', 'page');
    await expect(nav.getByRole('link', { name: '포트폴리오 분석' })).toHaveAttribute('aria-current', 'page');
    await expect(page).toHaveTitle(/리스크 관리/);

    // URL 직접 진입(/dividend) 시에도 사이드바·Sub-Nav 활성 상태 및 document.title 동기화 확인
    await page.goto('/dividend');
    await expect(page.getByRole('heading', { name: '배당 분석' })).toBeVisible();
    await expect(subNav.getByRole('link', { name: '배당 분석' })).toHaveAttribute('aria-current', 'page');
    await expect(nav.getByRole('link', { name: '포트폴리오 분석' })).toHaveAttribute('aria-current', 'page');
    await expect(page).toHaveTitle(/배당 분석/);

    // 프로필 팝오버 열기/Esc 닫기 및 업데이트 내역·법적 링크 노출
    const profileTrigger = page.getByRole('button', { name: '프로필 메뉴' });
    await profileTrigger.click();
    const profileRegion = page.getByRole('region', { name: '프로필 메뉴' });
    await expect(profileRegion).toBeVisible();
    await expect(profileRegion.getByRole('link', { name: '업데이트 내역' })).toBeVisible();
    await expect(profileRegion.getByRole('link', { name: '개인정보처리방침' })).toBeVisible();
    await expect(profileRegion.getByRole('link', { name: '서비스 약관' })).toBeVisible();
    await expect(profileRegion.getByRole('button', { name: '로그아웃' })).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(profileRegion).not.toBeVisible();
    await expect(profileTrigger).toBeFocused();

    // localStorage 접힘 상태 영속화 검증
    await page.getByRole('button', { name: '사이드바 접기' }).click();
    const storedCollapsed = await page.evaluate(() =>
      window.localStorage.getItem('assetmanager.sidebar.collapsed')
    );
    expect(storedCollapsed).toBe('true');

    await page.reload();
    await expect(page.getByRole('button', { name: '사이드바 펼치기' })).toBeVisible();

    // 복원
    await page.getByRole('button', { name: '사이드바 펼치기' }).click();
    expect(
      await page.evaluate(() => window.localStorage.getItem('assetmanager.sidebar.collapsed'))
    ).toBe('false');
  });

  test('Viewer 계정에서는 [관리] 섹션이 숨겨져 5개 메뉴만 표시된다', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.route('**/api/auth/me', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          authenticated: true,
          email: 'viewer@e2e.test',
          name: 'E2E Viewer',
          role: 'viewer',
          auth_method: 'session',
          dev_role_switcher_enabled: false,
        }),
      });
    });

    await page.goto('/');
    await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();

    const nav = page.getByRole('navigation', { name: '메인 메뉴' });
    await expect(nav.locator('[data-sidebar-section-label]')).toHaveCount(3);
    await expect(nav.getByRole('link')).toHaveCount(5);
    await expect(nav.getByText('관리', { exact: true })).toHaveCount(0);
    await expect(nav.getByRole('link', { name: '데이터 관리' })).toHaveCount(0);
    await expect(nav.getByRole('link', { name: '시스템' })).toHaveCount(0);

    await page.screenshot({
      path: path.join(screenshotDir, '05_viewer_sidebar_1280x800.png'),
      fullPage: false,
    });
  });

  test('대시보드 4열 KPI·단일 h1·계좌 배지 대비·배당 모자이크·지출 Confirm/Sticky·리밸런싱 카드를 검증하고 스크린샷을 저장한다', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/');
    await expect(page.getByRole('heading', { name: '자산 대시보드' })).toBeVisible();

    // 단일 <h1> 및 TaskAlertBanner 미노출 검증
    await expect(page.locator('h1')).toHaveCount(1);
    await expect(page.getByTestId('task-alert-banner')).toHaveCount(0);

    // 4열 KPI 스트립 검증
    const kpiStrip = page.getByTestId('dashboard-kpi-strip');
    await expect(kpiStrip).toBeVisible();
    await expect(kpiStrip.locator('> div')).toHaveCount(4);

    await page.screenshot({
      path: path.join(screenshotDir, '01_dashboard_1280x800.png'),
      fullPage: false,
    });

    // 계좌 펼침 및 증권사 배지 대비 검증 (흰 배경 위 흰 글씨 버그 회귀 방지)
    const accountBtn = page.getByRole('button', { name: /E2E 종합계좌/ });
    await accountBtn.click();
    await expect(accountBtn).toHaveAttribute('aria-expanded', 'true');
    await accountBtn.scrollIntoViewIfNeeded();

    const badgeContrastRatio = await accountBtn.getByText('키움증권').evaluate((el) => {
      const toRgb = (cssColor) => {
        const canvas = document.createElement('canvas');
        canvas.width = 1;
        canvas.height = 1;
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, 1, 1);
        ctx.fillStyle = cssColor;
        ctx.fillRect(0, 0, 1, 1);
        const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
        return [r, g, b];
      };
      const luminance = ([r, g, b]) => {
        const toLinear = (v) => {
          const s = v / 255;
          return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
        };
        return 0.2126 * toLinear(r) + 0.7152 * toLinear(g) + 0.0722 * toLinear(b);
      };
      const style = getComputedStyle(el);
      const l1 = luminance(toRgb(style.color));
      const l2 = luminance(toRgb(style.backgroundColor));
      return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    });
    expect(badgeContrastRatio).toBeGreaterThanOrEqual(4.5);

    await page.screenshot({
      path: path.join(screenshotDir, '02_dashboard_expanded_1280x800.png'),
      fullPage: false,
    });

    // 1440×900 대시보드 스크린샷
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.evaluate(() => {
      document.querySelector('main')?.scrollTo({ top: 0, behavior: 'instant' });
    });
    await page.screenshot({
      path: path.join(screenshotDir, '03_dashboard_1440x900.png'),
      fullPage: false,
    });

    // 배당 분석 모자이크 연동 검증 (SPA 네비게이션으로 이동하여 auth rate-limit 절약)
    const nav = page.getByRole('navigation', { name: '메인 메뉴' });
    const subNav = page.getByRole('navigation', { name: '하위 메뉴' });
    await page.setViewportSize({ width: 1280, height: 800 });
    await nav.getByRole('link', { name: '포트폴리오 분석' }).click();
    await expect(page).toHaveURL(/\/ratios\/check$/);
    await subNav.getByRole('link', { name: '배당 분석' }).click();
    await expect(page).toHaveURL(/\/dividend$/);
    await expect(page.getByRole('heading', { name: '배당 분석' })).toBeVisible();
    await expect(page.locator('h1')).toHaveCount(1);

    await page.getByRole('button', { name: '모자이크 모드' }).click();
    await expect(page.getByText('***').first()).toBeVisible();
    await page.screenshot({
      path: path.join(screenshotDir, '04_dividend_masked_1280x800.png'),
      fullPage: false,
    });
    await page.getByRole('button', { name: '모자이크 모드' }).click();

    // 지출 관리: Sticky 헤더 및 Confirm 모달/취소 흐름 검증
    await nav.getByRole('link', { name: '지출 관리' }).click();
    await expect(page).toHaveURL(/\/expenses$/);
    await expect(page.getByRole('heading', { name: '지출 관리' })).toBeVisible();
    await expect(page.locator('h1')).toHaveCount(1);

    const stickyHeaderCount = await page.evaluate(() => {
      const theads = [...document.querySelectorAll('thead')];
      return theads.filter((el) => getComputedStyle(el).position === 'sticky').length;
    });
    expect(stickyHeaderCount).toBeGreaterThanOrEqual(1);

    await page.getByRole('button', { name: '현재 조건 전체 삭제' }).click();
    const confirmDialog = page.getByTestId('confirm-dialog');
    await expect(confirmDialog).toBeVisible();
    await page.screenshot({
      path: path.join(screenshotDir, '06_expenses_confirm_1280x800.png'),
      fullPage: false,
    });
    await confirmDialog.getByRole('button', { name: '취소' }).click();
    await expect(confirmDialog).not.toBeVisible();

    // 지출 원장 Confirm 확인 후 Toast 알림 노출 및 수동 닫기 검증 (DB 무변경 모킹)
    await page.route('**/api/expenses/clear**', (route) =>
      route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'E2E Toast 확인용 응답' }),
      })
    );
    await page.getByRole('button', { name: '현재 조건 전체 삭제' }).click();
    await expect(confirmDialog).toBeVisible();
    await confirmDialog.getByRole('button', { name: '삭제' }).click();
    const errorToast = page.locator('[data-toast-type="error"]').first();
    await expect(errorToast).toBeVisible();
    await errorToast.getByRole('button', { name: '알림 닫기' }).click();
    await expect(errorToast).toHaveCount(0);

    // 시장 분석: 외부 yfinance 블로킹 방지 및 RebalancingSignalCard 완료 상태 시각 확인
    await page.route('**/api/market/analysis/historical**', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          labels: ['2026-06-01', '2026-06-02', '2026-06-03'],
          prices: [5100, 5150, 5120],
          mdd: [0, 0, -0.58],
          vix: [15.2, 14.8, 16.1],
        }),
      })
    );
    await page.route('**/api/market/analysis/stats**', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          yearly: [{ year: 2026, close_price: 5120, return_rate: 8.5, mdd: -3.5 }],
          monthly: [{ year: 2026, month: 6, close_price: 5120, return_rate: 1.2, mdd: -1.5 }],
        }),
      })
    );
    await page.route('**/api/market/rebalancing-signal**', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          latest_market_date: '2026-06-03',
          sp500_close: 5120.5,
          sp500_ath: 5800.0,
          mdd_pct: -11.72,
          vix: 24.3,
          recent_max_vix: 26.8,
          vix_lookback_days: 20,
          phase: 'FEAR_WATCH',
          phase_label: '공포 1단계 관찰 중 (조정장)',
          raw_stage: 1,
          confirmed_stage: 0,
          target_stock_ratio: 80.0,
          consecutive_days: { '1': 2, '2': 0, '3': 0 },
          recovery_consecutive_days: 0,
          portfolio_stock_ratio: 72.45,
          cycle_state: {
            active_confirmed_stage: 0,
            notified_initial_stage: 0,
            notified_confirmed_stage: 0,
            last_initial_alert_date: null,
            last_checked_market_date: '2026-06-03',
            last_event_type: null,
            last_event_at: null,
          },
          thresholds: MOCK_REBALANCING_CONFIG,
        }),
      })
    );

    await nav.getByRole('link', { name: '시장 분석' }).click();
    await expect(page).toHaveURL(/\/market\/analysis$/);
    await expect(page.getByRole('heading', { name: '지수분석', level: 1 })).toBeVisible();
    await expect(page.getByText('공포 1단계 관찰 중 (조정장)')).toBeVisible();
    await page.screenshot({
      path: path.join(screenshotDir, '07_market_analysis_1280x800.png'),
      fullPage: false,
    });

    // 시스템 설정: 실제 settings.toml 보안 키 노출 방지를 위해 더미 응답 사용 및 RebalancingAlertSettingsSection 시각 확인
    await page.route('**/api/v1/system/settings', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          settings: {
            base_url: 'https://api.kiwoom.com',
            ws_url: 'wss://api.kiwoom.com/ws',
            database: { url: 'sqlite:///./src/e2e_assets.db' },
            accounts: [
              { broker: '키움증권', account: '999-0001-01', app_key: 'DUMMY_APP_KEY', secret_key: 'DUMMY_SECRET_KEY' },
            ],
            backup: { interval_hours: 24, path: './backups', max_files: 7 },
            telegram: { enabled: false, bot_token: 'DUMMY_TOKEN', storage_dir: './storage', allowed_user_ids: [] },
            naver: { client_id: 'DUMMY_NAVER_ID', client_secret: 'DUMMY_NAVER_SECRET' },
            rebalancing_alert: MOCK_REBALANCING_CONFIG,
            auth: {
              google_client_id: 'dummy-client.apps.googleusercontent.com',
              google_client_secret_masked: '****0000',
              google_redirect_uri: 'https://example.test/callback',
              oauth_configured: true,
              session_cookie_name: 'assetmanager_session',
              session_ttl_days: 180,
              session_cookie_secure: true,
              admin_emails: ['admin@e2e.test'],
              viewer_emails: ['viewer@e2e.test'],
              mcp_api_key_masked: '****0000',
              mcp_api_key_configured: true,
              dev_auth_bypass: false,
            },
          },
          raw_toml: 'base_url = "https://api.kiwoom.com"\n',
          has_backup: false,
          backup_modified_at: null,
        }),
      })
    );

    await nav.getByRole('link', { name: '시스템' }).click();
    await expect(page).toHaveURL(/\/system\/settings$/);
    await expect(page.getByRole('heading', { name: '환경 설정' })).toBeVisible();
    const rebalancingHeading = page.getByText('동적 리밸런싱 신호 알림 ([rebalancing_alert])');
    await expect(rebalancingHeading).toBeVisible();
    await rebalancingHeading.scrollIntoViewIfNeeded();
    await page.screenshot({
      path: path.join(screenshotDir, '08_system_settings_rebalancing_1280x800.png'),
      fullPage: false,
    });

    // 마스터 관리(DB) 스크린샷 확인
    await nav.getByRole('link', { name: '데이터 관리' }).click();
    await expect(page).toHaveURL(/\/db$/);
    await expect(page.getByRole('heading', { name: '마스터 관리' })).toBeVisible();
    await page.screenshot({
      path: path.join(screenshotDir, '09_db_management_1280x800.png'),
      fullPage: false,
    });

    // 비중 점검 스크린샷 확인
    await nav.getByRole('link', { name: '포트폴리오 분석' }).click();
    await expect(page).toHaveURL(/\/ratios\/check$/);
    await expect(page.getByRole('heading', { name: '자산 비중 점검' })).toBeVisible();
    await expect(page.getByText('포트폴리오 루트')).toBeVisible();
    await page.screenshot({
      path: path.join(screenshotDir, '10_ratios_check_1280x800.png'),
      fullPage: false,
    });
  });
});
