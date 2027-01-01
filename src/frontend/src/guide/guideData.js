// /guide 공식 매뉴얼의 모든 정적 문구·가상 샘플 데이터·수식 사전을 한곳에서 관리합니다.
// 실제 가족 이름, 이메일, 계좌번호, 운영 DB 금액은 절대 포함하지 않습니다.

export const NAV_SECTIONS = [
  { id: 'getting-started', label: '시작하기' },
  { id: 'features', label: '기능 사용법' },
  { id: 'formulas', label: '계산 방식' },
  { id: 'admin', label: '관리자 가이드' },
  { id: 'faq', label: 'FAQ' },
];

export const HERO_TRUST_CHIPS = [
  '가족 전용 화이트리스트',
  '금액 마스킹 지원',
  '모바일 읽기 전용 보호',
  '코드 기준 수식 문서화',
];

export const HERO_SAMPLE_SUMMARY = {
  asOfLabel: '가상 샘플 데이터 · 2027.01 기준',
  totalAmount: '1억 2,400만원',
  maskedTotalAmount: '••••••••원',
  cumulativeProfit: '+1,840만원',
  maskedProfit: '•••••••원',
  roiLabel: '+17.4%',
  allocations: [
    { name: '해외 주식 ETF', ratio: 52, color: '#3182F6', amount: '6,448만원', masked: '••••••원' },
    { name: '국내 주식·배당', ratio: 18, color: '#1B64DA', amount: '2,232만원', masked: '••••••원' },
    { name: '현금·단기채', ratio: 30, color: '#8B95A1', amount: '3,720만원', masked: '••••••원' },
  ],
};

export const ONBOARDING_STEPS = [
  {
    step: '01',
    title: 'Google 로그인',
    description:
      '미리 등록된 가족 Google 계정으로 로그인해 주세요. 허용 목록에 없는 계정은 안전하게 차단돼요.',
  },
  {
    step: '02',
    title: '홈 화면에 추가',
    description:
      '아래 iPhone·Android 안내에 따라 앱처럼 홈 화면에 추가하면 다음부터 아이콘 한 번으로 바로 열 수 있어요.',
  },
  {
    step: '03',
    title: '권한별 둘러보기',
    description:
      'Viewer는 모바일·PC에서 자산과 시황을 안전하게 조회하고, Admin은 스냅샷·가계부·설정까지 관리할 수 있어요.',
  },
];

export const KAKAO_INAPP_WARNING = {
  title: '카카오톡 인앱 브라우저에서 열렸다면 먼저 외부 브라우저로 이동해 주세요',
  description:
    '카카오톡·문자 내부 브라우저에서는 Google 로그인 보안 정책 때문에 로그인이 막힐 수 있어요. 화면 오른쪽 아래(또는 위) 메뉴(⋮)를 눌러 "다른 브라우저로 열기"를 선택한 뒤 Safari나 Chrome에서 진행해 주세요.',
};

export const PWA_INSTALL_TABS = [
  {
    id: 'ios',
    label: 'iPhone (Safari)',
    badge: 'iOS 권장 브라우저: Safari',
    steps: [
      'Safari 브라우저에서 AssetManager 주소를 열어 로그인해 주세요.',
      '하단 가운데의 Safari 공유 버튼(네모 위 화살표 아이콘)을 탭해 주세요.',
      '메뉴를 살짝 올려 "홈 화면에 추가"를 선택한 뒤 오른쪽 위 "추가"를 눌러 주세요.',
      '홈 화면에 생긴 AssetManager 아이콘으로 실행하면 주소창 없이 깔끔하게 열려요.',
    ],
    tip: 'iPhone에서는 Chrome 대신 기본 Safari 브라우저를 써야 "홈 화면에 추가" 메뉴가 정상 동작해요.',
  },
  {
    id: 'android',
    label: 'Android (Chrome)',
    badge: 'Android 권장 브라우저: Chrome',
    steps: [
      'Chrome 브라우저에서 AssetManager 주소를 열어 로그인해 주세요.',
      '오른쪽 위 더보기(⋮) 메뉴를 눌러 "홈 화면에 추가" 또는 "앱 설치"를 선택해 주세요.',
      '확인 창에서 "설치" 또는 "추가"를 탭해 주세요.',
      '홈 화면이나 앱 서랍에 생성된 AssetManager 아이콘으로 바로 실행할 수 있어요.',
    ],
    tip: '설치 안내 배너가 화면 아래에 바로 뜬다면 "설치" 버튼을 한 번만 눌러도 똑같이 추가돼요.',
  },
];

