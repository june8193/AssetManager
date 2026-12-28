"""SnapshotEngine 단위 및 원자성 검증 테스트."""

import pytest
from datetime import date
from sqlalchemy.orm import Session

from src.backend.models import User, Account, Asset, Transaction, AccountSnapshot, ExchangeRate
from src.backend.schemas import (
    TransactionSchema,
    BrokerageCalculateRequest,
    BrokerageSaveAccountRequest,
    BrokerageSaveRequest,
    BankCalculateRequest,
    BankSaveAccountRequest,
    BankSaveRequest,
    SaveSnapshotRequest,
    UnifiedSaveRequest,
)
from src.backend.services.ledger_engine import LedgerEngine
from src.backend.services.snapshot_engine import SnapshotEngine
from src.backend.services.transaction_service import CashAssetValidationError


@pytest.fixture
def seed_snapshot_data(db_session: Session):
    """테스트용 기본 데이터(사용자, 계좌, 자산, 초기 거래) 시딩."""
    user = User(id=101, name="엔진테스터")
    acc_brokerage = Account(id=201, user_id=101, name="증권계좌1", provider="키움", account_type="BROKERAGE", is_active=True)
    acc_bank = Account(id=202, user_id=101, name="은행계좌1", provider="국민", account_type="BANK", is_active=True)
    
    asset_krw = Asset(id=301, ticker="KRW", name="원화예수금", major_category="현금", sub_category="원화예수금", country="KR")
    asset_usd = Asset(id=302, ticker="USD", name="달러예수금", major_category="현금", sub_category="달러예수금", country="US")
    asset_stock = Asset(id=303, ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR")

    db_session.add_all([user, acc_brokerage, acc_bank, asset_krw, asset_usd, asset_stock])
    db_session.commit()

    # 초기 거래 기록
    tx_init_brokerage = Transaction(
        account_id=201,
        asset_id=301,
        transaction_date=date(2026, 7, 1),
        type="INITIAL_BALANCE",
        quantity=1000000.0,
        price=1.0,
        total_amount=1000000.0,
        currency="KRW"
    )
    tx_init_bank = Transaction(
        account_id=202,
        asset_id=301,
        transaction_date=date(2026, 7, 1),
        type="INITIAL_BALANCE",
        quantity=500000.0,
        price=1.0,
        total_amount=500000.0,
        currency="KRW"
    )
    db_session.add_all([tx_init_brokerage, tx_init_bank])
    db_session.commit()

    return {
        "user": user,
        "acc_brokerage": acc_brokerage,
        "acc_bank": acc_bank,
        "asset_krw": asset_krw,
        "asset_usd": asset_usd,
        "asset_stock": asset_stock,
    }


@pytest.mark.asyncio
async def test_snapshot_engine_preview(db_session, seed_snapshot_data):
    """SnapshotEngine.preview()를 통한 계좌별 평가액 및 예수금 산출 검증."""
    engine = SnapshotEngine(db_session)
    previews = await engine.preview(snapshot_date=date(2026, 8, 1), exchange_rate=1350.0)

    assert len(previews) >= 2
    brokerage_preview = next(p for p in previews if p.account_id == 201)
    bank_preview = next(p for p in previews if p.account_id == 202)

    assert brokerage_preview.total_valuation == 1000000.0
    assert bank_preview.total_valuation == 500000.0


@pytest.mark.asyncio
async def test_snapshot_engine_calculate_brokerage_diff(db_session, seed_snapshot_data):
    """SnapshotEngine.calculate_brokerage()를 통한 증권 계좌 차액 산출 검증."""
    engine = SnapshotEngine(db_session)
    
    # 신규 배당 입금 거래가 없는 상태에서 실제 잔액이 1,050,000원(50,000원 차액 발생)일 때
    req = BrokerageCalculateRequest(
        account_id=201,
        snapshot_date=date(2026, 8, 1),
        new_transactions=[],
        current_krw=1050000.0,
        current_usd=0.0,
        exchange_rate=1350.0
    )
    res = await engine.calculate_brokerage(req)
    
    assert res.theoretical_krw == 1000000.0
    assert res.diff_krw == 50000.0
    assert res.diff_usd == 0.0


@pytest.mark.asyncio
async def test_snapshot_engine_calculate_bank(db_session, seed_snapshot_data):
    """SnapshotEngine.calculate_bank()를 통한 은행 계좌 잔액 및 항목별 집계 검증."""
    engine = SnapshotEngine(db_session)
    
    new_tx = TransactionSchema(
        account_id=202,
        asset_id=301,
        transaction_date=date(2026, 7, 15),
        type="INTEREST",
        quantity=15000.0,
        price=1.0,
        total_amount=15000.0,
        currency="KRW"
    )
    req = BankCalculateRequest(
        account_id=202,
        snapshot_date=date(2026, 8, 1),
        new_transactions=[new_tx]
    )
    res = await engine.calculate_bank(req)

    assert res.theoretical_krw == 515000.0
    assert res.total_interest == 15000.0


@pytest.mark.asyncio
async def test_snapshot_engine_save_unified_atomicity(db_session, seed_snapshot_data):
    """SnapshotEngine.save_unified()의 원자적 저장 무결성(환율+보정거래+스냅샷) 검증."""
    engine = SnapshotEngine(db_session)

    brokerage_acc_req = BrokerageSaveAccountRequest(
        account_id=201,
        new_transactions=[],
        diff_krw=30000.0,  # 3만원 차액 보정
        diff_usd=0.0
    )
    bank_acc_req = BankSaveAccountRequest(
        account_id=202,
        new_transactions=[
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 8, 1),
                type="DEPOSIT",
                quantity=100000.0,
                price=1.0,
                total_amount=100000.0,
                currency="KRW"
            )
        ],
        total_valuation=600000.0
    )
    req = UnifiedSaveRequest(
        snapshot_date=date(2026, 8, 1),
        exchange_rate=1350.0,
        brokerage_accounts=[brokerage_acc_req],
        bank_accounts=[bank_acc_req]
    )

    saved_snapshots = await engine.save_unified(req)
    assert len(saved_snapshots) == 2

    # 1. 환율 저장 확인
    rate_record = db_session.query(ExchangeRate).filter(ExchangeRate.date == date(2026, 8, 1)).first()
    assert rate_record is not None
    assert rate_record.rate == 1350.0

    # 2. CASH_ADJUSTMENT 보정 거래 생성 확인
    adj_tx = db_session.query(Transaction).filter(
        Transaction.account_id == 201,
        Transaction.type == "CASH_ADJUSTMENT",
        Transaction.transaction_date == date(2026, 8, 1)
    ).first()
    assert adj_tx is not None
    assert adj_tx.total_amount == 30000.0

    # 3. 스냅샷 캐시 영속화 확인
    snaps = db_session.query(AccountSnapshot).filter(AccountSnapshot.snapshot_date == date(2026, 8, 1)).all()
    assert len(snaps) == 2


