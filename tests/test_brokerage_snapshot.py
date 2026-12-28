import pytest
import datetime
from contextlib import contextmanager
from unittest.mock import patch
from src.backend.models import Account, Asset, Transaction, AccountSnapshot, ExchangeRate
from src.backend.services.dashboard_service import DashboardService
from src.backend.schemas import BrokerageCalculateRequest, TransactionSchema, BrokerageSaveRequest, BrokerageSaveAccountRequest
from src.backend.routers.snapshots import calculate_brokerage_snapshot, save_brokerage_snapshots


@pytest.fixture
def setup_assets(db_session):
    """증권 스냅샷 테스트용 기본 현금 및 주식 자산을 생성합니다."""
    krw = Asset(ticker="KRW", name="원화", major_category="현금", sub_category="원화예수금", country="KR")
    usd = Asset(ticker="USD", name="달러", major_category="현금", sub_category="달러예수금", country="US")
    stock = Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR")
    db_session.add_all([krw, usd, stock])
    db_session.commit()
    return krw, usd, stock

def test_calculate_theoretical_cash(db_session, setup_assets):
    """이론상 현금 잔액 계산 로직을 테스트합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="테스트증권", provider="KB증권", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()
    
    today = datetime.date.today()
    
    # 입금 1,000,000원
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=today,
        type="DEPOSIT", quantity=1000000, price=1.0, total_amount=1000000, currency="KRW"
    ))
    # 삼성전자 매수 500,000원
    db_session.add(Transaction(
        account_id=account.id, asset_id=stock.id, transaction_date=today,
        type="BUY", quantity=10, price=50000, total_amount=500000, currency="KRW"
    ))
    db_session.commit()
    
    service = DashboardService(db_session)
    theoretical = service.calculate_theoretical_cash(account.id, today)
    assert theoretical["KRW"] == 500000

@pytest.mark.asyncio
async def test_calculate_brokerage_snapshot_api(db_session, setup_assets):
    """브로커리지 스냅샷 계산 API 로직을 테스트합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="테스트계좌", provider="KB", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()
    
    today = datetime.date.today()
    
    # 기존 잔액 500,000원
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=today,
        type="INITIAL_BALANCE", total_amount=500000, currency="KRW"
    ))
    db_session.commit()
    
    # 신규 입금 100,000원 입력 시뮬레이션
    new_tx = TransactionSchema(
        account_id=account.id, asset_id=0, transaction_date=today,
        type="DEPOSIT", total_amount=100000, currency="KRW"
    )
    
    req = BrokerageCalculateRequest(
        account_id=account.id,
        snapshot_date=today,
        new_transactions=[new_tx],
        current_krw=650000, # 500k + 100k = 600k (이론상). 실제 650k이므로 50k가 배당금
        current_usd=0,
        exchange_rate=1350.0
    )
    
    res = await calculate_brokerage_snapshot(req, db_session)
    assert res.theoretical_krw == 600000
    assert res.diff_krw == 50000

@pytest.mark.asyncio
async def test_save_brokerage_snapshots_api(db_session, setup_assets):
    """브로커리지 스냅샷 저장 API 로직을 테스트합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="저장테스트", provider="KB", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()
    
    today = datetime.date.today()
    
    acc_req = BrokerageSaveAccountRequest(
        account_id=account.id,
        new_transactions=[
            TransactionSchema(account_id=account.id, asset_id=0, transaction_date=today, type="DEPOSIT", total_amount=100000, currency="KRW")
        ],
        diff_krw=50000,
        diff_usd=0
    )
    
    req = BrokerageSaveRequest(
        snapshot_date=today,
        exchange_rate=1350.0,
        accounts=[acc_req]
    )
    
    await save_brokerage_snapshots(req, db_session)
    
    # 1. 트랜잭션 확인
    txs = db_session.query(Transaction).filter(Transaction.account_id == account.id).all()
    assert len(txs) == 2 # DEPOSIT + CASH_ADJUSTMENT
    assert any(t.type == "DEPOSIT" and t.total_amount == 100000 for t in txs)
    assert any(t.type == "CASH_ADJUSTMENT" and t.total_amount == 50000 for t in txs)
    
    # 2. 스냅샷 확인
    snap = db_session.query(AccountSnapshot).filter(AccountSnapshot.account_id == account.id).first()
    assert snap is not None
    assert snap.total_valuation == 150000

@pytest.mark.asyncio
async def test_calculate_brokerage_snapshot_with_various_types(db_session, setup_assets):
    """증권계좌 계산 시 다양한 트랜잭션 타입이 반영되는지 테스트합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="테스트계좌", provider="KB", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()
    
    today = datetime.date.today()
    
    # 기초 잔액 1,000,000원
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=today,
        type="INITIAL_BALANCE", total_amount=1000000, currency="KRW"
    ))
    db_session.commit()
    
    # 신규 내역들
    new_transactions = [
        TransactionSchema(account_id=account.id, asset_id=0, transaction_date=today, type="INTEREST", total_amount=10000, currency="KRW"),
        TransactionSchema(account_id=account.id, asset_id=0, transaction_date=today, type="CASH_ADJUSTMENT", total_amount=5000, currency="KRW"),
        TransactionSchema(account_id=account.id, asset_id=0, transaction_date=today, type="TAX", total_amount=5000, currency="KRW"),
        TransactionSchema(account_id=account.id, asset_id=0, transaction_date=today, type="BUY", total_amount=100000, currency="KRW"),
        TransactionSchema(account_id=account.id, asset_id=0, transaction_date=today, type="SELL", total_amount=200000, currency="KRW"),
    ]
    
    # 계산: 1,000,000 + 10,000(이자) + 5,000(조정) - 5,000(세금) - 100,000(매수) + 200,000(매도) = 1,110,000
    expected_krw = 1110000
    
    req = BrokerageCalculateRequest(
        account_id=account.id,
        snapshot_date=today,
        new_transactions=new_transactions,
        current_krw=expected_krw,
        current_usd=0,
        exchange_rate=1350.0
    )
    
    res = await calculate_brokerage_snapshot(req, db_session)
    assert res.theoretical_krw == expected_krw