// 핵심 기능 6종 데이터입니다. 5개 앱 화면은 격리된 가상 샘플 DB에서 캡처한 경량 WebP 스크린샷을 사용하며,
// AI 비서 연동(MCP) 탭은 OAuth 연결 흐름 요약 카드와 예시 질문 복사 카드를 제공합니다.
export const FEATURE_SHOWCASES = [
  {
    id: 'dashboard',
    label: '대시보드·자산',
    viewportLabel: '모바일 최적 화면',
    title: '우리 가족 자산을 한눈에 보는 대시보드',
    summary:
      '총 평가 자산, 누적 수익률, 연도별 성과와 자산군 비중을 모바일과 PC에서 깔끔하게 확인할 수 있어요.',
    highlights: [
      '현금·주식·배당 자산군별 비중과 기간별 자산 추이를 한 화면에 요약해요.',
      '상단 모자이크 토글로 외부에서도 민감한 금액을 즉시 가릴 수 있어요.',
      '모바일에서는 실수 변경을 막기 위해 안전한 읽기 전용으로 동작해요.',
    ],
    screenshots: [
      {
        src: '/guide-shots/dashboard-mobile.webp',
        alt: 'AssetManager 모바일 대시보드 화면 — 가상 샘플 총 평가 자산 1억 3,580만원과 자산 추이 그래프',
        width: 780,
        height: 1688,
        frame: 'mobile',
        caption: '가상 샘플 데이터로 캡처한 모바일 자산 현황 화면',
      },
    ],
  },
  {
    id: 'expenses',
    label: '가계부·지출',
    viewportLabel: '모바일/PC 최적 화면',
    title: '카테고리별 지출 흐름과 월별 비교',
    summary:
      '카드·은행 내역을 업로드하면 자동 분류 규칙으로 정리되고, 카테고리별 추이와 예산 대비 현황을 바로 볼 수 있어요.',
    highlights: [
      '식비·주거·교통·육아 등 항목별 비중과 전월 대비 증감을 손쉽게 확인해요.',
      '중복 결제와 자동 분류 규칙을 관리자 화면에서 유연하게 관리해요.',
      '모바일에서는 최근 지출 내역과 월간 합계를 빠르게 조회해요.',
    ],
    screenshots: [
      {
        src: '/guide-shots/expenses-desktop.webp',
        alt: 'AssetManager PC 지출 관리 화면 — 가상 샘플 월별 지출 추이 막대 차트와 카테고리별 비중 도넛 차트',
        width: 1280,
        height: 786,
        frame: 'desktop',
        caption: '가상 샘플 데이터로 캡처한 PC 지출 관리 화면',
      },
    ],
  },
  {
    id: 'portfolio',
    label: '포트폴리오·리밸런싱·시뮬레이션',
    viewportLabel: 'PC 최적 화면',
    title: '위험도 진단, 동적 리밸런싱 & 백테스트',
    summary:
      '포트폴리오 내재 변동성, S&P 500 대비 배수, 공포 단계 신호, 장기 거치식·적립식 백테스트와 복리 시뮬레이션을 한곳에서 다뤄요.',
    highlights: [
      '액셀·완충 자산 분류로 내 자산을 흔드는 종목과 방어 자산을 직관적으로 구분해요.',
      '낙폭(MDD)과 VIX 지수를 결합한 공포 1~3단계 신호로 동적 비중 조절을 점검해요.',
      '과거 스냅샷 기록을 바탕으로 복리 시뮬레이션 기본 파라미터를 자동 제안해요.',
    ],
    screenshots: [
      {
        src: '/guide-shots/portfolio-desktop.webp',
        alt: 'AssetManager PC 자산 비중 점검 화면 — 가상 샘플 주식·현금·채권 비중 도넛 차트와 구성 비중 카드',
        width: 1280,
        height: 786,
        frame: 'desktop',
        caption: '가상 샘플 데이터로 캡처한 PC 자산 비중 점검 화면',
      },
    ],
  },
  {
    id: 'market',
    label: '시장·환율·종목 분석',
    viewportLabel: '모바일/PC 최적 화면',
    title: '주요 지수, 원/달러 환율, 관심종목 분석',
    summary:
      'KOSPI·KOSDAQ·S&P 500·NASDAQ 추이와 VIX, 원/달러 환율·달러인덱스(DXY), 관심종목 기본 정보를 함께 살펴볼 수 있어요.',
    highlights: [
      '직전 기말 종가 기준 기간 수익률과 고점 대비 낙폭(MDD)을 나란히 비교해요.',
      '3년 초과 장기 조회 시 주간 종가로 다운샘플링해 차트를 쾌적하게 표시해요.',
      '키움 API 환율 수집 구간과 이전 백필 구간을 투명하게 구분해요.',
    ],
    screenshots: [
      {
        src: '/guide-shots/market-desktop.webp',
        alt: 'AssetManager PC 시장 지수 분석 화면 — 가상 샘플 동적 리밸런싱 신호, 공포 1~3단계 기준표 및 S&P 500 지수 선택 영역',
        width: 1280,
        height: 818,
        frame: 'desktop',
        caption: '가상 샘플 데이터로 캡처한 PC 지수·리밸런싱 신호 화면',
      },
    ],
  },
  {
    id: 'snapshots',
    label: '스냅샷·자산 기록 관리',
    viewportLabel: 'PC 전용 관리 화면',
    title: '월말 스냅샷 마법사 & 정합성 점검',
    summary:
      '매월 자산 현황을 단계별 마법사로 안전하게 스냅샷 저장하고, 입출금·매매 기록과 대시보드 핵심 지표를 교차 검증할 수 있어요.',
    highlights: [
      '월말 스냅샷 마법사가 이전 월 대비 증감, 추가 납입금, 수익률을 자동 계산해요.',
      '자산별 잔고와 총 평가액 합계가 일치하는지 저장 전 한 번 더 확인해요.',
      '변경 작업은 관리자(Admin) 권한의 PC 화면에서만 허용해 실수를 방지해요.',
    ],
    screenshots: [
      {
        src: '/guide-shots/snapshots-desktop.webp',
        alt: 'AssetManager PC 스냅샷 생성 마법사 화면 — 가상 샘플 기준 일자, 기준 환율 및 은행 계좌 선택 단계',
        width: 1280,
        height: 786,
        frame: 'desktop',
        caption: '가상 샘플 데이터로 캡처한 PC 스냅샷 생성 마법사 화면',
      },
    ],
  },
  {
    id: 'ai-mcp',
    label: 'AI 비서 연동 (MCP)',
    viewportLabel: 'OAuth 연동 안내',
    title: 'AI 비서에게 우리 가족 자산·지출을 자연어로 물어보기',
    summary:
      'OAuth로 AssetManager MCP 서버를 AI 비서에 연결하면, 현재 비중·변동성·최근 지출·시장 상황을 대화로 바로 조회할 수 있어요.',
    highlights: [
      '읽기 전용 MCP 도구로 안전하게 요약 지표와 통계를 조회해요.',
      '연결이 더 이상 필요하지 않을 때는 AI 앱 설정 또는 관리자 화면에서 언제든 해제할 수 있어요.',
      '아래 예시 질문을 복사해 AI 비서에게 바로 물어보세요.',
    ],
    screenshots: [],
    previewMeta: {
      frame: 'mcp',
      label: 'MCP OAuth 연결 흐름 (요약)',
      metrics: [
        { label: '인증 방식', value: 'OAuth 2.0' },
        { label: '접근 권한', value: '읽기 전용' },
      ],
      steps: [
        '1. AI 앱 설정에서 AssetManager MCP 주소 등록',
        '2. Google 계정 로그인 및 읽기 권한 동의',
        '3. 연결 완료 — 아래 예시 질문으로 바로 시작',
      ],
    },
    aiPrompts: [
      {
        id: 'prompt-status',
        label: '포트폴리오 요약',
        text: '현재 내 포트폴리오의 자산군별 비중과 S&P 500 대비 변동성 배수를 요약해 줘.',
      },
      {
        id: 'prompt-expense',
        label: '월간 지출 비교',
        text: '지난달과 비교해서 이번 달 지출이 가장 크게 늘어난 카테고리 3가지를 알려줘.',
      },
      {
        id: 'prompt-signal',
        label: '리밸런싱 신호',
        text: '현재 S&P 500 ATH 대비 낙폭과 VIX 기준 동적 리밸런싱 공포 단계를 확인해 줘.',
      },
    ],
  },
];