def test_snapshot_engine_delete_and_latest(db_session, seed_snapshot_data):
    """SnapshotEngine의 최신 날짜 조회 및 삭제 동작 검증."""
    engine = SnapshotEngine(db_session)

    # 스냅샷 생성
    snap = AccountSnapshot(
        account_id=201,
        snapshot_date=date(2026, 8, 1),
        period_deposit=0.0,
        total_valuation=1030000.0,
        total_profit=30000.0
    )
    db_session.add(snap)
    db_session.commit()

    # 최신 날짜 조회
    latest = engine.get_latest_snapshot_date()
    assert latest == date(2026, 8, 1)

    # 삭제
    engine.delete_snapshots_by_date(date(2026, 8, 1))
    db_session.commit()

    assert engine.get_latest_snapshot_date() is None


@pytest.mark.asyncio
async def test_snapshot_engine_integrity_warnings(db_session, seed_snapshot_data):
    """SnapshotEngine의 정합성 경고(차액 발생, 은행 계좌 비정상 수익) 생성 검증."""
    engine = SnapshotEngine(db_session)

    # 1. 증권 계좌 차액 발생 시 경고 검증
    req_brokerage = BrokerageCalculateRequest(
        account_id=201,
        snapshot_date=date(2026, 8, 1),
        new_transactions=[],
        current_krw=1050000.0,
        current_usd=10.0,
        exchange_rate=1350.0
    )
    res_brokerage = await engine.calculate_brokerage(req_brokerage)
    assert len(res_brokerage.integrity_warnings) >= 2
    assert any("원화 차액" in w for w in res_brokerage.integrity_warnings)
    assert any("달러 차액" in w for w in res_brokerage.integrity_warnings)

    # 2. 은행 계좌 비정상 수익 발생 시 경고 검증 (초기 50만원 계좌인데 추가 거래 없이 잔고가 60만원으로 변동되어 기간수익 10만원 발생 시)
    # 거래 없이 잔고가 변한 경우 (신규 트랜잭션 없이 이전 스냅샷 대비 잔고 차이)
    snap_bank_prev = AccountSnapshot(
        account_id=202,
        snapshot_date=date(2026, 7, 1),
        period_deposit=500000.0,
        total_valuation=500000.0,
        total_profit=0.0
    )
    db_session.add(snap_bank_prev)
    db_session.commit()

    # 신규 거래로 10만원 입금이 아니라 이체나 다른 유형으로 처리되어 period_profit이 발생하는 경우 테스트
    # 혹은 calculate_bank에서 period_profit != 0 일 때 경고 발생
    req_bank = BankCalculateRequest(
        account_id=202,
        snapshot_date=date(2026, 8, 1),
        new_transactions=[
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 7, 20),
                type="CASH_ADJUSTMENT",
                quantity=50000.0,
                price=1.0,
                total_amount=50000.0,
                currency="KRW"
            )
        ]
    )
    res_bank = await engine.calculate_bank(req_bank)
    assert res_bank.period_profit == 50000.0
    assert len(res_bank.integrity_warnings) >= 1
    assert any("기간 수익" in w for w in res_bank.integrity_warnings)


