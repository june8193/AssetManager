"""거래·스냅샷 타입화 도메인 예외 및 HTTP 상태 코드 매핑 계약을 검증하는 테스트 모듈입니다."""

from datetime import date
from unittest.mock import patch

import pytest

from src.backend.models import Account, Asset, User
from src.backend.schemas import (
    BankCalculateRequest,
    BankSaveRequest,
    BrokerageSaveRequest,
    TransactionSchema,
    TransferTransactionRequest,
    UnifiedSaveRequest,
)
from src.backend.services.ledger_errors import (
    CashAssetValidationError,
    DomainEntityNotFoundError,
    DomainRuleViolationError,
    InvalidDomainInputError,
    LedgerDomainError,
    RequiredSystemAssetMissingError,
)
from src.backend.services.snapshot_engine import SnapshotEngine
from src.backend.services.transaction_service import TransactionService


@pytest.fixture
def domain_error_seed(db_session):
    """도메인 예외 검증용 기본 사용자·계좌·자산 데이터를 생성합니다."""
    user = User(id=101, name="예외테스터")
    acc_bank = Account(id=201, user_id=101, name="은행계좌", provider="국민", account_type="BANK", is_active=True)
    acc_brok = Account(id=202, user_id=101, name="증권계좌", provider="키움", account_type="BROKERAGE", is_active=True)
    krw = Asset(id=301, ticker="KRW", name="원화", major_category="현금", sub_category="원화예수금", country="KR")
    usd = Asset(id=302, ticker="USD", name="달러", major_category="현금", sub_category="달러예수금", country="US")
    stock = Asset(id=303, ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR")
    db_session.add_all([user, acc_bank, acc_brok, krw, usd, stock])
    db_session.commit()
    return {
        "user": user,
        "acc_bank": acc_bank,
        "acc_brok": acc_brok,
        "krw": krw,
        "usd": usd,
        "stock": stock,
    }


def test_transaction_service_raises_typed_domain_errors(db_session, domain_error_seed):
    """TransactionService가 실패 원인에 맞는 타입화 도메인 예외를 발생시키는지 검증합니다."""
    acc1 = domain_error_seed["acc_bank"]
    krw = domain_error_seed["krw"]
    stock = domain_error_seed["stock"]
    service = TransactionService(db_session)

    # 잘못된 입력(400): 동일 계좌 이체, 동일 환전 자산, 비현금 자산 지정
    with pytest.raises(InvalidDomainInputError):
        service.create_transfer_pair(
            TransferTransactionRequest(
                source_account_id=acc1.id,
                target_account_id=acc1.id,
                asset_id=krw.id,
                amount=10000.0,
                transaction_date=date(2026, 8, 1),
            )
        )

    with pytest.raises(InvalidDomainInputError):
        service.create_transaction(
            TransactionSchema(
                account_id=acc1.id,
                asset_id=krw.id,
                target_asset_id=krw.id,
                transaction_date=date(2026, 8, 1),
                type="EXCHANGE",
                quantity=100.0,
                price=1.0,
                total_amount=100.0,
                currency="KRW",
            )
        )

    with pytest.raises(CashAssetValidationError) as exc_info:
        service.create_transaction(
            TransactionSchema(
                account_id=acc1.id,
                asset_id=stock.id,
                transaction_date=date(2026, 8, 1),
                type="DEPOSIT",
                total_amount=10000.0,
                currency="KRW",
            )
        )
    assert isinstance(exc_info.value, InvalidDomainInputError)

    # 대상 미존재(404): 미존재 자산, 미존재 거래 수정/삭제
    with pytest.raises(DomainEntityNotFoundError):
        service.create_transaction(
            TransactionSchema(
                account_id=acc1.id,
                asset_id=999999,
                transaction_date=date(2026, 8, 1),
                type="DEPOSIT",
                total_amount=10000.0,
                currency="KRW",
            )
        )

    with pytest.raises(DomainEntityNotFoundError):
        service.update_transaction(
            999999,
            TransactionSchema(
                account_id=acc1.id,
                asset_id=krw.id,
                transaction_date=date(2026, 8, 1),
                type="DEPOSIT",
                total_amount=10000.0,
                currency="KRW",
            ),
        )

    with pytest.raises(DomainEntityNotFoundError):
        service.delete_transaction(999999)

    # 도메인 규칙 위반(422): 환전 도착 자산 누락, 이체 도착 계좌 누락, 빈 일괄 등록
    with pytest.raises(DomainRuleViolationError):
        service.create_transaction(
            TransactionSchema(
                account_id=acc1.id,
                asset_id=krw.id,
                target_asset_id=None,
                transaction_date=date(2026, 8, 1),
                type="EXCHANGE",
                quantity=100.0,
                price=1350.0,
                total_amount=135000.0,
                currency="KRW",
            )
        )

    with pytest.raises(DomainRuleViolationError):
        service.build_transfer_pair_from_schema(
            TransactionSchema(
                account_id=acc1.id,
                target_account_id=None,
                asset_id=krw.id,
                transaction_date=date(2026, 8, 1),
                type="TRANSFER",
                total_amount=10000.0,
                currency="KRW",
            )
        )

    with pytest.raises(DomainRuleViolationError):
        service.create_transactions_bulk([])

    # 수정 시 동일 계좌 이체 / 도착 계좌 누락
    created = service.create_transaction(
        TransactionSchema(
            account_id=acc1.id,
            asset_id=krw.id,
            transaction_date=date(2026, 8, 1),
            type="DEPOSIT",
            total_amount=5000.0,
            currency="KRW",
        )
    )
    with pytest.raises(DomainRuleViolationError):
        service.update_transaction(
            created.id,
            TransactionSchema(
                account_id=acc1.id,
                target_account_id=None,
                asset_id=krw.id,
                transaction_date=date(2026, 8, 1),
                type="TRANSFER",
                total_amount=5000.0,
                currency="KRW",
            ),
        )
    with pytest.raises(InvalidDomainInputError):
        service.update_transaction(
            created.id,
            TransactionSchema(
                account_id=acc1.id,
                target_account_id=acc1.id,
                asset_id=krw.id,
                transaction_date=date(2026, 8, 1),
                type="TRANSFER",
                total_amount=5000.0,
                currency="KRW",
            ),
        )
    # 기본 계층 및 ValueError 하위 호환성 확인
    assert issubclass(LedgerDomainError, ValueError)


@pytest.mark.asyncio
async def test_snapshot_engine_raises_typed_domain_errors(db_session, domain_error_seed):
    """SnapshotEngine이 실패 원인에 맞는 타입화 도메인 예외를 발생시키는지 검증합니다."""
    acc_bank = domain_error_seed["acc_bank"]
    engine = SnapshotEngine(db_session)

    # 음수 asset_id -> InvalidDomainInputError (400)
    with pytest.raises(InvalidDomainInputError):
        await engine.calculate_bank(
            BankCalculateRequest(
                account_id=acc_bank.id,
                snapshot_date=date(2026, 8, 1),
                new_transactions=[
                    TransactionSchema(
                        account_id=acc_bank.id,
                        asset_id=-5,
                        transaction_date=date(2026, 8, 1),
                        type="DEPOSIT",
                        total_amount=1000.0,
                        currency="KRW",
                    )
                ],
            )
        )

    # 지원하지 않는 통화(레거시 asset_id=0) -> DomainRuleViolationError (422)
    with pytest.raises(DomainRuleViolationError):
        await engine.calculate_bank(
            BankCalculateRequest(
                account_id=acc_bank.id,
                snapshot_date=date(2026, 8, 1),
                new_transactions=[
                    TransactionSchema(
                        account_id=acc_bank.id,
                        asset_id=0,
                        transaction_date=date(2026, 8, 1),
                        type="DEPOSIT",
                        total_amount=1000.0,
                        currency="EUR",
                    )
                ],
            )
        )

    # 미존재 자산(asset_id=999999) -> DomainEntityNotFoundError (404)
    with pytest.raises(DomainEntityNotFoundError):
        await engine.calculate_bank(
            BankCalculateRequest(
                account_id=acc_bank.id,
                snapshot_date=date(2026, 8, 1),
                new_transactions=[
                    TransactionSchema(
                        account_id=acc_bank.id,
                        asset_id=999999,
                        transaction_date=date(2026, 8, 1),
                        type="DEPOSIT",
                        total_amount=1000.0,
                        currency="KRW",
                    )
                ],
            )
        )

    # 시스템 필수 현금 자산(KRW/USD) DB 미등록 -> RequiredSystemAssetMissingError (500)
    db_session.query(Asset).filter(Asset.ticker == "USD").delete()
    db_session.commit()

    with pytest.raises(RequiredSystemAssetMissingError):
        await engine.save_brokerage(
            BrokerageSaveRequest(snapshot_date=date(2026, 8, 1), exchange_rate=1350.0, accounts=[])
        )
    with pytest.raises(RequiredSystemAssetMissingError):
        await engine.save_unified(
            UnifiedSaveRequest(
                snapshot_date=date(2026, 8, 1),
                exchange_rate=1350.0,
                brokerage_accounts=[],
                bank_accounts=[],
            )
        )
    with pytest.raises(RequiredSystemAssetMissingError):
        await engine.calculate_bank(
            BankCalculateRequest(
                account_id=acc_bank.id,
                snapshot_date=date(2026, 8, 1),
                new_transactions=[
                    TransactionSchema(
                        account_id=acc_bank.id,
                        asset_id=0,
                        transaction_date=date(2026, 8, 1),
                        type="DEPOSIT",
                        total_amount=1000.0,
                        currency="USD",
                    )
                ],
            )
        )

    db_session.query(Asset).filter(Asset.ticker == "KRW").delete()
    db_session.commit()
    with pytest.raises(RequiredSystemAssetMissingError):
        await engine.save_bank(BankSaveRequest(snapshot_date=date(2026, 8, 1), accounts=[]))
    with pytest.raises(RequiredSystemAssetMissingError):
        await engine.calculate_bank(
            BankCalculateRequest(
                account_id=acc_bank.id,
                snapshot_date=date(2026, 8, 1),
                new_transactions=[
                    TransactionSchema(
                        account_id=acc_bank.id,
                        asset_id=0,
                        transaction_date=date(2026, 8, 1),
                        type="DEPOSIT",
                        total_amount=1000.0,
                        currency="KRW",
                    )
                ],
            )
        )


@pytest.mark.parametrize(
    "exc_cls,misleading_message,expected_status",
    [
        (InvalidDomainInputError, "찾을 수 없습니다", 400),
        (CashAssetValidationError, "rewritten cash asset message", 400),
        (DomainEntityNotFoundError, "동일할 수 없습니다", 404),
        (DomainRuleViolationError, "데이터베이스에서 자산을 찾을 수 없습니다", 422),
        (RequiredSystemAssetMissingError, "서로 달라야", 500),
    ],
)
def test_routers_map_http_status_by_exception_type_not_message(
    client, db_session, domain_error_seed, exc_cls, misleading_message, expected_status
):
    """오류 문구가 바뀌거나 타 유형 키워드가 포함돼도 예외 타입만으로 HTTP 상태 코드가 결정되는지 검증합니다."""
    acc_bank = domain_error_seed["acc_bank"]
    krw = domain_error_seed["krw"]

    tx_payload = {
        "account_id": acc_bank.id,
        "asset_id": krw.id,
        "transaction_date": "2026-08-01",
        "type": "DEPOSIT",
        "quantity": 1000.0,
        "price": 1.0,
        "total_amount": 1000.0,
        "currency": "KRW",
    }
    snap_payload = {
        "account_id": acc_bank.id,
        "snapshot_date": "2026-08-01",
        "new_transactions": [tx_payload],
    }

    with patch.object(TransactionService, "create_transaction", side_effect=exc_cls(misleading_message)):
        tx_resp = client.post("/api/db/transactions", json=tx_payload)
    assert tx_resp.status_code == expected_status
    assert tx_resp.json()["detail"] == misleading_message

    with patch.object(SnapshotEngine, "calculate_bank", side_effect=exc_cls(misleading_message)):
        snap_resp = client.post("/api/db/snapshots/bank/calculate", json=snap_payload)
    assert snap_resp.status_code == expected_status
    assert snap_resp.json()["detail"] == misleading_message


def test_transaction_and_snapshot_routers_share_consistent_http_contracts(
    client, db_session, domain_error_seed
):
    """실제 서비스→라우터 경로에서 거래·스냅샷 엔드포인트의 400/404/422/500 계약이 일관되는지 검증합니다."""
    acc_bank = domain_error_seed["acc_bank"]
    krw = domain_error_seed["krw"]

    # 1. 미존재 자산 -> 거래·스냅샷 모두 404
    missing_asset_tx = {
        "account_id": acc_bank.id,
        "asset_id": 999999,
        "transaction_date": "2026-08-01",
        "type": "DEPOSIT",
        "total_amount": 1000.0,
        "currency": "KRW",
    }
    assert client.post("/api/db/transactions", json=missing_asset_tx).status_code == 404
    assert client.post(
        "/api/db/snapshots/bank/calculate",
        json={"account_id": acc_bank.id, "snapshot_date": "2026-08-01", "new_transactions": [missing_asset_tx]},
    ).status_code == 404

    # 2. 동일 출발/도착 자산 환전 -> 거래·스냅샷 모두 400
    same_asset_exchange = {
        "account_id": acc_bank.id,
        "asset_id": krw.id,
        "target_asset_id": krw.id,
        "transaction_date": "2026-08-01",
        "type": "EXCHANGE",
        "quantity": 1000.0,
        "price": 1.0,
        "total_amount": 1000.0,
        "currency": "KRW",
    }
    assert client.post("/api/db/transactions", json=same_asset_exchange).status_code == 400
    assert client.post(
        "/api/db/snapshots/bank/calculate",
        json={"account_id": acc_bank.id, "snapshot_date": "2026-08-01", "new_transactions": [same_asset_exchange]},
    ).status_code == 400

    # 3. 음수 asset_id -> 스냅샷 400
    neg_asset_tx = {**missing_asset_tx, "asset_id": -1}
    assert client.post(
        "/api/db/snapshots/bank/calculate",
        json={"account_id": acc_bank.id, "snapshot_date": "2026-08-01", "new_transactions": [neg_asset_tx]},
    ).status_code == 400

    # 4. 미지원 통화(레거시 asset_id=0) -> 스냅샷 422
    unsupported_currency_tx = {**missing_asset_tx, "asset_id": 0, "currency": "EUR"}
    assert client.post(
        "/api/db/snapshots/bank/calculate",
        json={
            "account_id": acc_bank.id,
            "snapshot_date": "2026-08-01",
            "new_transactions": [unsupported_currency_tx],
        },
    ).status_code == 422

    # 5. 미존재 거래 수정/삭제 -> 404
    valid_tx = {
        "account_id": acc_bank.id,
        "asset_id": krw.id,
        "transaction_date": "2026-08-01",
        "type": "DEPOSIT",
        "total_amount": 1000.0,
        "currency": "KRW",
    }
    assert client.put("/api/db/transactions/999999", json=valid_tx).status_code == 404
    assert client.delete("/api/db/transactions/999999").status_code == 404

    # 6. 필수 시스템 기준 현금 자산(USD) 미존재 -> 증권 스냅샷 저장 500
    db_session.query(Asset).filter(Asset.ticker == "USD").delete()
    db_session.commit()
    assert client.post(
        "/api/db/snapshots/brokerage/save",
        json={"snapshot_date": "2026-08-01", "exchange_rate": 1350.0, "accounts": []},
    ).status_code == 500