export const FORMULA_CATEGORIES = [
  { id: 'all', label: '전체' },
  { id: 'volatility', label: '변동성·리스크' },
  { id: 'simulation', label: '시뮬레이션' },
  { id: 'rebalancing', label: '동적 리밸런싱' },
  { id: 'returns', label: '수익률·벤치마크' },
];

export const FORMULA_ENTRIES = [
  {
    id: 'portfolio-volatility',
    category: 'volatility',
    categoryLabel: '변동성·리스크',
    title: '포트폴리오 내재 변동성',
    summary: '보유 종목들의 비중과 서로 같이 흔들리는 정도(공분산)를 합쳐 연 단위 출렁임을 구해요.',
    formula: 'σₚ = √(wᵀ · Σ · w)   (연율화 계수: 252거래일 × 100²)',
    parameters: [
      '수익률 기준: 유효 종가(close_price > 0) 기반 현지 통화 일별 단순 수익률 (curr - prev) ÷ prev',
      '공분산 행렬(Σ): 표본 분산·공분산(ddof=1) 산출 후 비동기 결측 왜곡 방지를 위해 PSD(양의 준정부호) 보정',
      '현금 버킷(CASH): 공분산 행·열을 0.0으로 고정해 변동성에 기여하지 않도록 처리',
      '기간 옵션(PERIOD_DAYS_MAP): 1M(30일) / 3M(90일) / 1Y(365일), TRADING_DAYS_PER_YEAR = 252.0',
    ],
    caveats:
      '개별 종목의 현지 통화 주가 기준이므로 원/달러 환율 변동폭은 포함되지 않아요. 과거 일별 변동성을 바탕으로 한 추정치라 미래 수익을 보장하지 않아요.',
    sourceRef: 'src/backend/services/risk_service.py',
    keywords: ['변동성', '공분산', 'PSD', '252', '1M', '3M', '1Y', 'σp'],
  },
  {
    id: 'daily-volatility',
    category: 'volatility',
    categoryLabel: '변동성·리스크',
    title: '평소 하루 평균 출렁임 (일간 변동성)',
    summary: '연율화 변동성을 하루 거래일 기준으로 환산해 평소 하루에 움직일 만한 금액을 가늠해요.',
    formula: '일간 변동성(%) = 연율화 포트폴리오 변동성(%) ÷ √252\n예상 일간 변동 금액 = 총 평가액 × (일간 변동성% ÷ 100)',
    parameters: [
      'TRADING_DAYS_PER_YEAR = 252.0 (√252 ≈ 15.8745)',
      '총 평가액: 현금(원화 + 달러×환율)과 보유 종목 원화 평가액 합계',
    ],
    caveats:
      '평소 하루의 표준편차 수준을 보여주는 지표예요. 급락장이나 실적 발표일에는 이 범위를 크게 벗어날 수 있어요.',
    sourceRef: 'src/backend/services/risk_service.py',
    keywords: ['일간 변동성', '하루', '출렁임', '변동 금액', '252'],
  },
  {
    id: 'volatility-ratio',
    category: 'volatility',
    categoryLabel: '변동성·리스크',
    title: '시장 대비 변동성 배수',
    summary: '내 포트폴리오가 대표 지수(S&P 500·NASDAQ·KOSPI)보다 얼마나 더 크게 흔들리는지 배수로 보여줘요.',
    formula: '시장 대비 변동성 배수 = 포트폴리오 연율화 변동성 ÷ 기준 지수 연율화 변동성',
    parameters: [
      '비교 지수(BENCHMARK_DEFINITIONS): S&P 500(^GSPC), NASDAQ(^IXIC), KOSPI(^KS11)',
      'S&P 500 기준 배지 판정: < 0.85 안정적 / 0.85 ~ 1.15 시장 유사 / > 1.15 공격적',
      '기준 지수 변동성이 0 이하이면 안전하게 0.0 반환',
    ],
    caveats:
      '1.0배는 시장과 비슷한 수준의 출렁임을 뜻해요. 배수가 낮다고 무조건 수익이 높은 것은 아니며 위험 크기만 비교하는 지표예요.',
    sourceRef: 'src/backend/services/risk_service.py · src/frontend/src/utils/riskDomain.js',
    keywords: ['배수', 'S&P 500', 'NASDAQ', 'KOSPI', '0.85', '1.15', '안정적', '공격적'],
  },
  {
    id: 'risk-contribution',
    category: 'volatility',
    categoryLabel: '변동성·리스크',
    title: '흔들림 기여도 (위험 기여 점유율)',
    summary: '전체 포트폴리오 출렁임의 몇 %가 어떤 종목에서 나오는지 오일러 분해로 계산해요.',
    formula: 'component_volatility = wᵢ · (Σw)ᵢ ÷ σₚ\nvolatility_share(%) = (component_volatility ÷ σₚ) × 100',
    parameters: [
      '비중 대비 위험 배수(risk_weight_ratio): volatility_share ÷ weight (weight > 0일 때)',
      '현금 자산(is_cash=True): 기여 변동성과 점유율 모두 0.0%',
      '상위 위험 기여도 정렬: 비현금 자산 중 volatility_share 내림차순',
    ],
    caveats:
      '상관관계가 반대(음의 공분산)인 자산이 섞이면 기여도가 음수로 나와 전체 출렁임을 상쇄하는 것처럼 표시될 수 있어요.',
    sourceRef: 'src/backend/services/risk_service.py',
    keywords: ['기여도', '오일러', 'risk_weight_ratio', 'volatility_share', '위험 기여'],
  },
  {
    id: 'accelerator-buffer',
    category: 'volatility',
    categoryLabel: '변동성·리스크',
    title: '액셀·완충 자산 분류',
    summary: 'S&P 500 변동성을 기준으로 위험을 주도하는 자산과 충격을 흡수하는 자산을 상호 배타적으로 나눠요.',
    formula: '액셀: 비현금 AND 비중 > 0 AND 자체 변동성 ≥ S&P 500 변동성\n완충: 현금 OR (비중 > 0 AND 자체 변동성 < S&P 500 변동성)',
    parameters: [
      '기준선: 동일 조회 기간의 S&P 500 연율화 변동성',
      '경계값: 자체 변동성이 S&P 500 변동성과 정확히 같으면 액셀 자산으로 분류',
      '정렬 옵션: 공통 토글로 기여도순·비중순 전환 가능',
    ],
    caveats:
      '미보유 시뮬레이션 후보(비중 = 0)는 분류에서 제외해요. 조회 기간(1M·3M·1Y)에 따라 종목의 자체 변동성이 달라지면 분류가 바뀔 수 있어요.',
    sourceRef: 'src/frontend/src/utils/riskDomain.js',
    keywords: ['액셀', '완충', '분류', 'S&P 500', '상호 배타'],
  },
  {
    id: 'mdd-drawdown',
    category: 'volatility',
    categoryLabel: '변동성·리스크',
    title: 'MDD(최대 낙폭) & 방어력',
    summary: '기간 내 가장 높았던 고점 대비 얼마나 깊게 하락했는지(%)와 회복 흐름을 측정해요.',
    formula: 'DD(t) = ((V(t) - Peak(t)) ÷ Peak(t)) × 100(%)   /   MDD = min(DD(t))',
    parameters: [
      'Peak(t): 시점 t까지의 누적 최고가 또는 누적 최고 평가액',
      '수익률 시계열 입력 시(compute_drawdown_series_from_returns): 초기 지수 100.0에서 누적 전개 후 동일 공식 적용',
      '반올림 규칙: 소수점 둘째 자리 반올림 (0.0 이하 값)',
    ],
    caveats:
      'MDD는 손실의 최대 깊이를 보여줄 뿐 회복 기간까지 반영하지는 않아요. 시계열이 비어 있으면 0.0을 반환해요.',
    sourceRef: 'src/backend/services/timeseries_metrics.py',
    keywords: ['MDD', '낙폭', 'Drawdown', '방어력', '100.0', '고점'],
  },
  {
    id: 'allocation-backtest',
    category: 'simulation',
    categoryLabel: '시뮬레이션',
    title: '거치식·적립식 자산배분 백테스트',
    summary: 'S&P 500(^GSPC) 일봉 종가와 현금 비중 조합으로 장기 성과를 단일 백테스트 코어에서 비교해요.',
    formula: '주식 평가액 = 총 평가액 × (목표 주식 비중 ÷ 100)\n현금 잔고 = 총 평가액 - 주식 평가액',
    parameters: [
      '기간 프리셋: 5Y / 10Y / 20Y / 30Y / ALL (^GSPC 일봉 종가 기준)',
      '리밸런싱 주기(RebalancingCycle): monthly / yearly / none (마지막 거래일 말일·금요일 보정)',
      '투자 모드: lump_sum(거치식, 초기 자본 100.0) / recurring(적립식, 매년 첫 거래일 납입)',
      '적립식 CAGR 보정: 추가 입금 왜곡을 빼기 위해 동일 파라미터의 거치식(initial_capital=100.0) 코어를 재사용',
      '동적 백테스트 기본 티어: 1단계(-10%, VIX 25 → 75%), 2단계(-20%, VIX 30 → 90%), 3단계(-30%, VIX 40 → 100%)',
    ],
    caveats:
      '실제 백테스트 코어(simulation_backtest.py)는 현금 잔고에 별도 연이율을 붙이지 않는 무이자(0%) 현금 가정으로 계산하며, 매매 수수료·세금·배당 재투자는 제외해요.',
    sourceRef: 'src/backend/services/simulation_backtest.py · simulation_service.py',
    keywords: ['백테스트', '거치식', '적립식', '^GSPC', '리밸런싱', 'CAGR', '현금'],
  },
  {
    id: 'compound-estimation',
    category: 'simulation',
    categoryLabel: '시뮬레이션',
    title: '복리 시뮬레이션 기본 파라미터 추정',
    summary: '과거 계좌 스냅샷 기록을 분석해 연평균 수익률, 연평균 납입금, 최신 자산 합계를 자동 제안해요.',
    formula: '연평균 추가 납입금 = Σ period_deposit ÷ (total_days ÷ 365.25)\n연평균 수익률(%) = ((∏(1 + max(rᵢ, -99.9) ÷ 100))^(1/n) - 1) × 100',
    parameters: [
      '최소 데이터 조건: 최초~최신 스냅샷 날짜 차이 365일 이상 (미만이면 has_enough_data = False)',
      '연평균 수익률(annual_roi_avg): DashboardService 연도별 ROI 목록의 기하평균',
      '초기 자산 제안값(latest_total_valuation): 최신 snapshot_date 기준 total_valuation 합계',
    ],
    caveats:
      '과거 스냅샷 기록이 1년 미만이면 자동 제안값이 0으로 표시돼요. 미래 시장 수익률이 과거 기하평균과 같다는 가정은 아니므로 참고치로 조정해 사용해 주세요.',
    sourceRef: 'src/backend/services/simulation_service.py',
    keywords: ['복리', '기하평균', '스냅샷', '365', '납입금', 'annual_roi_avg'],
  },
  {
    id: 'fear-state-machine',
    category: 'rebalancing',
    categoryLabel: '동적 리밸런싱',
    title: '공포 단계 및 알림 상태 머신',
    summary: 'S&P 500 누적 최고가(ATH) 대비 낙폭과 VIX 조건을 AND 결합해 공포 단계와 환원 신호를 판정해요.',
    formula: 'raw_stage: 상위 3 → 2 → 1 우선 판정\n충족 조건 = (mdd_pct ≤ mdd_threshold) AND (당일 VIX 또는 직전 N일 최고 VIX ≥ vix_threshold)',
    parameters: [
      '기본 주식 비중 상수: BASE_STOCK_RATIO = 70.0%',
      '기본 단계 임계값(RebalancingAlertConfig): 1단계 조정장(MDD ≤ -9.5%, VIX ≥ 20.0 → 80%) / 2단계 약세장(MDD ≤ -19.0%, VIX ≥ 30.0 → 90%) / 3단계 패닉/위기(MDD ≤ -29.0%, VIX ≥ 40.0 → 95%)',
      '연속 확정/쿨다운/환원: vix_lookback_days = 20거래일, confirm_days = 3거래일, initial_alert_cooldown_days = 5거래일, 환원 조건(MDD > -2.0% AND VIX < 20.0) recovery_confirm_days = 20거래일',
      '국면 전이(SignalPhase): NORMAL → FEAR_WATCH → FEAR_CONFIRMED → FEAR_HOLD → RECOVERY_WATCH → RECOVERY_READY (데이터 없음: NO_DATA)',
      '알림 이벤트(SignalEventType): FEAR_INITIAL, FEAR_CONFIRMED, RECOVERY_TRIGGERED',
    ],
    caveats:
      'settings.toml의 [rebalancing_alert] 설정으로 단계별 임계값과 일수를 재정의할 수 있어요. 미확정 1단계 쿨다운 중에도 2·3단계 상위 신호는 즉시 알림을 허용해요.',
    sourceRef: 'src/backend/services/rebalancing_signal_service.py · src/backend/config.py',
    keywords: [
      'BASE_STOCK_RATIO',
      '70.0%',
      '공포',
      'VIX',
      'ATH',
      'FEAR_INITIAL',
      'FEAR_CONFIRMED',
      'RECOVERY_TRIGGERED',
      'RECOVERY_READY',
      '상태 머신',
    ],
  },
  {
    id: 'period-return',
    category: 'returns',
    categoryLabel: '수익률·벤치마크',
    title: '기간 수익률 (직전 기말 종가 기준)',
    summary: '조회 기간 첫 거래일 바로 직전 거래일 종가를 기준가로 삼아 끊김 없는 수익률을 계산해요.',
    formula: '기간 수익률(%) = ((end_price - base_price) ÷ base_price) × 100',
    parameters: [
      '기준가(base_price): 조회 구간 [start_date, end_date] 첫 거래일 직전(date < first_date) 마지막 유효 종가 (부재 시 구간 첫 거래일 종가로 폴백)',
      '기간 상수(PERIOD_LOOKBACK_DAYS): 1W=7, 1M=30, 3M=90, 6M=180, 1Y=365',
      'YTD 및 미지원 기간 폴백: 당해 1월 1일 ~ 기준일',
      '반올림 및 빈 데이터: 소수점 둘째 자리 반올림, 구간 내 유효 데이터 부재 시 0.0',
    ],
    caveats:
      '첫 거래일 시초가가 아니라 직전 기말 종가를 쓰기 때문에 전월 말·전년 말 기준 공식 지수 수익률과 일관되게 맞물려요.',
    sourceRef: 'src/backend/services/timeseries_metrics.py',
    keywords: ['기간 수익률', '직전 기말', '1W=7', '1M=30', '3M=90', '6M=180', '1Y=365', 'YTD'],
  },
];