@pytest.mark.asyncio
async def test_snapshot_engine_decoupled_from_dashboard_and_uses_injected_provider(
    db_session, seed_snapshot_data, spy_market_adapter
):
    """SnapshotEngine이 DashboardService를 인스턴스화하지 않고 주입된 provider와 PortfolioValuation을 사용한다."""
    from datetime import timedelta
    from unittest.mock import patch
    from src.backend.market import MarketDataProvider
    from src.backend.models import HistoricalPrice
    from src.backend.services.dashboard_service import DashboardService

    snap_date = date(2026, 8, 1)
    # 삼성전자 10주 @ 70,000 매수 (현금 300,000 남음)
    db_session.add_all([
        Transaction(
            account_id=201,
            asset_id=303,
            transaction_date=date(2026, 7, 10),
            type="BUY",
            quantity=10.0,
            price=70_000.0,
            total_amount=700_000.0,
            currency="KRW",
        ),
        HistoricalPrice(ticker="005930", price_date=snap_date - timedelta(days=1), close_price=75_000.0),
    ])
    db_session.commit()

    adapter = spy_market_adapter()
    # 현재가 실패(0.0) 시 직전 유효 종가(75,000)로 폴백되어야 함
    adapter.set_current_price("005930", 0.0)
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)

    with patch.object(DashboardService, "__init__", side_effect=AssertionError("DashboardService는 인스턴스화되면 안 됩니다")):
        engine = SnapshotEngine(db_session, provider=provider)
        assert not hasattr(engine, "dashboard_service")

        with patch.object(provider.calendar, "is_kr_market_open", return_value=True):
            previews = await engine.preview(snapshot_date=snap_date, exchange_rate=1350.0)
            calc_res = await engine.calculate_brokerage(
                BrokerageCalculateRequest(
                    account_id=201,
                    snapshot_date=snap_date,
                    new_transactions=[],
                    current_krw=300_000.0,
                    current_usd=0.0,
                    exchange_rate=1350.0,
                )
            )

    brokerage_preview = next(p for p in previews if p.account_id == 201)
    # 현금 300,000 + 삼성전자 10 * 75,000(종가 폴백) = 1,050,000
    assert brokerage_preview.total_valuation == pytest.approx(1_050_000.0)
    assert calc_res.total_valuation == pytest.approx(1_050_000.0)
    assert adapter.current_price_calls == [["005930"], ["005930"]]


