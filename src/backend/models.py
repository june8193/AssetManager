from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, func, ForeignKey, Float, Date, Enum, UniqueConstraint, event
from sqlalchemy.orm import relationship
from .database import Base
import datetime

class TargetRatio(Base):
    """자산 배분 목표 비중을 저장하는 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        category_name (str): 카테고리 명 (예: '주식', '국내주식')
        category_type (str): 카테고리 구분 ('major', 'sub')
        target_percentage (float): 목표 비중 (%)
        parent_category (str): 상위 카테고리 명 (중분류인 경우 대분류 명)
        updated_at (datetime): 수정 일시
    """
    __tablename__ = "target_ratios"

    id = Column(Integer, primary_key=True, index=True)
    category_name = Column(String, index=True, nullable=False)
    category_type = Column(String, nullable=False) # 'major', 'sub'
    target_percentage = Column(Float, default=0.0)
    parent_category = Column(String, nullable=True)
    mode = Column(String, nullable=True) # 'absolute', 'relative'
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

class Watchlist(Base):
    """관심종목 정보를 저장하는 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        stock_code (str): 종목코드 (예: '005930') (Unique)
        stock_name (str): 종목명 (예: '삼성전자')
    """
    __tablename__ = "watchlist"

    id = Column(Integer, primary_key=True, index=True)
    stock_code = Column(String, unique=True, index=True, nullable=False)
    stock_name = Column(String, nullable=False)
    country = Column(String, default="KR", nullable=False) # 'KR' (국내), 'US' (미국)

class Stock(Base):
    """주식 종목 정보를 저장하는 모델입니다.
    
    Attributes:
        stock_code (str): 종목코드 (PK) (예: '005930')
        stock_name (str): 종목명 (예: '삼성전자')
        market (str): 시장 구분 (예: 'KOSPI', 'KOSDAQ')
    """
    __tablename__ = "stocks"

    stock_code = Column(String, primary_key=True, index=True)
    stock_name = Column(String, index=True, nullable=False)
    market = Column(String, nullable=False)

class SyncHistory(Base):
    """주식 종목 동기화 이력을 저장하는 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        last_sync_at (datetime): 마지막 동기화 완료 일시
    """
    __tablename__ = "sync_history"

    id = Column(Integer, primary_key=True, index=True)
    last_sync_at = Column(DateTime, default=datetime.datetime.now)

# --- 원장 기반 자산 관리 신규 모델 (Phase 1) ---

class User(Base):
    """자산의 실제 소유자 정보를 저장하는 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        name (str): 사용자 이름
        created_at (datetime): 생성 일시
    """
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now)

    accounts = relationship("Account", back_populates="user")

class Account(Base):
    """증권사, 은행, 연금 등의 개별 계좌 정보를 저장하는 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        user_id (int): 사용자 식별자 (FK)
        name (str): 계좌 이름 (예: '5526-9093')
        provider (str): 금융 기관 (예: 'KB증권', '신한은행')
        alias (str): 계좌 별칭 (예: '(일반 주식)')
        account_type (str): 계좌 종류 (BROKERAGE, BANK)
        created_at (datetime): 생성 일시
        is_active (bool): 계좌 활성화 여부
    """
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String, nullable=False)
    provider = Column(String, nullable=False)
    alias = Column(String, nullable=True)
    account_type = Column(String, default="BROKERAGE", nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now)
    is_active = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="accounts")
    transactions = relationship("Transaction", back_populates="account")
    snapshots = relationship("AccountSnapshot", back_populates="account")

class Asset(Base):
    """거래 대상 종목, 통화, 상품 정보를 저장하는 마스터 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        ticker (str): 티커 또는 심볼 (예: 'AAPL', 'KRW', '005930')
        name (str): 자산 이름 (예: '애플', '원화예수금', '삼성전자')
        category (str): 자산 카테고리 (주식, 채권, 현금 등)
    """
    __tablename__ = "assets"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    major_category = Column(String, nullable=False) # 대분류 (예: 주식, 채권, 현금)
    sub_category = Column(String, nullable=False)   # 중분류 (예: 해외주식, 국내주식, 원화예수금)
    country = Column(String, nullable=False, default="KR") # 국가 (KR, US 등)

    transactions = relationship("Transaction", foreign_keys="[Transaction.asset_id]", back_populates="asset")