export const ADMIN_CHECKLISTS = [
  {
    id: 'monthly-snapshot',
    number: '01',
    title: '월말 스냅샷 마법사 & 정합성 체크',
    summary: '매월 말일 기준 자산 현황과 추가 납입금을 안전하게 기록하고 검증해요.',
    steps: [
      '스냅샷 저장 전에 키움증권 동기화 및 최신 환율·시세 갱신이 끝났는지 확인해요.',
      'PC 관리 화면의 월말 스냅샷 마법사를 열어 당월 추가 입금·출금(period_deposit) 내역을 점검해요.',
      '저장 직전 총 평가액 합계, 계좌별 잔고, 전월 대비 수익·ROI 수치가 정상 범위인지 대조해요.',
      '저장 후 대시보드 누적 수익·연도별 수익·최근 스냅샷 표가 서로 일치하는지 확인해요.',
    ],
  },
  {
    id: 'expense-upload',
    number: '02',
    title: '가계부 파일 업로드 & 자동 분류 규칙',
    summary: '카드·은행 명세서를 일괄 업로드하고 카테고리 자동 분류를 관리해요.',
    steps: [
      '카드사·은행에서 내려받은 최신 명세서 파일을 PC 가계부 업로드 화면에 등록해요.',
      '중복 결제나 취소 건이 잘못 포함되지 않았는지 미리보기 목록을 확인해요.',
      '미분류 항목은 키워드 기반 자동 분류 규칙에 추가해 다음 달부터 자동으로 정리되도록 해요.',
      '업로드 완료 후 월간 총 지출과 주요 카테고리 증감이 평소 패턴과 맞는지 살펴봐요.',
    ],
  },
  {
    id: 'market-sync',
    number: '03',
    title: '키움증권 연동·시세 갱신·관심종목',
    summary: '시세·환율·관심종목 데이터를 최신 상태로 유지하는 점검 절차예요.',
    steps: [
      '국내·해외 휴장일 여부를 확인하고, 시세 갱신 후 누락된 종가(0원 등)가 없는지 봐요.',
      '키움증권 API 토큰·연동 상태에 오류가 나면 관리자 로그와 설정 값을 먼저 확인해요.',
      '원/달러 환율 수집 구간과 ^GSPC·^VIX 일봉 최신 날짜가 오늘 거래일과 맞는지 점검해요.',
      '관심종목 목록에 새로 추적할 티커를 추가하거나 더 이상 보지 않는 항목을 정리해요.',
    ],
  },
  {
    id: 'db-settings',
    number: '04',
    title: 'DB 백업·SQL 탐색기·시스템 설정',
    summary: '운영 데이터 변경 전 백업 원칙과 읽기 전용 조회·설정 점검 가이드예요.',
    steps: [
      '스키마 변경이나 주요 작업 전에는 ./backups 폴더에 최신 백업 파일이 생성됐는지 확인해요.',
      '데이터 조사가 필요할 때는 SQL 탐색기에서 SELECT 조회만 실행해 원본 훼손을 예방해요.',
      '가족 Google 계정 화이트리스트(admin/viewer)와 [rebalancing_alert] 임계값을 주기적으로 점검해요.',
      '이상 수치나 오류 징후가 보이면 즉시 직전 백업본으로 복원한 뒤 원인을 파악해요.',
    ],
  },
];