@pytest.mark.asyncio
async def test_snapshot_engine_save_unified_intermediate_uses_valuation_sync_fallback(
    db_session, seed_snapshot_data, spy_market_adapter
):
    """중간 날짜 연속 스냅샷이 PortfolioValuation.evaluate_sync로 기준일 환율 및 직전 유효 종가를 해석한다."""
    from src.backend.market import MarketDataProvider
    from src.backend.models import HistoricalPrice

    t_last = date(2026, 7, 10)
    t_mid = date(2026, 7, 11)
    t_today = date(2026, 7, 12)

    db_session.add_all([
        AccountSnapshot(
            account_id=201, snapshot_date=t_last, period_deposit=0.0, total_valuation=1_000_000.0, total_profit=0.0,
        ),
        AccountSnapshot(
            account_id=202, snapshot_date=t_last, period_deposit=0.0, total_valuation=500_000.0, total_profit=0.0,
        ),
        Transaction(
            account_id=201, asset_id=303, transaction_date=t_last,
            type="BUY", quantity=10.0, price=70_000.0, total_amount=700_000.0, currency="KRW",
        ),
        Transaction(
            account_id=201, asset_id=302, transaction_date=t_last,
            type="DEPOSIT", quantity=100.0, price=1.0, total_amount=100.0, currency="USD",
        ),
        ExchangeRate(date=t_last, currency="USD", rate=1400.0),
        ExchangeRate(date=t_mid, currency="USD", rate=0.0),  # 비유효 환율 무시
        HistoricalPrice(ticker="005930", price_date=t_last, close_price=72_000.0),
        HistoricalPrice(ticker="005930", price_date=t_mid, close_price=-1.0),  # 센티널 무시
    ])
    db_session.commit()

    adapter = spy_market_adapter()
    adapter.set_current_price("005930", 73_000.0)
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)
    engine = SnapshotEngine(db_session, provider=provider)

    req = UnifiedSaveRequest(
        snapshot_date=t_today,
        exchange_rate=1450.0,
        brokerage_accounts=[
            BrokerageSaveAccountRequest(account_id=201, new_transactions=[], diff_krw=0.0, diff_usd=0.0)
        ],
        bank_accounts=[
            BankSaveAccountRequest(account_id=202, new_transactions=[], total_valuation=500_000.0)
        ],
    )
    saved = await engine.save_unified(req)
    mid_brok = next(s for s in saved if s.account_id == 201 and s.snapshot_date == t_mid)
    # 현금 KRW 300,000 + USD 100 * 1400 (140,000) + 삼성 10 * 72,000 (720,000) = 1,160,000
    assert mid_brok.total_valuation == pytest.approx(1_160_000.0)


