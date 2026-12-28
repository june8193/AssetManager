/**
 * 백엔드 실제 FastAPI/Pydantic 응답 계약을 따르는 프론트엔드 테스트 픽스처 팩토리 모음.
 * (`total_assets`, `latest_snapshot_date` 같은 가짜 스키마 필드 사용 금지)
 */

export function makeDashboardSummary(overrides = {}) {
  return {
    total_valuation_krw: 11000000,
    pending_deposits_krw: 0,
    exchange_rate: {
      rate: 1350,
      date: '2026-08-17',
      created_at: '2026-08-17T10:00:00Z',
    },
    accounts: [
      {
        id: 1,
        name: '테스트 계좌',
        provider: '테스트증권',
        total_valuation_krw: 11000000,
        assets: [],
      },
    ],
    categories: [
      {
        category: '주식',
        value_krw: 11000000,
        sub_categories: [
          { category: '국내주식', value_krw: 6600000 },
          { category: '해외주식', value_krw: 4400000 },
        ],
      },
    ],
    total_contribution: 9000000,
    initial_base_asset: 1000000,
    total_profit: 1000000,
    cumulative_roi: 10.0,
    contribution_ratio: 90.9,
    profit_ratio: 9.1,
    ...overrides,
  };
}

export function makeYearlyStats(items) {
  return items || [
    {
      year: 2026,
      assets: 11000000,
      contribution: 9000000,
      increase: 1000000,
      profit: 1000000,
      roi: 10.0,
    },
  ];
}

export function makeMonthlyStats(items) {
  return items || [
    {
      month: '2026-08',
      assets: 11000000,
      contribution: 500000,
      increase: 700000,
      profit: 200000,
      roi: 2.0,
    },
  ];
}

export function makeDailyStats(items) {
  return items || [
    {
      date: '2026-08-17',
      assets: 11000000,
      contribution: 0,
      increase: 100000,
      profit: 100000,
      roi: 0.92,
    },
  ];
}

export function makeDashboardSnapshots(overrides = {}) {
  return {
    history: [
      {
        date: '2026-01-01',
        total: 10000000,
        period_deposit: 10000000,
        index: 1000.0,
        index_change_pct: 0.0,
        index_cum_return_pct: 0.0,
        acc_1: 10000000,
      },
    ],
    accounts: [{ id: 1, name: '테스트 계좌' }],
    ...overrides,
  };
}

export function makeLatestSnapshotDate(latestDate = '2026-07-31') {
  return { latest_date: latestDate };
}

export function makeBenchmarkResponse(overrides = {}) {
  return {
    portfolio: {
      total_valuation: 124500000,
      actual_latest_valuation: 160000000,
      actual_latest_date: '2026-06-06',
      ytd_return: 15.2,
    },
    indices: {
      '^KS11': { name: 'KOSPI', value: 2650.42, return: 5.4, alpha: 9.8, judgment: '시장 상회' },
      '^GSPC': { name: 'S&P 500', value: 5210.3, return: 12.1, alpha: 3.1, judgment: '시장 상회' },
      '^IXIC': { name: 'NASDAQ', value: 16840.15, return: 18.5, alpha: -3.3, judgment: '시장 하회' },
    },
    chart: {
      labels: ['2026-05-01', '2026-05-04', '2026-05-05'],
      datasets: [
        { label: '내 포트폴리오', data: [0.0, 5.0, 7.0] },
        { label: 'KOSPI', data: [0.0, 2.0, 4.0] },
      ],
    },
    alpha_analysis: [
      {
        benchmark: 'KOSPI',
        ticker: '^KS11',
        benchmark_return: 5.4,
        portfolio_return: 15.2,
        alpha: 9.8,
        judgment: '시장 상회',
      },
    ],
    watchlist: [
      {
        id: 1,
        stock_code: '005930',
        stock_name: '삼성전자',
        country: 'KR',
        current_price: 78200.0,
        ytd_return: 2.1,
        period_return: 2.1,
      },
    ],
    yearly_comparison: [
      { year: 2026, assets: 150000000, roi: 15.2, kospi: 5.4, kosdaq: 3.2, sp500: 12.1, nasdaq: 18.5 },
    ],
    monthly_comparison: [
      { month: '2026-05', assets: 150000000, roi: 5.2, kospi: 3.1, kosdaq: 2.5, sp500: 4.0, nasdaq: 6.2 },
    ],
    daily_comparison: [
      { date: '2026-05-05', assets: 150000000, roi: 15.2, kospi: 5.4, kosdaq: 3.2, sp500: 12.1, nasdaq: 18.5 },
    ],
    ...overrides,
  };
}