# 자산 대분류 및 중분류 유효성 검증 규칙 정의
VALID_CATEGORIES = {
    "현금": ["원화예수금", "달러예수금"],
    "주식": ["코어(지수)", "알파(성장)"],
    "채권": ["미국장기채", "미국단기채", "한국장기채", "한국단기채"]
}

@event.listens_for(Asset, 'before_insert')
@event.listens_for(Asset, 'before_update')
def validate_asset_categories(mapper, connection, target):
    """자산의 대분류와 중분류가 유효한 조합인지 검증합니다.
    
    Args:
        mapper: SQLAlchemy mapper 객체.
        connection: DB 커넥션 객체.
        target (Asset): 검증 대상이 되는 자산 인스턴스.
        
    Raises:
        ValueError: 대분류 또는 중분류가 유효하지 않은 경우.
    """
    major = target.major_category
    sub = target.sub_category
    
    if major not in VALID_CATEGORIES:
        raise ValueError(f"유효하지 않은 대분류입니다: '{major}'. 허용 범위: {list(VALID_CATEGORIES.keys())}")
        
    valid_subs = VALID_CATEGORIES[major]
    if sub not in valid_subs:
        raise ValueError(f"유효하지 않은 중분류입니다: '{sub}'. 대분류 '{major}'에 허용된 중분류: {valid_subs}")

class Transaction(Base):
    """거래 원장 데이터를 기록하는 핵심 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        account_id (int): 계좌 식별자 (FK)
        asset_id (int): 거래 자산 또는 환전 출발 자산 식별자 (FK)
        target_asset_id (Optional[int]): 환전 도착 자산 식별자 (FK, EXCHANGE 거래 시)
        transaction_date (date): 거래 일자
        type (str): 거래 유형 (INITIAL_BALANCE, DEPOSIT, WITHDRAW, BUY, SELL, INTEREST, TAX, CASH_ADJUSTMENT, EXCHANGE)
        quantity (float): 수량 (또는 환전 도착 수량)
        price (float): 거래 단가
        total_amount (float): 총 거래 금액 (quantity * price 또는 환전 출발 금액)
        currency (str): 통화 (KRW, USD 등)
        exchange_rate (float): 거래 당시 적용 환율
        memo (str): 메모
        source (str): 거래 발생 출처 (MANUAL, AUTO_KIWOOM 등)
        external_id (str): 외부 식별자
        transfer_pair_id (str): 이체 연동 고유 식별자 (UUID)
    """
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    asset_id = Column(Integer, ForeignKey("assets.id"), nullable=False)
    target_asset_id = Column(Integer, ForeignKey("assets.id"), nullable=True)
    transaction_date = Column(Date, nullable=False)
    type = Column(String, nullable=False)  # INITIAL_BALANCE, DEPOSIT, WITHDRAW, BUY, SELL, INTEREST, TAX, CASH_ADJUSTMENT, EXCHANGE
    quantity = Column(Float, default=0.0)
    price = Column(Float, default=0.0)
    total_amount = Column(Float, nullable=False)
    currency = Column(String, nullable=False)
    exchange_rate = Column(Float, nullable=True)
    memo = Column(String, nullable=True)
    source = Column(String, nullable=False, default="MANUAL")
    external_id = Column(String, nullable=True, index=True)
    transfer_pair_id = Column(String, nullable=True, index=True)


    account = relationship("Account", back_populates="transactions")
    asset = relationship("Asset", foreign_keys=[asset_id], back_populates="transactions")
    target_asset = relationship("Asset", foreign_keys=[target_asset_id])

    def __init__(self, **kwargs):
        kwargs.pop("account_display_name", None)
        kwargs.pop("asset_name", None)
        kwargs.pop("asset_ticker", None)
        kwargs.pop("target_asset_name", None)
        kwargs.pop("target_asset_ticker", None)
        super().__init__(**kwargs)

    @property
    def account_display_name(self):
        """거래가 발생한 계좌의 표시 이름을 반환합니다."""
        if not self.account:
            return None
        parts = []
        if self.account.provider:
            parts.append(self.account.provider)
        if self.account.alias:
            parts.append(f"({self.account.alias})")
        elif self.account.name:
            parts.append(f"({self.account.name})")
        return " ".join(parts)

    @property
    def asset_name(self):
        """거래 대상 자산의 이름을 반환합니다."""
        return self.asset.name if self.asset else None

    @property
    def asset_ticker(self):
        """거래 대상 자산의 티커(심볼)를 반환합니다."""
        return self.asset.ticker if self.asset else None

    @property
    def target_asset_name(self):
        """환전 상대 자산의 이름을 반환합니다."""
        return self.target_asset.name if self.target_asset else None

    @property
    def target_asset_ticker(self):
        """환전 상대 자산의 티커(심볼)를 반환합니다."""
        return self.target_asset.ticker if self.target_asset else None