@pytest.mark.asyncio
async def test_calculate_brokerage_snapshot_period_values(db_session, setup_assets):
    """이전 스냅샷이 있는 경우 스냅샷 마법사 계산 시 기간 입금액 및 기간 수익이 올바르게 구해지는지 테스트합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="기간수익테스트계좌", provider="KB", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()
    
    today = datetime.date.today()
    ten_days_ago = today - datetime.timedelta(days=10)
    
    # 1. 10일 전 마지막 스냅샷 생성 (총 평가액 1,000,000원)
    db_session.add(AccountSnapshot(
        account_id=account.id,
        snapshot_date=ten_days_ago,
        period_deposit=500000.0,
        total_valuation=1000000.0,
        total_profit=100000.0
    ))
    
    # 2. 현재 보유량 설정 (비현금 자산은 없음)
    db_session.commit()
    
    # 3. 신규 입금 100,000원 입력 시뮬레이션
    new_tx = TransactionSchema(
        account_id=account.id, asset_id=0, transaction_date=today,
        type="DEPOSIT", total_amount=100000.0, currency="KRW"
    )
    
    # 입력 예수금: 원화 600,000원 + 달러 100달러 (환율 1350원 적용 시 135,000원)
    # 현재 비현금 자산: 삼성전자 10주 (테스트에서 주가 API 호출은 005930에 대해 0.0을 반환할 수 있으므로, setup_assets에서 Mock이나 가격을 정의하는 대시보드 로직 동작)
    # 단, 테스트에서는 yfinance나 키움 API가 동작하지 않고 0.0을 리턴할 수 있으므로 이 부분 감안 필요.
    # get_current_prices의 mock을 위해 DashboardService의 가격 조회 부분을 감안하거나, ticker가 mock_price를 가지도록 처리 필요.
    # tests/test_brokerage_snapshot.py 에서는 yfinance 등이 호출되면 0.0을 반환하므로 주가를 Mock하지 않으면 non_cash_valuation이 0.0이 됨.
    # 안전하게, mock_price가 50,000원이라고 가정하고 계산할 수 있도록 테스트 코드를 작성하거나 
    # 혹은 Asset category가 'USD' / 'KRW'가 아닌 '005930'에 대해 calculate 시 non_cash_valuation을 계산할 때 mock을 적용해야 함.
    # 일단은 prices.get(ticker, 0.0)을 처리하기 위해 mock을 구성하거나 테스트 코드 내에서 DB의 stock가 아니라 cash만 다루는 테스트를 수행할 수 있음.
    # 예수금과 이전 스냅샷만으로 계산되는 시나리오를 만들어 봅시다:
    # 이전 스냅샷 총평가액 = 1,000,000원
    # 현재 예수금 = 1,150,000원
    # 신규 입금 = 100,000원
    # 현금 제외 자산(주식) = 없음 (0원)
    # 예상 기간 입금액 = 100,000원
    # 예상 기간 수익 = 현재 총 평가액(1,150,000) - 이전 스냅샷 총 평가액(1,000,000) - 기간 입금액(100,000) = 50,000원.
    # 이렇게 하면 주가 조회 Mocking 없이도 완벽하게 테스트 가능!
    
    req = BrokerageCalculateRequest(
        account_id=account.id,
        snapshot_date=today,
        new_transactions=[new_tx],
        current_krw=1015000.0, # 1,015,000원
        current_usd=100.0,     # 100달러 (환율 1350.0 적용 시 135,000원) -> 총 예수금 1,150,000원
        exchange_rate=1350.0
    )
    
    res = await calculate_brokerage_snapshot(req, db_session)
    assert res.period_deposit == 100000.0
    assert res.period_profit == 50000.0


def test_get_holdings_dynamic_cash_calculation(db_session, setup_assets):
    """주식 매매 및 비용 거래 발생 시 get_holdings()가 현금 보유량을 동적으로 가감하는지 테스트합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="KB주식", provider="KB증권", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()
    
    today = datetime.date.today()
    
    # 1. 1,000,000원 입금 트랜잭션 추가
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=today,
        type="DEPOSIT", quantity=1000000.0, price=1.0, total_amount=1000000.0, currency="KRW"
    ))
    # 2. 삼성전자 10주 매수 (50,000원 * 10 = 500,000원) 트랜잭션 추가
    db_session.add(Transaction(
        account_id=account.id, asset_id=stock.id, transaction_date=today,
        type="BUY", quantity=10.0, price=50000.0, total_amount=500000.0, currency="KRW"
    ))
    # 3. 세금(TAX) 2,000원 트랜잭션 추가 (주식 자산에 매칭)
    db_session.add(Transaction(
        account_id=account.id, asset_id=stock.id, transaction_date=today,
        type="TAX", quantity=0.0, price=0.0, total_amount=2000.0, currency="KRW"
    ))
    db_session.commit()
    
    service = DashboardService(db_session)
    holdings = service.get_holdings()
    
    krw_qty = 0.0
    stock_qty = 0.0
    for h in holdings:
        if h['account'].id == account.id:
            if h['asset'].id == krw.id:
                krw_qty = h['quantity']
            elif h['asset'].id == stock.id:
                stock_qty = h['quantity']
                
    # 주식은 10주여야 함
    assert stock_qty == 10.0
    # 현금(KRW) 잔고는 입금(100만) - 매수(50만) - 수수료(2천) = 498,000원 이어야 함!
    assert krw_qty == 498000.0