@pytest.mark.asyncio
async def test_bank_calculate_and_save_validate_transactions_like_brokerage(
    db_session, seed_snapshot_data, client
):
    """은행 계산·저장 경로(엔진 및 API)가 증권 경로와 동일한 거래 검증 규약을 적용하는지 검증."""
    engine = SnapshotEngine(db_session)

    non_cash_tx = TransactionSchema(
        account_id=202,
        asset_id=303,  # 삼성전자(비현금)
        transaction_date=date(2026, 7, 20),
        type="DEPOSIT",
        quantity=10000.0,
        price=1.0,
        total_amount=10000.0,
        currency="KRW",
    )
    missing_asset_tx = TransactionSchema(
        account_id=202,
        asset_id=99999,
        transaction_date=date(2026, 7, 20),
        type="DEPOSIT",
        quantity=10000.0,
        price=1.0,
        total_amount=10000.0,
        currency="KRW",
    )
    negative_asset_tx = TransactionSchema(
        account_id=202,
        asset_id=-1,
        transaction_date=date(2026, 7, 20),
        type="DEPOSIT",
        quantity=10000.0,
        price=1.0,
        total_amount=10000.0,
        currency="KRW",
    )
    transfer_missing_target_tx = TransactionSchema(
        account_id=202,
        asset_id=301,
        target_account_id=None,
        transaction_date=date(2026, 7, 20),
        type="TRANSFER",
        quantity=10000.0,
        price=1.0,
        total_amount=10000.0,
        currency="KRW",
    )
    transfer_same_account_tx = TransactionSchema(
        account_id=202,
        asset_id=301,
        target_account_id=202,
        transaction_date=date(2026, 7, 20),
        type="TRANSFER",
        quantity=10000.0,
        price=1.0,
        total_amount=10000.0,
        currency="KRW",
    )

    # 1. 엔진 calculate_bank 검증
    with pytest.raises(CashAssetValidationError):
        await engine.calculate_bank(
            BankCalculateRequest(account_id=202, snapshot_date=date(2026, 8, 1), new_transactions=[non_cash_tx])
        )
    with pytest.raises(ValueError, match="자산을 찾을 수 없습니다"):
        await engine.calculate_bank(
            BankCalculateRequest(account_id=202, snapshot_date=date(2026, 8, 1), new_transactions=[missing_asset_tx])
        )
    with pytest.raises(ValueError, match="유효하지 않은 자산"):
        await engine.calculate_bank(
            BankCalculateRequest(account_id=202, snapshot_date=date(2026, 8, 1), new_transactions=[negative_asset_tx])
        )
    with pytest.raises(ValueError, match="도착 계좌.*필수"):
        await engine.calculate_bank(
            BankCalculateRequest(account_id=202, snapshot_date=date(2026, 8, 1), new_transactions=[transfer_missing_target_tx])
        )
    with pytest.raises(ValueError, match="동일"):
        await engine.calculate_bank(
            BankCalculateRequest(account_id=202, snapshot_date=date(2026, 8, 1), new_transactions=[transfer_same_account_tx])
        )

    # 2. 엔진 save_bank 검증 (비현금 자산, 존재하지 않는 자산, 음수 자산)
    with pytest.raises(CashAssetValidationError):
        await engine.save_bank(
            BankSaveRequest(
                snapshot_date=date(2026, 8, 1),
                accounts=[BankSaveAccountRequest(account_id=202, new_transactions=[non_cash_tx], total_valuation=510000.0)],
            )
        )
    with pytest.raises(ValueError, match="자산을 찾을 수 없습니다"):
        await engine.save_bank(
            BankSaveRequest(
                snapshot_date=date(2026, 8, 1),
                accounts=[BankSaveAccountRequest(account_id=202, new_transactions=[missing_asset_tx], total_valuation=510000.0)],
            )
        )

    # 3. API HTTP 상태 코드 대칭성 검증 (/api/db/snapshots/bank/calculate)
    resp_non_cash = client.post(
        "/api/db/snapshots/bank/calculate",
        json={
            "account_id": 202,
            "snapshot_date": "2026-08-01",
            "new_transactions": [non_cash_tx.model_dump(mode="json")],
        },
    )
    assert resp_non_cash.status_code == 400

    resp_missing = client.post(
        "/api/db/snapshots/bank/calculate",
        json={
            "account_id": 202,
            "snapshot_date": "2026-08-01",
            "new_transactions": [missing_asset_tx.model_dump(mode="json")],
        },
    )
    assert resp_missing.status_code == 404

    resp_same_acc = client.post(
        "/api/db/snapshots/bank/calculate",
        json={
            "account_id": 202,
            "snapshot_date": "2026-08-01",
            "new_transactions": [transfer_same_account_tx.model_dump(mode="json")],
        },
    )
    assert resp_same_acc.status_code == 400