class AccountSnapshot(Base):
    """주기적으로 계산된 계좌의 상태를 캐싱하는 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        account_id (int): 계좌 식별자 (FK)
        snapshot_date (date): 기준 일자
        period_deposit (float): 해당 기간 추가 입금액
        total_valuation (float): 현재 총 평가액
        total_profit (float): 총 수익
    """
    __tablename__ = "account_snapshots"
    __table_args__ = (
        UniqueConstraint("account_id", "snapshot_date", name="idx_account_snapshot_unique"),
    )

    id = Column(Integer, primary_key=True, index=True)
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False)
    snapshot_date = Column(Date, nullable=False)
    period_deposit = Column(Float, default=0.0) # 해당 기간 추가 입금액 (또는 자본 변동)
    total_valuation = Column(Float, default=0.0)
    total_profit = Column(Float, default=0.0)

    account = relationship("Account", back_populates="snapshots")

class ExchangeRate(Base):
    """특정 날짜의 환율 정보를 저장하는 모델입니다.
    
    Attributes:
        id (int): 고유 식별자 (PK)
        date (date): 환율 기준 일자 (Unique)
        currency (str): 통화 (기본값 'USD')
        rate (float): 환율
        created_at (datetime): 생성 일시
    """
    __tablename__ = "exchange_rates"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, unique=True, index=True, nullable=False)
    currency = Column(String, default="USD", nullable=False)
    rate = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now)


class HistoricalPrice(Base):
    """주요 지수 및 관심 종목의 일별 역사적 종가 정보를 캐싱하는 모델입니다."""
    __tablename__ = "historical_prices"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String, index=True, nullable=False)
    price_date = Column(Date, index=True, nullable=False)
    close_price = Column(Float, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.now, onupdate=datetime.datetime.now)

    # 동일한 티커의 동일 날짜 데이터는 유일해야 합니다.
    __table_args__ = (
        UniqueConstraint('ticker', 'price_date', name='_ticker_date_uc'),
    )


class SectorETF(Base):
    """섹터별 대표 ETF 정보를 저장하는 모델입니다."""
    __tablename__ = "sector_etfs"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    country = Column(String, nullable=False, default="KR")  # 'KR' 또는 'US'


class CustomSector(Base):
    """사용자가 직접 구성하는 커스텀 섹터 마스터 모델입니다."""
    __tablename__ = "custom_sectors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True, nullable=False)
    country = Column(String, nullable=False, default="KR")  # 'KR' 또는 'US'
    created_at = Column(DateTime, default=datetime.datetime.now)

    stocks = relationship("CustomSectorStock", back_populates="sector", cascade="all, delete-orphan")