def test_calculate_theoretical_cash_filters_before_initial_balance(db_session, setup_assets):
    """INITIAL_BALANCE 트랜잭션이 있을 때, 그 이전의 거래 내역이 이론상 현금 잔액 계산에서 제외되는지 테스트합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="필터테스트계좌", provider="미래에셋", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()

    today = datetime.date.today()
    ten_days_ago = today - datetime.timedelta(days=10)
    five_days_ago = today - datetime.timedelta(days=5)

    # 1. 10일 전 현금 입금 6,000,000원 (INITIAL_BALANCE 이전의 거래)
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=ten_days_ago,
        type="DEPOSIT", quantity=6000000.0, price=1.0, total_amount=6000000.0, currency="KRW"
    ))

    # 2. 5일 전 INITIAL_BALANCE 설정 (KRW 예수금 86,216원)
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=five_days_ago,
        type="INITIAL_BALANCE", quantity=86216.0, price=1.0, total_amount=86216.0, currency="KRW"
    ))
    db_session.commit()

    service = DashboardService(db_session)
    theoretical = service.calculate_theoretical_cash(account.id, today)

    # 이전 입금 6,000,000원은 무시되고, INITIAL_BALANCE인 86,216원만 남아야 함
    assert theoretical["KRW"] == 86216.0


@pytest.mark.asyncio
async def test_get_transactions_period_api(db_session, setup_assets):
    """지정 기간 내의 기존 트랜잭션 목록 조회 API를 테스트합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="기간거래조회테스트", provider="KB", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()
    
    today = datetime.date.today()
    five_days_ago = today - datetime.timedelta(days=5)
    ten_days_ago = today - datetime.timedelta(days=10)
    
    # 1. 기간 이전 거래 (12일 전)
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=today - datetime.timedelta(days=12),
        type="DEPOSIT", total_amount=100000.0, currency="KRW"
    ))
    # 2. 기간 내 거래 (8일 전)
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=today - datetime.timedelta(days=8),
        type="DEPOSIT", total_amount=200000.0, currency="KRW"
    ))
    # 3. 기간 내 거래 (2일 전)
    db_session.add(Transaction(
        account_id=account.id, asset_id=stock.id, transaction_date=today - datetime.timedelta(days=2),
        type="BUY", quantity=5, price=50000, total_amount=250000.0, currency="KRW"
    ))
    db_session.commit()
    
    # transactions 라우터의 get_period_transactions 엔드포인트 직접 호출
    from src.backend.routers.transactions import get_period_transactions
    
    # 10일 전 ~ 오늘
    res = get_period_transactions(
        account_id=account.id,
        start_date=ten_days_ago,
        end_date=today,
        db=db_session
    )
    
    assert len(res) == 2
    assert any(t.total_amount == 200000.0 for t in res)
    assert any(t.type == "BUY" and t.quantity == 5 for t in res)


def test_get_account_cash_balance_api_success(client, db_session, setup_assets):
    """특정 계좌의 기준일 기준 원장 예수금 잔액 API 조회를 검증합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="예수금조회테스트", provider="미래에셋", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()

    today = datetime.date.today()
    yesterday = today - datetime.timedelta(days=1)
    tomorrow = today + datetime.timedelta(days=1)

    # 1. 어제: 원화 1,000,000원 입금
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=yesterday,
        type="DEPOSIT", total_amount=1000000.0, currency="KRW"
    ))
    # 2. 오늘: 달러 $500 입금
    db_session.add(Transaction(
        account_id=account.id, asset_id=usd.id, transaction_date=today,
        type="DEPOSIT", total_amount=500.0, currency="USD"
    ))
    # 3. 오늘: 삼성전자 주식 200,000원 매수 (원화 예수금 200,000원 차감)
    db_session.add(Transaction(
        account_id=account.id, asset_id=stock.id, transaction_date=today,
        type="BUY", quantity=4, price=50000, total_amount=200000.0, currency="KRW"
    ))
    # 4. 내일: 원화 300,000원 추가 입금 (오늘 기준일 조회 시에는 제외되어야 함)
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=tomorrow,
        type="DEPOSIT", total_amount=300000.0, currency="KRW"
    ))
    db_session.commit()

    # as_of=today로 조회
    response = client.get(f"/api/db/accounts/{account.id}/cash-balance?as_of={today.isoformat()}")
    assert response.status_code == 200
    data = response.json()
    assert data["cash_krw"] == 800000.0  # 1,000,000 - 200,000
    assert data["cash_usd"] == 500.0

    # as_of 미지정 시 (전체/최신 기준)
    response_no_as_of = client.get(f"/api/db/accounts/{account.id}/cash-balance")
    assert response_no_as_of.status_code == 200
    data_no_as_of = response_no_as_of.json()
    assert data_no_as_of["cash_krw"] == 1100000.0  # 800,000 + 300,000
    assert data_no_as_of["cash_usd"] == 500.0


def test_get_account_cash_balance_api_not_found(client):
    """존재하지 않는 계좌의 예수금 잔액 조회 시 404를 반환해야 합니다."""
    response = client.get("/api/db/accounts/999999/cash-balance")
    assert response.status_code == 404


@contextmanager
def _patch_snapshot_prices(db_session, prices: dict[str, float]):
    """SnapshotEngine이 사용하는 기본 MarketDataProvider를 FakeMarketAdapter 기반으로 패치합니다."""
    from src.backend.market import FakeMarketAdapter, MarketDataProvider

    adapter = FakeMarketAdapter()
    adapter.set_current_prices(prices)
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)
    with patch("src.backend.services.snapshot_engine.create_default_market_provider", return_value=provider), \
         patch.object(provider.calendar, "is_kr_market_open", return_value=True), \
         patch.object(provider.calendar, "is_us_market_open", return_value=True):
        yield provider


@pytest.mark.asyncio
async def test_calculate_brokerage_snapshot_total_valuation(db_session, setup_assets):
    """증권 스냅샷 계산 시 비현금 자산 평가액과 원화/달러 예수금이 합산된 total_valuation이 반환되는지 검증합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="평가액검증계좌", provider="한국투자증권", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()

    today = datetime.date.today()

    # 1. 초기 입금 및 삼성전자 10주 매수
    db_session.add(Transaction(
        account_id=account.id, asset_id=krw.id, transaction_date=today,
        type="DEPOSIT", quantity=1000000, price=1.0, total_amount=1000000, currency="KRW"
    ))
    db_session.add(Transaction(
        account_id=account.id, asset_id=stock.id, transaction_date=today,
        type="BUY", quantity=10, price=50000, total_amount=500000, currency="KRW"
    ))
    db_session.commit()

    req = BrokerageCalculateRequest(
        account_id=account.id,
        snapshot_date=today,
        new_transactions=[],
        current_krw=200000.0,
        current_usd=100.0,
        exchange_rate=1300.0
    )

    with _patch_snapshot_prices(db_session, {"005930": 70000.0}):
        res = await calculate_brokerage_snapshot(req, db_session)

        # 비현금 자산: 10주 * 70,000 = 700,000원
        # 원화 예수금: 200,000원
        # 달러 예수금: 100달러 * 1,300원 = 130,000원
        # 총 평가액 = 700,000 + 200,000 + 130,000 = 1,030,000원
        assert hasattr(res, "total_valuation")
        assert res.total_valuation == 1030000.0