@pytest.mark.asyncio
async def test_bank_calculate_applies_period_filter_and_single_ledger_replay(
    db_session, seed_snapshot_data
):
    """calculate_bank가 기간 필터(start_date, end_date)와 단일 get_positions 리플레이(extra_transactions)를 적용하는지 검증."""
    # 직전 스냅샷: 2026-07-10, 평가액 500,000원
    db_session.add(
        AccountSnapshot(
            account_id=202,
            snapshot_date=date(2026, 7, 10),
            period_deposit=500000.0,
            total_valuation=500000.0,
            total_profit=0.0,
        )
    )
    db_session.commit()

    engine = SnapshotEngine(db_session)
    req = BankCalculateRequest(
        account_id=202,
        snapshot_date=date(2026, 8, 1),
        new_transactions=[
            # 기간 이전(<= 7/10): theoretical에는 as_of(8/1) 이하로 반영되지만, 기간 집계에는 제외되어야 함
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 7, 5),
                type="DEPOSIT",
                quantity=50000.0,
                price=1.0,
                total_amount=50000.0,
                currency="KRW",
            ),
            # 직전 스냅샷 당일(== 7/10): 기간 집계에는 제외되어야 함
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 7, 10),
                type="WITHDRAW",
                quantity=10000.0,
                price=1.0,
                total_amount=10000.0,
                currency="KRW",
            ),
            # 기간 내(7/10 < d <= 8/1): theoretical과 기간 집계 모두 포함
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 7, 20),
                type="DEPOSIT",
                quantity=100000.0,
                price=1.0,
                total_amount=100000.0,
                currency="KRW",
            ),
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 7, 25),
                type="INTEREST",
                quantity=3000.0,
                price=1.0,
                total_amount=3000.0,
                currency="KRW",
            ),
            # 기준일 초과(> 8/1): theoretical과 기간 집계 모두 제외
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 8, 5),
                type="DEPOSIT",
                quantity=200000.0,
                price=1.0,
                total_amount=200000.0,
                currency="KRW",
            ),
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 8, 5),
                type="INTEREST",
                quantity=9999.0,
                price=1.0,
                total_amount=9999.0,
                currency="KRW",
            ),
        ],
    )

    res = await engine.calculate_bank(req)

    # theoretical_krw: 500,000(초기) + 50,000(7/5) - 10,000(7/10) + 100,000(7/20) + 3,000(7/25) = 643,000 (8/5 제외)
    assert res.theoretical_krw == pytest.approx(643000.0)
    # 기간 집계 (7/10 < d <= 8/1): DEPOSIT 100,000, WITHDRAW 0, INTEREST 3,000
    assert res.total_deposit == pytest.approx(100000.0)
    assert res.total_withdraw == pytest.approx(0.0)
    assert res.total_interest == pytest.approx(3000.0)
    assert res.period_deposit == pytest.approx(100000.0)
    # period_profit: 643,000 - 500,000(직전 평가) - 100,000(기간 순입금) = 43,000
    assert res.period_profit == pytest.approx(43000.0)


@pytest.mark.asyncio
async def test_bank_calculate_single_replay_respects_initial_balance_baseline(
    db_session, seed_snapshot_data
):
    """new_transactions에 INITIAL_BALANCE가 포함될 때 단일 리플레이로 기준선 이전 DB 거래가 제외되는지 검증."""
    engine = SnapshotEngine(db_session)
    # DB에는 2026-07-01 INITIAL_BALANCE 500,000원이 있음.
    # 2026-07-15에 새로운 INITIAL_BALANCE 800,000원이 추가 거래로 들어오면
    # 단일 리플레이에서는 기준선(7/15) 이전(7/1) DB 거래가 제외되어 800,000원이 되어야 함.
    req = BankCalculateRequest(
        account_id=202,
        snapshot_date=date(2026, 8, 1),
        new_transactions=[
            TransactionSchema(
                account_id=202,
                asset_id=301,
                transaction_date=date(2026, 7, 15),
                type="INITIAL_BALANCE",
                quantity=800000.0,
                price=1.0,
                total_amount=800000.0,
                currency="KRW",
            )
        ],
    )
    res = await engine.calculate_bank(req)
    assert res.theoretical_krw == pytest.approx(800000.0)