class CustomSectorStock(Base):
    """커스텀 섹터에 포함된 종목 정보를 저장하는 모델입니다."""
    __tablename__ = "custom_sector_stocks"

    id = Column(Integer, primary_key=True, index=True)
    sector_id = Column(Integer, ForeignKey("custom_sectors.id", ondelete="CASCADE"), nullable=False)
    stock_code = Column(String, index=True, nullable=False)  # '005930' 혹은 'NVDA' 등
    stock_name = Column(String, nullable=False)
    shares_outstanding = Column(Float, default=0.0)  # 발행주식수 (시총가중 계산용)

    sector = relationship("CustomSector", back_populates="stocks")

    __table_args__ = (
        UniqueConstraint('sector_id', 'stock_code', name='_sector_stock_uc'),
    )


class SystemSetting(Base):
    """시스템 기본 설정 및 무위험 수익률 등을 저장하는 키-값 형태의 모델입니다.
    
    Attributes:
        key (str): 설정 키 (PK, 예: 'risk_free_rate')
        value (str): 설정 값 (예: '3.5')
        updated_at (datetime): 수정 일시
    """
    __tablename__ = "system_settings"

    key = Column(String(50), primary_key=True)
    value = Column(String(255), nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.now, onupdate=datetime.datetime.now)


# --- 지출 모니터링 전용 모델 ---

class PaymentMethod(Base):
    """결제수단(은행 계좌, 신용카드, 체크카드, 지역화폐 등) 마스터 정보를 관리하는 모델입니다.

    Attributes:
        id (int): 고유 식별자 (PK)
        owner (str): 소유주 (예: '장준', '성은')
        institution (str): 금융기관/카드사 (예: '현대카드', '카카오뱅크')
        alias (str): 결제수단 별칭 (예: '장준 현대카드')
        account_number (str): 계좌번호 또는 카드 식별번호 (예: '3333', '1002')
        is_active (bool): 활성화 여부
        created_at (datetime): 생성 일시
    """
    __tablename__ = "payment_methods"

    id = Column(Integer, primary_key=True, index=True)
    owner = Column(String, nullable=False, index=True)
    institution = Column(String, nullable=False, index=True)
    alias = Column(String, nullable=True)
    account_number = Column(String, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now)

    expenses = relationship("Expense", back_populates="payment_method")



class ExpenseCategory(Base):
    """지출 카테고리 마스터 정보를 관리하는 모델입니다.

    Attributes:
        id (int): 고유 식별자 (PK)
        name (str): 카테고리명 (예: '식비/카페', '쇼핑')
        color (str): UI 및 차트 표시용 HEX 색상 코드 (예: '#FF6B6B')
        is_default (bool): 시스템 기본 카테고리 여부
        created_at (datetime): 생성 일시
    """
    __tablename__ = "expense_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    color = Column(String, nullable=False, default="#95A5A6")
    is_default = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now)

    expenses = relationship("Expense", back_populates="category")
    rules = relationship("ExpenseRule", back_populates="category", cascade="all, delete-orphan")


class Expense(Base):
    """지출 거래 내역 원장을 저장하는 모델입니다.

    Attributes:
        id (int): 고유 식별자 (PK)
        transaction_date (datetime): 거래 일시
        year_month (str): 정산 대상 년월 (예: '2026-08')
        merchant (str): 가맹점명 또는 거래 내용
        amount (float): 지출 금액 (원)
        payment_method_id (int): 결제수단 FK (선택)
        owner (str): 소유주 (예: '장준', '성은')
        institution (str): 금융기관/카드사 (예: '현대카드', '카카오뱅크')
        category_id (int): 카테고리 FK (선택)
        is_excluded (bool): 통계 집계 제외 여부 (기본 0/False)
        memo (str): 비고 및 사용자 메모
        source_file (str): 데이터 출처 파일명
        created_at (datetime): 생성 일시
    """
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)
    transaction_date = Column(DateTime, nullable=False, index=True)
    year_month = Column(String, nullable=False, index=True)
    merchant = Column(String, nullable=False, index=True)
    amount = Column(Float, nullable=False)
    payment_method_id = Column(Integer, ForeignKey("payment_methods.id", ondelete="SET NULL"), nullable=True, index=True)
    owner = Column(String, nullable=False, index=True)
    institution = Column(String, nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("expense_categories.id", ondelete="SET NULL"), nullable=True, index=True)
    is_excluded = Column(Boolean, default=False, nullable=False)
    memo = Column(String, nullable=True)
    source_file = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.now)

    payment_method = relationship("PaymentMethod", back_populates="expenses")
    category = relationship("ExpenseCategory", back_populates="expenses")