@pytest.mark.asyncio
async def test_calculate_brokerage_snapshot_replays_full_transaction_types(db_session, setup_assets):
    """신규 BUY/SELL/EXCHANGE(양방향)/INTEREST/TAX/DEPOSIT/WITHDRAW/TRANSFER가 asset_map 리플레이로 정확히 이론 예수금에 반영되는지 검증합니다."""
    krw, usd, stock = setup_assets
    us_stock = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="알파(성장)", country="US")
    account = Account(user_id=1, name="전거래유형계좌", provider="키움증권", account_type="BROKERAGE")
    target_account = Account(user_id=1, name="이체도착계좌", provider="국민은행", account_type="BANK")
    db_session.add_all([us_stock, account, target_account])
    db_session.commit()

    base_date = datetime.date(2026, 8, 1)
    snap_date = datetime.date(2026, 8, 5)

    # 기초 잔액: KRW 1,000,000 / USD 500
    db_session.add_all([
        Transaction(
            account_id=account.id, asset_id=krw.id, transaction_date=base_date,
            type="INITIAL_BALANCE", quantity=1000000.0, price=1.0, total_amount=1000000.0, currency="KRW"
        ),
        Transaction(
            account_id=account.id, asset_id=usd.id, transaction_date=base_date,
            type="INITIAL_BALANCE", quantity=500.0, price=1.0, total_amount=500.0, currency="USD"
        ),
    ])
    db_session.commit()

    new_transactions = [
        # KRW 입금 +200,000 / 출금 -50,000 / 이체 -100,000 -> 순입출금 +50,000
        TransactionSchema(
            account_id=account.id, asset_id=krw.id, transaction_date=snap_date,
            type="DEPOSIT", quantity=200000.0, price=1.0, total_amount=200000.0, currency="KRW"
        ),
        TransactionSchema(
            account_id=account.id, asset_id=krw.id, transaction_date=snap_date,
            type="WITHDRAW", quantity=50000.0, price=1.0, total_amount=50000.0, currency="KRW"
        ),
        TransactionSchema(
            account_id=account.id, asset_id=krw.id, target_account_id=target_account.id, transaction_date=snap_date,
            type="TRANSFER", quantity=100000.0, price=1.0, total_amount=100000.0, currency="KRW"
        ),
        # KRW 삼성전자 매수 -350,000 / 배당(비현금 INTEREST) +10,000 / 배당세(비현금 TAX) -1,540
        TransactionSchema(
            account_id=account.id, asset_id=stock.id, transaction_date=snap_date,
            type="BUY", quantity=5.0, price=70000.0, total_amount=350000.0, currency="KRW"
        ),
        TransactionSchema(
            account_id=account.id, asset_id=stock.id, transaction_date=snap_date,
            type="INTEREST", quantity=0.0, price=0.0, total_amount=10000.0, currency="KRW"
        ),
        TransactionSchema(
            account_id=account.id, asset_id=stock.id, transaction_date=snap_date,
            type="TAX", quantity=0.0, price=0.0, total_amount=1540.0, currency="KRW"
        ),
        # KRW -> USD 환전: KRW -135,000 / USD +100
        TransactionSchema(
            account_id=account.id, asset_id=krw.id, target_asset_id=usd.id, transaction_date=snap_date,
            type="EXCHANGE", quantity=100.0, price=1350.0, total_amount=135000.0, currency="KRW", exchange_rate=1350.0
        ),
        # USD AAPL 매수 -400 / 매도 +220 / 배당 +12.5 / 배당세 -1.88
        TransactionSchema(
            account_id=account.id, asset_id=us_stock.id, transaction_date=snap_date,
            type="BUY", quantity=2.0, price=200.0, total_amount=400.0, currency="USD"
        ),
        TransactionSchema(
            account_id=account.id, asset_id=us_stock.id, transaction_date=snap_date,
            type="SELL", quantity=1.0, price=220.0, total_amount=220.0, currency="USD"
        ),
        TransactionSchema(
            account_id=account.id, asset_id=us_stock.id, transaction_date=snap_date,
            type="INTEREST", quantity=0.0, price=0.0, total_amount=12.5, currency="USD"
        ),
        TransactionSchema(
            account_id=account.id, asset_id=us_stock.id, transaction_date=snap_date,
            type="TAX", quantity=0.0, price=0.0, total_amount=1.88, currency="USD"
        ),
        # USD -> KRW 환전: USD -50 / KRW +67,500
        TransactionSchema(
            account_id=account.id, asset_id=usd.id, target_asset_id=krw.id, transaction_date=snap_date,
            type="EXCHANGE", quantity=67500.0, price=1350.0, total_amount=50.0, currency="USD", exchange_rate=1350.0
        ),
    ]

    # KRW: 1,000,000 + 200,000 - 50,000 - 100,000 - 350,000 + 10,000 - 1,540 - 135,000 + 67,500 = 640,960
    # USD: 500 + 100 - 400 + 220 + 12.5 - 1.88 - 50 = 380.62
    req = BrokerageCalculateRequest(
        account_id=account.id,
        snapshot_date=snap_date,
        new_transactions=new_transactions,
        current_krw=640960.0,
        current_usd=380.62,
        exchange_rate=1350.0,
    )

    with _patch_snapshot_prices(db_session, {"005930": 70000.0, "AAPL": 220.0}):
        res = await calculate_brokerage_snapshot(req, db_session)

    assert res.theoretical_krw == pytest.approx(640960.0)
    assert res.theoretical_usd == pytest.approx(380.62)
    assert res.diff_krw == pytest.approx(0.0)
    assert res.diff_usd == pytest.approx(0.0)
    assert res.period_deposit == pytest.approx(50000.0)