@pytest.mark.asyncio
async def test_ledger_get_positions_ignores_other_account_initial_balance_in_extra_transactions(
    db_session, seed_snapshot_data
):
    """extra_transactions에 타 계좌의 INITIAL_BALANCE가 섞여 들어와도 대상 계좌 잔액이 왜곡되지 않는지 검증."""
    other_account_ib = TransactionSchema(
        account_id=201,  # 대상 계좌(202)가 아닌 타 계좌(201)
        asset_id=301,
        transaction_date=date(2026, 7, 15),
        type="INITIAL_BALANCE",
        quantity=999999.0,
        price=1.0,
        total_amount=999999.0,
        currency="KRW",
    )

    state = LedgerEngine.get_positions(
        db_session,
        account_id=202,
        as_of=date(2026, 8, 1),
        extra_transactions=[other_account_ib],
    )
    # 타 계좌(201)의 7/15 INITIAL_BALANCE는 무시되어야 하므로 계좌 202의 7/1 초기 잔액 500,000원이 유지됨
    assert state.cash_krw == pytest.approx(500000.0)


@pytest.mark.asyncio
async def test_save_bank_and_brokerage_atomic_rollback_on_failure(
    db_session, seed_snapshot_data, monkeypatch
):
    """save_bank와 save_brokerage 모두 저장 도중 예외 발생 시 거래·환율·중간/당일 스냅샷이 전부 롤백되는지 검증."""
    # 직전 스냅샷(7/30)을 심어 중간 스냅샷(7/31) 생성 경로도 함께 통과시킨다.
    db_session.add_all([
        AccountSnapshot(
            account_id=201,
            snapshot_date=date(2026, 7, 30),
            period_deposit=1000000.0,
            total_valuation=1000000.0,
            total_profit=0.0,
        ),
        AccountSnapshot(
            account_id=202,
            snapshot_date=date(2026, 7, 30),
            period_deposit=500000.0,
            total_valuation=500000.0,
            total_profit=0.0,
        ),
    ])
    db_session.commit()

    engine = SnapshotEngine(db_session)

    async def fail_preview(*args, **kwargs):
        raise RuntimeError("프리뷰 강제 실패")

    monkeypatch.setattr(engine, "preview", fail_preview)

    # 1. save_bank 롤백 검증
    bank_req = BankSaveRequest(
        snapshot_date=date(2026, 8, 1),
        accounts=[
            BankSaveAccountRequest(
                account_id=202,
                total_valuation=550000.0,
                new_transactions=[
                    TransactionSchema(
                        account_id=202,
                        asset_id=301,
                        transaction_date=date(2026, 8, 1),
                        type="DEPOSIT",
                        quantity=50000.0,
                        price=1.0,
                        total_amount=50000.0,
                        currency="KRW",
                        memo="롤백대상은행입금",
                    )
                ],
            )
        ],
    )
    with pytest.raises(RuntimeError, match="프리뷰 강제 실패"):
        await engine.save_bank(bank_req)

    assert db_session.query(Transaction).filter(Transaction.memo == "롤백대상은행입금").count() == 0
    assert db_session.query(AccountSnapshot).filter(AccountSnapshot.snapshot_date > date(2026, 7, 30)).count() == 0

    # 2. save_brokerage 롤백 검증
    brok_req = BrokerageSaveRequest(
        snapshot_date=date(2026, 8, 1),
        exchange_rate=1380.0,
        accounts=[
            BrokerageSaveAccountRequest(
                account_id=201,
                new_transactions=[],
                diff_krw=25000.0,
                diff_usd=0.0,
            )
        ],
    )
    with pytest.raises(RuntimeError, match="프리뷰 강제 실패"):
        await engine.save_brokerage(brok_req)

    assert db_session.query(ExchangeRate).filter(ExchangeRate.date == date(2026, 8, 1)).count() == 0
    assert db_session.query(Transaction).filter(Transaction.type == "CASH_ADJUSTMENT").count() == 0
    assert db_session.query(AccountSnapshot).filter(AccountSnapshot.snapshot_date > date(2026, 7, 30)).count() == 0