class ExpenseRule(Base):
    """가맹점 키워드 기반 지출 자동분류 규칙을 저장하는 모델입니다.

    Attributes:
        id (int): 고유 식별자 (PK)
        keyword (str): 매칭 대상 가맹점 키워드 (고유 인덱스)
        category_id (int): 매칭 시 자동 지정할 카테고리 FK (외래키, CASCADE, Nullable)
        is_excluded (bool): 통계 집계 제외 여부 (True인 경우 카테고리 미지정)
        created_at (datetime): 생성 일시
    """
    __tablename__ = "expense_rules"

    id = Column(Integer, primary_key=True, index=True)
    keyword = Column(String, unique=True, index=True, nullable=False)
    category_id = Column(Integer, ForeignKey("expense_categories.id", ondelete="CASCADE"), nullable=True, index=True)
    is_excluded = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now)

    category = relationship("ExpenseCategory", back_populates="rules")


class SimulationPreset(Base):
    """동적 리밸런싱 시뮬레이션 전략 프리셋을 저장하는 모델입니다.

    Attributes:
        id (int): 고유 식별자 (PK)
        name (str): 전략 프리셋 고유 명칭 (Unique)
        description (str): 전략 설명 (선택)
        base_stock_ratio (float): 평상시 기본 주식 비중 (%)
        rebalancing_period (str): 리밸런싱 점검 주기 ('monthly', 'yearly', 'none')
        investment_mode (str): 투자 운용 방식 ('recurring' | 'lump_sum')
        annual_deposit (float): 연간 추가 적립금 (원)
        period (str): 백테스트 기간 ('5Y', '10Y', '20Y', '30Y', 'ALL')
        tiers_json (str): 다단계 공포 매수 조건 JSON 문자열
        created_at (datetime): 생성 일시
        updated_at (datetime): 수정 일시
    """
    __tablename__ = "simulation_presets"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, index=True, nullable=False)
    description = Column(String, nullable=True)
    base_stock_ratio = Column(Float, default=60.0, nullable=False)
    rebalancing_period = Column(String(20), default="monthly", nullable=False)
    investment_mode = Column(String(20), default="recurring", nullable=False)
    annual_deposit = Column(Float, default=20000000.0, nullable=False)
    period = Column(String(10), default="5Y", nullable=False)
    tiers_json = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now)
    updated_at = Column(DateTime, default=datetime.datetime.now, onupdate=datetime.datetime.now)