@pytest.mark.asyncio
async def test_calculate_brokerage_snapshot_projects_new_buy_and_sell_valuation(db_session, setup_assets):
    """기존 보유 종목의 부분/전량 매도 및 신규 해외 종목 매수가 정산 시점 total_valuation과 period_profit에 정확히 반영되는지 검증합니다."""
    krw, usd, stock = setup_assets
    us_stock = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="알파(성장)", country="US")
    sold_out_stock = Asset(ticker="000660", name="SK하이닉스", major_category="주식", sub_category="알파(성장)", country="KR")
    account = Account(user_id=1, name="평가정합성계좌", provider="키움증권", account_type="BROKERAGE")
    db_session.add_all([us_stock, sold_out_stock, account])
    db_session.commit()

    prev_date = datetime.date(2026, 7, 1)
    snap_date = datetime.date(2026, 8, 1)

    # 직전 상태: 초기 KRW 2,000,000 입금 후 삼성전자 10주(700,000) + SK하이닉스 2주(300,000) 매수 -> KRW 예수금 1,000,000 + USD 500
    # 직전 스냅샷 평가액 (환율 1,350): 1,000,000 + 675,000 + 700,000 + 300,000 = 2,675,000
    db_session.add_all([
        Transaction(
            account_id=account.id, asset_id=krw.id, transaction_date=prev_date,
            type="INITIAL_BALANCE", quantity=2000000.0, price=1.0, total_amount=2000000.0, currency="KRW"
        ),
        Transaction(
            account_id=account.id, asset_id=usd.id, transaction_date=prev_date,
            type="INITIAL_BALANCE", quantity=500.0, price=1.0, total_amount=500.0, currency="USD"
        ),
        Transaction(
            account_id=account.id, asset_id=stock.id, transaction_date=prev_date,
            type="BUY", quantity=10.0, price=70000.0, total_amount=700000.0, currency="KRW"
        ),
        Transaction(
            account_id=account.id, asset_id=sold_out_stock.id, transaction_date=prev_date,
            type="BUY", quantity=2.0, price=150000.0, total_amount=300000.0, currency="KRW"
        ),
        AccountSnapshot(
            account_id=account.id, snapshot_date=prev_date,
            period_deposit=2675000.0, total_valuation=2675000.0, total_profit=0.0
        ),
    ])
    db_session.commit()

    new_transactions = [
        # 삼성전자 4주 부분 매도 -> 잔여 6주, KRW +300,000
        TransactionSchema(
            account_id=account.id, asset_id=stock.id, transaction_date=snap_date,
            type="SELL", quantity=4.0, price=75000.0, total_amount=300000.0, currency="KRW"
        ),
        # SK하이닉스 2주 전량 매도 -> 잔여 0주, KRW +320,000
        TransactionSchema(
            account_id=account.id, asset_id=sold_out_stock.id, transaction_date=snap_date,
            type="SELL", quantity=2.0, price=160000.0, total_amount=320000.0, currency="KRW"
        ),
        # 신규 편입 AAPL 2주 매수 -> 보유 2주, USD -400
        TransactionSchema(
            account_id=account.id, asset_id=us_stock.id, transaction_date=snap_date,
            type="BUY", quantity=2.0, price=200.0, total_amount=400.0, currency="USD"
        ),
    ]

    # 예상 현금: KRW = 1,000,000 + 300,000 + 320,000 = 1,620,000 / USD = 500 - 400 = 100
    # 현재가: 005930 = 80,000, 000660 = 160,000 (전량 매도로 0주), AAPL = 210
    # 예상 비현금 평가액: (6 * 80,000) + (2 * 210 * 1,350) = 480,000 + 567,000 = 1,047,000
    # 예상 총 평가액: 1,620,000 + (100 * 1,350) + 1,047,000 = 2,802,000
    # 예상 기간수익: 2,802,000 - 2,675,000 - 0 = 127,000
    req = BrokerageCalculateRequest(
        account_id=account.id,
        snapshot_date=snap_date,
        new_transactions=new_transactions,
        current_krw=1620000.0,
        current_usd=100.0,
        exchange_rate=1350.0,
    )

    with _patch_snapshot_prices(db_session, {"005930": 80000.0, "000660": 160000.0, "AAPL": 210.0}):
        res = await calculate_brokerage_snapshot(req, db_session)

    assert res.theoretical_krw == pytest.approx(1620000.0)
    assert res.theoretical_usd == pytest.approx(100.0)
    assert res.total_valuation == pytest.approx(2802000.0)
    assert res.period_profit == pytest.approx(127000.0)