export const CONVENIENCE_FEATURES = [
  {
    id: 'masking',
    title: '금액 마스킹 / 모자이크',
    description: '버튼 한 번으로 자산과 수익 금액을 가려 공공장소에서도 편하게 화면을 볼 수 있어요.',
  },
  {
    id: 'mobile-readonly',
    title: '모바일 읽기 전용 보호',
    description: '스마트폰에서는 실수로 데이터를 수정하거나 삭제하지 못하도록 조회 중심으로 보호해요.',
  },
  {
    id: 'role-separation',
    title: '역할별 권한 분리',
    description: 'Admin과 Viewer 권한을 분리해 가족 구성원은 안심하고 둘러보고 관리 작업만 제한해요.',
  },
  {
    id: 'pwa-update',
    title: 'PWA 업데이트 안내',
    description: '새 버전이 배포되면 앱 화면에 업데이트 알림이 떠서 손쉽게 최신 기능을 적용할 수 있어요.',
  },
];

export const FAQ_ITEMS = [
  {
    id: 'faq-security',
    question: '이 매뉴얼 페이지(/guide)는 로그인 없이 열리는데 안전한가요?',
    answer:
      '네, 안전해요. /guide 페이지는 실제 가족 이름, 이메일, 계좌번호, 운영 DB 금액을 전혀 포함하지 않고 가상 샘플 데이터만 보여줘요. 또한 X-Robots-Tag: noindex, nofollow 헤더와 robots.txt(Disallow: /)로 검색엔진 수집을 차단하고 있어요.',
  },
  {
    id: 'faq-roles',
    question: 'Viewer(가족) 권한과 Admin(관리자) 권한은 무엇이 다른가요?',
    answer:
      'Viewer는 대시보드, 자산 현황, 가계부, 포트폴리오 진단, 시장·환율 분석을 읽기 전용으로 조회할 수 있어요. 스냅샷 저장, 가계부 파일 업로드, 분류 규칙 수정, 시세 동기화, DB/시스템 설정 같은 변경 작업은 Admin 권한에서만 가능해요.',
  },
  {
    id: 'faq-kakao',
    question: '카카오톡에서 링크를 눌렀는데 Google 로그인이 막혀요.',
    answer:
      'Google 보안 정책상 카카오톡·문자 내부의 인앱 브라우저에서는 로그인이 제한돼요. 화면 메뉴(⋮)에서 "다른 브라우저로 열기"를 눌러 iPhone은 Safari, Android는 Chrome에서 다시 접속해 주세요.',
  },
  {
    id: 'faq-mobile-readonly',
    question: '왜 모바일 화면에서는 스냅샷이나 가계부를 직접 수정할 수 없나요?',
    answer:
      '작은 화면에서 이동 중에 터치 실수로 중요한 자산 기록이나 가계부 내역을 지우는 일을 막기 위해서예요. 수정·업로드·관리는 넓은 PC 화면에서 안전하게 진행하도록 설계했어요.',
  },
  {
    id: 'faq-mcp-revoke',
    question: 'AI 비서 연동(MCP) OAuth 연결을 나중에 해제할 수 있나요?',
    answer:
      '물론이에요. 연결된 AI 앱의 연동/커넥터 설정에서 AssetManager 연결을 제거하거나, 관리자가 서버의 OAuth 세션을 정리하면 즉시 접근 권한이 차단돼요.',
  },
  {
    id: 'faq-data-timing',
    question: '대시보드 수치와 시세는 언제 기준으로 반영되나요?',
    answer:
      '시장 지수와 종가는 장 마감 및 정기 동기화 시점에 맞춰 반영되고, 자산 추이와 연도별 수익률은 저장된 월말 스냅샷과 거래 기록을 기준으로 계산돼요. 구체적인 수식은 위 계산 방식 & 지표 사전에서 확인할 수 있어요.',
  },
];