@pytest.mark.asyncio
async def test_save_entries_validate_required_cash_assets(db_session):
    """KRW/USD 필수 자산이 없을 때 통합·증권·은행 저장 진입점이 일관된 오류를 발생시키는지 검증."""
    engine = SnapshotEngine(db_session)

    with pytest.raises(ValueError, match="KRW"):
        await engine.save_bank(BankSaveRequest(snapshot_date=date(2026, 8, 1), accounts=[]))
    with pytest.raises(ValueError, match="KRW 또는 USD"):
        await engine.save_brokerage(
            BrokerageSaveRequest(snapshot_date=date(2026, 8, 1), exchange_rate=1350.0, accounts=[])
        )
    with pytest.raises(ValueError, match="KRW 또는 USD"):
        await engine.save_unified(
            UnifiedSaveRequest(
                snapshot_date=date(2026, 8, 1),
                exchange_rate=1350.0,
                brokerage_accounts=[],
                bank_accounts=[],
            )
        )

    # KRW만 있을 때: save_brokerage / save_unified는 USD 누락으로 실패해야 함
    db_session.add(
        Asset(id=901, ticker="KRW", name="원화", major_category="현금", sub_category="원화예수금", country="KR")
    )
    db_session.commit()

    with pytest.raises(ValueError, match="KRW 또는 USD"):
        await engine.save_brokerage(
            BrokerageSaveRequest(snapshot_date=date(2026, 8, 1), exchange_rate=1350.0, accounts=[])
        )
    with pytest.raises(ValueError, match="KRW 또는 USD"):
        await engine.save_unified(
            UnifiedSaveRequest(
                snapshot_date=date(2026, 8, 1),
                exchange_rate=1350.0,
                brokerage_accounts=[],
                bank_accounts=[],
            )
        )


@pytest.mark.asyncio
async def test_save_bank_with_missing_usd_asset_allows_krw_legacy_and_rejects_usd_legacy(db_session):
    """KRW 자산만 존재하는 DB에서 save_bank는 KRW 레거시(asset_id=0)를 허용하고 USD 레거시(asset_id=0)는 거부한다."""
    user = User(id=701, name="은행단독")
    acc_bank = Account(id=702, user_id=701, name="신한", provider="신한", account_type="BANK", is_active=True)
    krw = Asset(id=703, ticker="KRW", name="원화", major_category="현금", sub_category="원화예수금", country="KR")
    db_session.add_all([user, acc_bank, krw])
    db_session.commit()

    engine = SnapshotEngine(db_session)

    # KRW 레거시 저장 성공
    saved = await engine.save_bank(
        BankSaveRequest(
            snapshot_date=date(2026, 8, 1),
            accounts=[
                BankSaveAccountRequest(
                    account_id=702,
                    total_valuation=100000.0,
                    new_transactions=[
                        TransactionSchema(
                            account_id=702,
                            asset_id=0,
                            transaction_date=date(2026, 8, 1),
                            type="DEPOSIT",
                            total_amount=100000.0,
                            currency="KRW",
                        )
                    ],
                )
            ],
        )
    )
    assert len(saved) == 1
    assert saved[0].total_valuation == pytest.approx(100000.0)

    # USD 레거시 저장 실패 및 롤백
    with pytest.raises(ValueError, match="KRW 또는 USD"):
        await engine.save_bank(
            BankSaveRequest(
                snapshot_date=date(2026, 8, 2),
                accounts=[
                    BankSaveAccountRequest(
                        account_id=702,
                        total_valuation=200000.0,
                        new_transactions=[
                            TransactionSchema(
                                account_id=702,
                                asset_id=0,
                                transaction_date=date(2026, 8, 2),
                                type="DEPOSIT",
                                total_amount=100.0,
                                currency="USD",
                            )
                        ],
                    )
                ],
            )
        )
    assert db_session.query(AccountSnapshot).filter(AccountSnapshot.snapshot_date == date(2026, 8, 2)).count() == 0