@pytest.mark.asyncio
async def test_save_unified_preserves_full_brokerage_transactions_and_matches_calculate(db_session, setup_assets):
    """통합 저장 시 asset_id>0의 자산·환전·수량·단가·환율이 보존되고 비현금 INTEREST/TAX의 quantity=0 유지 및 정산↔저장 일치가 보장되는지 검증합니다."""
    from src.backend.schemas import UnifiedSaveRequest, BankSaveAccountRequest
    from src.backend.routers.snapshots import save_unified_snapshots

    krw, usd, stock = setup_assets
    us_stock = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="알파(성장)", country="US")
    acc_brok = Account(user_id=1, name="증권계좌", provider="키움증권", account_type="BROKERAGE", is_active=True)
    acc_bank = Account(user_id=1, name="은행계좌", provider="국민은행", account_type="BANK", is_active=True)
    db_session.add_all([us_stock, acc_brok, acc_bank])
    db_session.commit()

    prev_date = datetime.date(2026, 7, 31)
    snap_date = datetime.date(2026, 8, 1)

    db_session.add_all([
        Transaction(
            account_id=acc_brok.id, asset_id=krw.id, transaction_date=prev_date,
            type="INITIAL_BALANCE", quantity=1000000.0, price=1.0, total_amount=1000000.0, currency="KRW"
        ),
        Transaction(
            account_id=acc_brok.id, asset_id=usd.id, transaction_date=prev_date,
            type="INITIAL_BALANCE", quantity=500.0, price=1.0, total_amount=500.0, currency="USD"
        ),
        Transaction(
            account_id=acc_bank.id, asset_id=krw.id, transaction_date=prev_date,
            type="INITIAL_BALANCE", quantity=200000.0, price=1.0, total_amount=200000.0, currency="KRW"
        ),
        AccountSnapshot(
            account_id=acc_brok.id, snapshot_date=prev_date,
            period_deposit=1675000.0, total_valuation=1675000.0, total_profit=0.0
        ),
        AccountSnapshot(
            account_id=acc_bank.id, snapshot_date=prev_date,
            period_deposit=200000.0, total_valuation=200000.0, total_profit=0.0
        ),
    ])
    db_session.commit()

    new_transactions = [
        # 비현금 BUY (KRW)
        TransactionSchema(
            account_id=acc_brok.id, asset_id=stock.id, transaction_date=snap_date,
            type="BUY", quantity=5.0, price=70000.0, total_amount=350000.0, currency="KRW", memo="삼성 매수"
        ),
        # 비현금 BUY (USD)
        TransactionSchema(
            account_id=acc_brok.id, asset_id=us_stock.id, transaction_date=snap_date,
            type="BUY", quantity=2.0, price=200.0, total_amount=400.0, currency="USD", memo="애플 매수"
        ),
        # 비현금 INTEREST (quantity=0, price=0 보존)
        TransactionSchema(
            account_id=acc_brok.id, asset_id=stock.id, transaction_date=snap_date,
            type="INTEREST", quantity=0.0, price=0.0, total_amount=15000.0, currency="KRW", memo="삼성 배당"
        ),
        # 비현금 TAX (quantity=0, price=0 보존)
        TransactionSchema(
            account_id=acc_brok.id, asset_id=stock.id, transaction_date=snap_date,
            type="TAX", quantity=0.0, price=0.0, total_amount=2310.0, currency="KRW", memo="배당소득세"
        ),
        # EXCHANGE (KRW -> USD)
        TransactionSchema(
            account_id=acc_brok.id, asset_id=krw.id, target_asset_id=usd.id, transaction_date=snap_date,
            type="EXCHANGE", quantity=100.0, price=1350.0, total_amount=135000.0, currency="KRW", exchange_rate=1350.0, memo="환전"
        ),
        # TRANSFER (증권 -> 은행 원자적 쌍 생성)
        TransactionSchema(
            account_id=acc_brok.id, asset_id=krw.id, target_account_id=acc_bank.id, transaction_date=snap_date,
            type="TRANSFER", quantity=50000.0, price=1.0, total_amount=50000.0, currency="KRW", memo="출금이체"
        ),
        # 레거시 asset_id=0 DEPOSIT (KRW 현금 폴백 유지)
        TransactionSchema(
            account_id=acc_brok.id, asset_id=0, transaction_date=snap_date,
            type="DEPOSIT", total_amount=20000.0, currency="KRW", memo="레거시입금"
        ),
    ]

    # KRW: 1,000,000 - 350,000 + 15,000 - 2,310 - 135,000 - 50,000 + 20,000 = 497,690
    # USD: 500 - 400 + 100 = 200
    calc_req = BrokerageCalculateRequest(
        account_id=acc_brok.id,
        snapshot_date=snap_date,
        new_transactions=new_transactions,
        current_krw=497690.0,
        current_usd=200.0,
        exchange_rate=1350.0,
    )

    with _patch_snapshot_prices(db_session, {"005930": 72000.0, "AAPL": 210.0}):
        calc_res = await calculate_brokerage_snapshot(calc_req, db_session)

        save_req = UnifiedSaveRequest(
            snapshot_date=snap_date,
            exchange_rate=1350.0,
            brokerage_accounts=[
                BrokerageSaveAccountRequest(
                    account_id=acc_brok.id,
                    new_transactions=new_transactions,
                    diff_krw=calc_res.diff_krw,
                    diff_usd=calc_res.diff_usd,
                )
            ],
            bank_accounts=[
                BankSaveAccountRequest(
                    account_id=acc_bank.id,
                    new_transactions=[],
                    total_valuation=250000.0,
                )
            ],
        )
        saved_snaps = await save_unified_snapshots(save_req, db_session)

    # 1. 저장된 거래 필드 보존 검증
    saved_txs = db_session.query(Transaction).filter(Transaction.transaction_date == snap_date).all()

    buy_kr = next(t for t in saved_txs if t.type == "BUY" and t.memo == "삼성 매수")
    assert buy_kr.asset_id == stock.id
    assert buy_kr.quantity == 5.0
    assert buy_kr.price == 70000.0
    assert buy_kr.total_amount == 350000.0

    buy_us = next(t for t in saved_txs if t.type == "BUY" and t.memo == "애플 매수")
    assert buy_us.asset_id == us_stock.id
    assert buy_us.quantity == 2.0
    assert buy_us.price == 200.0
    assert buy_us.total_amount == 400.0
    assert buy_us.currency == "USD"

    div_tx = next(t for t in saved_txs if t.type == "INTEREST" and t.memo == "삼성 배당")
    assert div_tx.asset_id == stock.id
    assert div_tx.quantity == 0.0
    assert div_tx.price == 0.0
    assert div_tx.total_amount == 15000.0

    tax_tx = next(t for t in saved_txs if t.type == "TAX" and t.memo == "배당소득세")
    assert tax_tx.asset_id == stock.id
    assert tax_tx.quantity == 0.0
    assert tax_tx.price == 0.0
    assert tax_tx.total_amount == 2310.0

    exch_tx = next(t for t in saved_txs if t.type == "EXCHANGE")
    assert exch_tx.asset_id == krw.id
    assert exch_tx.target_asset_id == usd.id
    assert exch_tx.quantity == 100.0
    assert exch_tx.price == 1350.0
    assert exch_tx.exchange_rate == 1350.0
    assert exch_tx.total_amount == 135000.0

    transfer_pair = [t for t in saved_txs if t.memo == "출금이체"]
    assert len(transfer_pair) == 2
    w_tx = next(t for t in transfer_pair if t.account_id == acc_brok.id)
    d_tx = next(t for t in transfer_pair if t.account_id == acc_bank.id)
    assert w_tx.type == "WITHDRAW"
    assert d_tx.type == "DEPOSIT"
    assert w_tx.transfer_pair_id is not None
    assert w_tx.transfer_pair_id == d_tx.transfer_pair_id

    legacy_tx = next(t for t in saved_txs if t.memo == "레거시입금")
    assert legacy_tx.asset_id == krw.id
    assert legacy_tx.quantity == 20000.0
    assert legacy_tx.total_amount == 20000.0

    # 2. 정산 시점과 통합 저장 후 스냅샷의 total_valuation 및 period_profit 일치 검증
    brok_snap = next(s for s in saved_snaps if s.account_id == acc_brok.id and s.snapshot_date == snap_date)
    assert brok_snap.total_valuation == pytest.approx(calc_res.total_valuation)
    assert brok_snap.total_profit == pytest.approx(calc_res.period_profit)