export function makeRatioTargets(items) {
  return items || [
    { category_name: '주식', target_percentage: 50 },
    { category_name: '현금', target_percentage: 50 },
  ];
}

export function makeRatioHierarchy(items) {
  return items || [
    {
      category_name: '주식',
      category_type: 'major',
      current_value: 50000000,
      current_ratio: 50.0,
      target_percentage: 50.0,
      color: '#6366f1',
      children: [
        {
          category_name: '국내주식',
          category_type: 'sub',
          current_value: 30000000,
          current_ratio: 60.0,
          color: '#3b82f6',
          children: [
            {
              name: '삼성전자',
              ticker: '005930',
              valuation_krw: 30000000,
              current_ratio: 100.0,
              color: '#60a5fa',
              accounts: [
                { account_id: 2, account_name: '5526-9093', provider: '키움', alias: '일반 주식', quantity: 400, valuation_krw: 30000000 },
              ],
            },
          ],
        },
        {
          category_name: '해외주식',
          category_type: 'sub',
          current_value: 20000000,
          current_ratio: 40.0,
          color: '#8b5cf6',
          children: [
            {
              name: '애플',
              ticker: 'AAPL',
              valuation_krw: 20000000,
              current_ratio: 100.0,
              color: '#a78bfa',
              accounts: [
                { account_id: 3, account_name: '6066-7729', provider: '키움', alias: '연금', quantity: 50, valuation_krw: 12000000 },
                { account_id: 4, account_name: '880-8864-2912-0', provider: '미래', alias: '개인', quantity: 30, valuation_krw: 8000000 },
              ],
            },
          ],
        },
      ],
    },
    {
      category_name: '현금',
      category_type: 'major',
      current_value: 50000000,
      current_ratio: 50.0,
      target_percentage: 50.0,
      color: '#14b8a6',
      children: [
        {
          category_name: '원화현금',
          category_type: 'sub',
          current_value: 50000000,
          current_ratio: 100.0,
          color: '#06b6d4',
          children: [
            {
              name: 'CMA예수금',
              ticker: 'CMA',
              valuation_krw: 50000000,
              current_ratio: 100.0,
              color: '#67e8f9',
              accounts: [
                { account_id: 5, account_name: '014-7558-3984-0', provider: '미래', alias: 'CMA', quantity: 50000000, valuation_krw: 50000000 },
              ],
            },
          ],
        },
      ],
    },
  ];
}

export function makeExpenseStats(overrides = {}) {
  return {
    year_month: '2026-08',
    start_month: '2026-08',
    end_month: '2026-08',
    period_months: 1,
    period_total: 100000,
    monthly_average: 100000,
    prev_period_total: 80000,
    prev_period_change_amount: 20000,
    prev_period_change_rate: 25.0,
    current_total: 100000,
    prev_total: 80000,
    mom_change_amount: 20000,
    mom_change_rate: 25.0,
    excluded_total: 60000,
    monthly_trends: [
      { year_month: '2026-06', total_amount: 70000 },
      { year_month: '2026-07', total_amount: 80000 },
      { year_month: '2026-08', total_amount: 100000 },
    ],
    category_breakdown: [
      { category_id: 1, category_name: '식비/카페', color: '#FF6B6B', amount: 40000, percentage: 40.0 },
      { category_id: 2, category_name: '쇼핑', color: '#4ECDC4', amount: 30000, percentage: 30.0 },
      { category_id: 4, category_name: '구독료', color: '#8B5CF6', amount: 30000, percentage: 30.0 },
    ],
    payment_method_breakdown: [
      { payment_method_id: 1, alias: '장준 현대카드', institution: '현대카드', owner: '장준', amount: 60000, percentage: 60.0 },
      { payment_method_id: 3, alias: '성은 지역화폐', institution: '지역화폐', owner: '성은', amount: 40000, percentage: 40.0 },
    ],
    ...overrides,
  };
}

export function makeExpenseCategories(items) {
  return items || [
    { id: 1, name: '식비/카페', color: '#FF6B6B' },
    { id: 2, name: '쇼핑', color: '#4ECDC4' },
    { id: 3, name: '생활/기타', color: '#95A5A6' },
    { id: 4, name: '구독료', color: '#8B5CF6' },
  ];
}

export function makePaymentMethods(items) {
  return items || [
    { id: 1, owner: '장준', institution: '현대카드', alias: '장준 현대카드' },
    { id: 2, owner: '장준', institution: '카카오뱅크', alias: '장준 카카오뱅크' },
    { id: 3, owner: '성은', institution: '지역화폐', alias: '성은 지역화폐' },
  ];
}