def utc_now_naive() -> datetime.datetime:
    """SQLite DateTime 컬럼과 호환되는 UTC naive 현재 시각을 반환합니다."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class AuthSession(Base):
    """사용자 인증 세션 모델입니다.

    쿠키에 저장되는 원문 토큰의 SHA-256 해시만 DB에 영속화하여 세션 탈취 위험을 낮춥니다.

    Attributes:
        id (int): 세션 고유 ID
        token_hash (str): 원문 세션 토큰의 SHA-256 해시 (고유 인덱스)
        email (str): 정규화된 사용자 이메일 (소문자)
        name (str | None): 사용자 표시 이름
        picture (str | None): 사용자 프로필 이미지 URL
        created_at (datetime): 세션 생성 시각 (UTC naive)
        expires_at (datetime): 세션 만료 시각 (UTC naive)
        revoked_at (datetime | None): 세션 폐기 시각 (NULL이면 활성 상태)
    """
    __tablename__ = "auth_sessions"

    id = Column(Integer, primary_key=True, index=True)
    token_hash = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(255), index=True, nullable=False)
    name = Column(String(255), nullable=True)
    picture = Column(String(1024), nullable=True)
    created_at = Column(DateTime, default=utc_now_naive, nullable=False)
    expires_at = Column(DateTime, index=True, nullable=False)
    revoked_at = Column(DateTime, nullable=True)


class OAuthClient(Base):
    """OAuth 2.1 동적 등록(DCR) 및 Admin 사전 등록 클라이언트 모델입니다.

    client_secret 원문은 저장하지 않고 SHA-256 해시만 보관합니다.

    Attributes:
        id (int): 내부 기본키
        client_id (str): OAuth 클라이언트 식별자 (고유 인덱스)
        client_secret_hash (str | None): client_secret의 SHA-256 해시
        client_name (str): 클라이언트 표시 이름
        redirect_uris_json (str): 허용된 리디렉션 URI 목록(JSON 배열 문자열)
        is_dynamic (bool): 동적 클라이언트 등록(DCR) 여부
        token_endpoint_auth_method (str): 토큰 엔드포인트 인증 방식 ('none' 또는 'client_secret_post')
        created_by_email (str | None): 사전 등록한 관리자 이메일
        created_at (datetime): 생성 시각 (UTC naive)
        last_used_at (datetime | None): 마지막 사용 시각 (UTC naive)
    """
    __tablename__ = "oauth_clients"

    id = Column(Integer, primary_key=True, index=True)
    client_id = Column(String(128), unique=True, index=True, nullable=False)
    client_secret_hash = Column(String(64), nullable=True)
    client_name = Column(String(255), nullable=False)
    redirect_uris_json = Column(Text, nullable=False)
    is_dynamic = Column(Boolean, default=False, nullable=False, index=True)
    token_endpoint_auth_method = Column(String(64), default="none", nullable=False)
    created_by_email = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=utc_now_naive, nullable=False, index=True)
    last_used_at = Column(DateTime, nullable=True)

    connections = relationship(
        "OAuthConnection",
        back_populates="client",
        cascade="all, delete-orphan",
    )


class OAuthAuthorizationCode(Base):
    """OAuth 2.1 1회용 인가 코드 모델입니다.

    인가 코드 원문의 SHA-256 해시 및 PKCE S256 챌린지 정보를 저장합니다.

    Attributes:
        id (int): 기본키
        code_hash (str): 인가 코드 원문의 SHA-256 해시 (고유 인덱스)
        client_id (str): 연결된 OAuth 클라이언트 ID
        user_email (str): 인가한 사용자의 정규화 이메일
        redirect_uri (str): 인가 요청 시 검증된 리디렉션 URI
        code_challenge (str): PKCE S256 code_challenge
        code_challenge_method (str): PKCE 방식 (기본값 'S256')
        resource (str | None): RFC 8707 대상 리소스 URI
        scope (str | None): 승인된 스코프 문자열
        created_at (datetime): 발급 시각 (UTC naive)
        expires_at (datetime): 만료 시각 (UTC naive)
        used_at (datetime | None): 사용 시각 (1회용 보장)
    """
    __tablename__ = "oauth_authorization_codes"

    id = Column(Integer, primary_key=True, index=True)
    code_hash = Column(String(64), unique=True, index=True, nullable=False)
    client_id = Column(
        String(128),
        ForeignKey("oauth_clients.client_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_email = Column(String(255), index=True, nullable=False)
    redirect_uri = Column(String(2048), nullable=False)
    code_challenge = Column(String(128), nullable=False)
    code_challenge_method = Column(String(16), default="S256", nullable=False)
    resource = Column(String(1024), nullable=True)
    scope = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=utc_now_naive, nullable=False)
    expires_at = Column(DateTime, index=True, nullable=False)
    used_at = Column(DateTime, nullable=True)


class OAuthConnection(Base):
    """사용자별 승인된 OAuth 클라이언트 연결(Grant) 모델입니다.

    Attributes:
        id (int): 연결 고유 ID
        client_id (str): 연결된 OAuth 클라이언트 ID
        user_email (str): 연결 소유자 정규화 이메일
        scope (str | None): 승인된 스코프
        created_at (datetime): 연결 승인 시각 (UTC naive)
        last_used_at (datetime | None): 마지막 토큰 사용 시각 (UTC naive)
        revoked_at (datetime | None): 연결 폐기 시각 (NULL이면 활성)
    """
    __tablename__ = "oauth_connections"

    id = Column(Integer, primary_key=True, index=True)
    client_id = Column(
        String(128),
        ForeignKey("oauth_clients.client_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_email = Column(String(255), index=True, nullable=False)
    scope = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=utc_now_naive, nullable=False)
    last_used_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)

    client = relationship("OAuthClient", back_populates="connections")
    tokens = relationship(
        "OAuthToken",
        back_populates="connection",
        cascade="all, delete-orphan",
    )


class OAuthToken(Base):
    """OAuth 2.1 Access/Refresh 토큰 저장 모델입니다.

    원문 토큰은 저장하지 않고 SHA-256 해시만 보관하며, Refresh Token 회전 및 재사용 탐지를 지원합니다.

    Attributes:
        id (int): 토큰 고유 ID
        connection_id (int): 소속 OAuthConnection ID
        token_type (str): 토큰 유형 ('access' 또는 'refresh')
        token_hash (str): 원문 토큰의 SHA-256 해시 (고유 인덱스)
        created_at (datetime): 발급 시각 (UTC naive)
        expires_at (datetime): 만료 시각 (UTC naive)
        revoked_at (datetime | None): 폐기 시각 (UTC naive)
        rotated_at (datetime | None): Refresh Token 교체(회전) 시각 (재사용 탐지용)
    """
    __tablename__ = "oauth_tokens"

    id = Column(Integer, primary_key=True, index=True)
    connection_id = Column(
        Integer,
        ForeignKey("oauth_connections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    token_type = Column(String(16), nullable=False)
    token_hash = Column(String(64), unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=utc_now_naive, nullable=False)
    expires_at = Column(DateTime, index=True, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    rotated_at = Column(DateTime, nullable=True)

    connection = relationship("OAuthConnection", back_populates="tokens")


class RebalancingAlertState(Base):
    """동적 리밸런싱 신호 감시 및 중복 알림 방지를 위한 사이클 상태 영속 모델입니다.

    Attributes:
        id (int): 상태 레코드 고유 ID (단일 전역 사이클, 기본 1)
        active_confirmed_stage (int): 현재 사이클에서 확정된 최고 공포 단계 (0~3)
        notified_initial_stage (int): 현재 사이클에서 최초 도달 알림이 발송된 최고 단계 (0~3)
        notified_confirmed_stage (int): 현재 사이클에서 확정 알림이 발송된 최고 단계 (0~3)
        last_initial_alert_date (date | None): 마지막 미확정 1차 알림 기준 미국 거래일 (쿨다운 판정용)
        last_checked_market_date (date | None): 마지막으로 평가 완료된 미국 거래일
        last_event_type (str | None): 마지막으로 발생한 알림 이벤트 유형
        last_event_at (datetime | None): 마지막 알림 이벤트 발생 시각 (UTC naive)
        updated_at (datetime): 마지막 상태 갱신 시각 (UTC naive)
    """
    __tablename__ = "rebalancing_alert_states"

    id = Column(Integer, primary_key=True, index=True)
    active_confirmed_stage = Column(Integer, default=0, nullable=False)
    notified_initial_stage = Column(Integer, default=0, nullable=False)
    notified_confirmed_stage = Column(Integer, default=0, nullable=False)
    last_initial_alert_date = Column(Date, nullable=True)
    last_checked_market_date = Column(Date, nullable=True)
    last_event_type = Column(String(32), nullable=True)
    last_event_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=utc_now_naive, onupdate=utc_now_naive, nullable=False)