def test_brokerage_snapshot_endpoints_reject_invalid_transactions(client, db_session, setup_assets):
    """정산·저장 API(calculate, brokerage/save, unified/save)가 불변식 위반 거래를 400/422로 거부하는지 검증합니다."""
    krw, usd, stock = setup_assets
    acc_brok = Account(user_id=1, name="검증증권", provider="키움증권", account_type="BROKERAGE", is_active=True)
    acc_bank = Account(user_id=1, name="검증은행", provider="국민은행", account_type="BANK", is_active=True)
    db_session.add_all([acc_brok, acc_bank])
    db_session.commit()

    snap_date = "2026-08-01"

    def _post_all(tx_payload: dict) -> list[int]:
        calc_resp = client.post(
            "/api/db/snapshots/brokerage/calculate",
            json={
                "account_id": acc_brok.id,
                "snapshot_date": snap_date,
                "new_transactions": [tx_payload],
                "current_krw": 0.0,
                "current_usd": 0.0,
                "exchange_rate": 1350.0,
            },
        )
        brok_save_resp = client.post(
            "/api/db/snapshots/brokerage/save",
            json={
                "snapshot_date": snap_date,
                "exchange_rate": 1350.0,
                "accounts": [
                    {
                        "account_id": acc_brok.id,
                        "new_transactions": [tx_payload],
                        "diff_krw": 0.0,
                        "diff_usd": 0.0,
                    }
                ],
            },
        )
        unified_save_resp = client.post(
            "/api/db/snapshots/unified/save",
            json={
                "snapshot_date": snap_date,
                "exchange_rate": 1350.0,
                "brokerage_accounts": [
                    {
                        "account_id": acc_brok.id,
                        "new_transactions": [tx_payload],
                        "diff_krw": 0.0,
                        "diff_usd": 0.0,
                    }
                ],
                "bank_accounts": [],
            },
        )
        return [calc_resp.status_code, brok_save_resp.status_code, unified_save_resp.status_code]

    # 1. 현금 전용 유형(5종) + 비현금 자산 -> 모두 400
    for cash_type in ("DEPOSIT", "WITHDRAW", "TRANSFER", "EXCHANGE", "CASH_ADJUSTMENT"):
        tx = {
            "account_id": acc_brok.id,
            "asset_id": stock.id,
            "target_asset_id": usd.id if cash_type == "EXCHANGE" else None,
            "target_account_id": acc_bank.id if cash_type == "TRANSFER" else None,
            "transaction_date": snap_date,
            "type": cash_type,
            "quantity": 10000.0,
            "price": 1.0,
            "total_amount": 10000.0,
            "currency": "KRW",
        }
        assert _post_all(tx) == [400, 400, 400], f"{cash_type} + 비현금 자산은 400이어야 합니다."

    # 2. EXCHANGE 도착 통화 누락 -> 모두 422
    exch_missing_target = {
        "account_id": acc_brok.id,
        "asset_id": krw.id,
        "target_asset_id": None,
        "transaction_date": snap_date,
        "type": "EXCHANGE",
        "quantity": 100.0,
        "price": 1350.0,
        "total_amount": 135000.0,
        "currency": "KRW",
        "exchange_rate": 1350.0,
    }
    assert _post_all(exch_missing_target) == [422, 422, 422]

    # 3. EXCHANGE 도착 자산이 비현금 -> 모두 400
    exch_non_cash_target = {**exch_missing_target, "target_asset_id": stock.id}
    assert _post_all(exch_non_cash_target) == [400, 400, 400]

    # 4. EXCHANGE 출발 자산 == 도착 자산 -> 모두 400
    exch_same_asset = {**exch_missing_target, "target_asset_id": krw.id}
    assert _post_all(exch_same_asset) == [400, 400, 400]

    # 5. 존재하지 않는 asset_id -> 모두 404
    unknown_asset_tx = {
        "account_id": acc_brok.id,
        "asset_id": 999999,
        "transaction_date": snap_date,
        "type": "BUY",
        "quantity": 1.0,
        "price": 10000.0,
        "total_amount": 10000.0,
        "currency": "KRW",
    }
    assert _post_all(unknown_asset_tx) == [404, 404, 404]

    # 6. 음수 asset_id -> 모두 400 (잘못된 입력, 레거시 0 폴백 오적용 방지)
    negative_asset_tx = {**unknown_asset_tx, "asset_id": -1}
    assert _post_all(negative_asset_tx) == [400, 400, 400]

    # 7. TRANSFER 도착 계좌 누락 -> 422, 동일 계좌 -> 400 (정산 단계 포함)
    transfer_missing_target = {
        "account_id": acc_brok.id,
        "asset_id": krw.id,
        "target_account_id": None,
        "transaction_date": snap_date,
        "type": "TRANSFER",
        "quantity": 10000.0,
        "price": 1.0,
        "total_amount": 10000.0,
        "currency": "KRW",
    }
    assert _post_all(transfer_missing_target) == [422, 422, 422]

    transfer_same_account = {**transfer_missing_target, "target_account_id": acc_brok.id}
    assert _post_all(transfer_same_account) == [400, 400, 400]

    # 8. 미지원 유형(DIVIDEND, FEE) -> 모두 422
    for invalid_type in ("DIVIDEND", "FEE"):
        invalid_tx = {**unknown_asset_tx, "asset_id": stock.id, "type": invalid_type}
        assert _post_all(invalid_tx) == [422, 422, 422]

    # 9. 검증 실패 시 DB에 거래나 스냅샷이 저장되지 않아야 함
    assert db_session.query(Transaction).count() == 0
    assert db_session.query(AccountSnapshot).count() == 0