export function makeExpenses(items) {
  return items || [
    {
      id: 101,
      transaction_date: '2026-08-15',
      year_month: '2026-08',
      merchant: '스타벅스 강남점',
      amount: 12000,
      category_id: 1,
      category_name: '식비/카페',
      owner: '장준',
      payment_method_alias: '장준 현대카드',
      institution: '현대카드',
      is_excluded: false,
      memo: '아메리카노 2잔',
    },
  ];
}

export function makeSystemSettings(overrides = {}) {
  return {
    settings: {
      base_url: 'https://api.kiwoom.com',
      ws_url: 'wss://api.kiwoom.com/ws',
      database: { url: 'sqlite:///./src/assets.db' },
      accounts: [
        {
          broker: '키움증권',
          account: '1234-5678',
          app_key: 'MY_APP_KEY',
          secret_key: 'MY_SECRET_KEY',
        },
      ],
      backup: { interval_hours: 24, path: './backups', max_files: 7 },
      telegram: {
        enabled: true,
        bot_token: '123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11',
        storage_dir: './storage',
        allowed_user_ids: [123456789, 987654321],
      },
      naver: { client_id: 'NAVER_ID', client_secret: 'NAVER_SECRET' },
      rebalancing_alert: {
        enabled: true,
        check_time: '07:30',
        vix_lookback_days: 20,
        confirm_days: 3,
        initial_alert_cooldown_days: 5,
        recovery_mdd_threshold: -2.0,
        recovery_vix_threshold: 20.0,
        recovery_confirm_days: 20,
        stages: [
          {
            stage: 1,
            name: '조정장',
            mdd_threshold: -9.5,
            vix_threshold: 20.0,
            target_stock_ratio: 80.0,
          },
          {
            stage: 2,
            name: '약세장',
            mdd_threshold: -19.0,
            vix_threshold: 30.0,
            target_stock_ratio: 90.0,
          },
          {
            stage: 3,
            name: '패닉/위기',
            mdd_threshold: -29.0,
            vix_threshold: 40.0,
            target_stock_ratio: 95.0,
          },
        ],
      },
      auth: {
        google_client_id: 'test-client-id.apps.googleusercontent.com',
        google_client_secret_masked: '****9876',
        google_redirect_uri: 'https://asset.example.com/api/auth/google/callback',
        oauth_configured: true,
        session_cookie_name: 'assetmanager_session',
        session_ttl_days: 180,
        session_cookie_secure: true,
        admin_emails: ['admin@example.com', 'co-admin@example.com'],
        viewer_emails: ['viewer@example.com'],
        mcp_api_key_masked: '****1234',
        mcp_api_key_configured: true,
        dev_auth_bypass: false,
      },
    },
    raw_toml: '# Raw TOML Content\nbase_url = "https://api.kiwoom.com"\n',
    has_backup: true,
    backup_modified_at: '2026-11-01T12:00:00',
    ...overrides,
  };
}

export function makeTaskStatus(overrides = {}) {
  return {
    price_update: { status: 'idle', last_run: '2026-08-30T10:00:00' },
    ...overrides,
  };
}

export function makeRebalancingSignal(overrides = {}) {
  const defaultThresholds = {
    enabled: true,
    check_time: '07:30',
    vix_lookback_days: 20,
    confirm_days: 3,
    initial_alert_cooldown_days: 5,
    recovery_mdd_threshold: -2.0,
    recovery_vix_threshold: 20.0,
    recovery_confirm_days: 20,
    stages: [
      {
        stage: 1,
        name: '조정장',
        mdd_threshold: -9.5,
        vix_threshold: 20.0,
        target_stock_ratio: 80.0,
      },
      {
        stage: 2,
        name: '약세장',
        mdd_threshold: -19.0,
        vix_threshold: 30.0,
        target_stock_ratio: 90.0,
      },
      {
        stage: 3,
        name: '패닉/위기',
        mdd_threshold: -29.0,
        vix_threshold: 40.0,
        target_stock_ratio: 95.0,
      },
    ],
  };

  const defaultCycleState = {
    active_confirmed_stage: 0,
    notified_initial_stage: 0,
    notified_confirmed_stage: 0,
    last_initial_alert_date: null,
    last_checked_market_date: '2026-06-03',
    last_event_type: null,
    last_event_at: null,
  };

  return {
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
      ...defaultCycleState,
      ...(overrides.cycle_state || {}),
    },
    thresholds: {
      ...defaultThresholds,
      ...(overrides.thresholds || {}),
    },
    ...Object.fromEntries(
      Object.entries(overrides).filter(([key]) => key !== 'cycle_state' && key !== 'thresholds')
    ),
  };
}