@pytest.mark.asyncio
async def test_calculate_brokerage_snapshot_filters_period_deposit_dates(db_session, setup_assets):
    """calculate_brokerage의 period_deposit 집계 시 직전 스냅샷 이하 또는 기준일 초과 신규 거래가 제외되는지 검증합니다."""
    krw, usd, stock = setup_assets
    account = Account(user_id=1, name="기간필터계좌", provider="키움증권", account_type="BROKERAGE")
    db_session.add(account)
    db_session.commit()

    last_snap_date = datetime.date(2026, 7, 31)
    snap_date = datetime.date(2026, 8, 5)
    db_session.add(AccountSnapshot(
        account_id=account.id, snapshot_date=last_snap_date,
        period_deposit=0.0, total_valuation=0.0, total_profit=0.0
    ))
    db_session.commit()

    new_transactions = [
        # 직전 스냅샷 당일 -> period_deposit 제외
        TransactionSchema(
            account_id=account.id, asset_id=krw.id, transaction_date=last_snap_date,
            type="DEPOSIT", quantity=10000.0, price=1.0, total_amount=10000.0, currency="KRW"
        ),
        # 기간 내 -> period_deposit 포함
        TransactionSchema(
            account_id=account.id, asset_id=krw.id, transaction_date=snap_date,
            type="DEPOSIT", quantity=50000.0, price=1.0, total_amount=50000.0, currency="KRW"
        ),
        # 기준일 초과 -> period_deposit 제외
        TransactionSchema(
            account_id=account.id, asset_id=krw.id, transaction_date=snap_date + datetime.timedelta(days=1),
            type="DEPOSIT", quantity=90000.0, price=1.0, total_amount=90000.0, currency="KRW"
        ),
    ]

    req = BrokerageCalculateRequest(
        account_id=account.id,
        snapshot_date=snap_date,
        new_transactions=new_transactions,
        current_krw=60000.0,
        current_usd=0.0,
        exchange_rate=1350.0,
    )
    res = await calculate_brokerage_snapshot(req, db_session)
    assert res.period_deposit == pytest.approx(50000.0)










