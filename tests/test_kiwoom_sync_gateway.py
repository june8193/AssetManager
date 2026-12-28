# -*- coding: utf-8 -*-
"""가짜 키움 게이트웨이 어댑터 주입 기반 KiwoomTransactionService 계약 테스트 모듈.

HTTP 계층이나 전역 인증 싱글톤 패치 없이 공개 인터페이스(sync_transactions)와
가짜 게이트웨이 심(seam)만으로 동기화 파이프라인의 관찰 가능한 동작과 불변식을 검증합니다.
"""

import datetime
import pytest
from sqlalchemy.orm import Session

from src.backend.models import Account, Asset, Transaction, User
from src.backend.services.kiwoom_sync_service import KiwoomTransactionService
from src.kiwoom.client import AsyncKiwoomClient


class FakeKiwoomGateway:
    """테스트용 인메모리 키움 동기화 게이트웨이 어댑터."""

    def __init__(
        self,
        accounts_config: dict[str, dict] | None = None,
        domestic_by_token: dict[str, list[dict]] | None = None,
        overseas_by_token_and_date: dict[tuple[str, str | None], list[dict]] | None = None,
        ledger_by_token: dict[str, list[dict]] | None = None,
        token_errors: dict[str, Exception] | None = None,
    ) -> None:
        self.accounts_config: dict[str, dict] = accounts_config if accounts_config is not None else {}
        self._domestic_by_token = domestic_by_token or {}
        self._overseas_by_token_and_date = overseas_by_token_and_date or {}
        self._ledger_by_token = ledger_by_token or {}
        self._token_errors = token_errors or {}
        self.throttle_count = 0
        self.ledger_calls: list[tuple[str, str, str | None]] = []
        self.overseas_calls: list[tuple[str | None, str | None]] = []
        self.closed = False

    async def throttle(self) -> None:
        self.throttle_count += 1

    async def get_valid_token(self, account_name: str | None = None) -> str:
        key = account_name or "default"
        if key in self._token_errors:
            raise self._token_errors[key]
        return f"token::{key}"

    async def get_domestic_executions(
        self,
        token: str | None = None,
    ) -> list[dict]:
        return list(self._domestic_by_token.get(token or "", []))

    async def get_overseas_executions(
        self,
        target_date: str | None = None,
        token: str | None = None,
    ) -> list[dict]:
        self.overseas_calls.append((target_date, token))
        return list(self._overseas_by_token_and_date.get((token or "", target_date), []))

    async def get_comprehensive_ledger(
        self,
        start_dt: str,
        end_dt: str,
        token: str | None = None,
    ) -> list[dict]:
        self.ledger_calls.append((start_dt, end_dt, token))
        return list(self._ledger_by_token.get(token or "", []))

    async def aclose(self) -> None:
        self.closed = True


@pytest.fixture
def seed_kiwoom_env(db_session: Session) -> dict:
    """인메모리 SQLite 테스트용 사용자·계좌·자산을 생성합니다."""
    user = User(name="홍길동")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    acc_main = Account(
        user_id=user.id,
        name="5526-9093",
        provider="키움증권",
        alias="국내주식",
        account_type="BROKERAGE",
        is_active=True,
    )
    acc_us = Account(
        user_id=user.id,
        name="6066-7729",
        provider="키움증권",
        alias="미국주식",
        account_type="BROKERAGE",
        is_active=True,
    )
    db_session.add_all([acc_main, acc_us])

    assets = {
        "KRW": Asset(ticker="KRW", name="원화예수금", major_category="현금", sub_category="원화예수금", country="KR"),
        "USD": Asset(ticker="USD", name="달러예수금", major_category="현금", sub_category="달러예수금", country="US"),
        "005930": Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR"),
        "001230": Asset(ticker="001230", name="맥쿼리인프라", major_category="주식", sub_category="알파(성장)", country="KR"),
        "AAPL": Asset(ticker="AAPL", name="Apple", major_category="주식", sub_category="코어(지수)", country="US"),
    }
    db_session.add_all(assets.values())
    db_session.commit()

    return {
        "user": user,
        "accounts": {"5526-9093": acc_main, "6066-7729": acc_us},
        "assets": assets,
    }


def test_default_service_uses_async_kiwoom_client_gateway():
    """게이트웨이를 지정하지 않으면 프로덕션 어댑터(AsyncKiwoomClient)를 기본으로 사용합니다."""
    service = KiwoomTransactionService(request_delay=0.1)
    assert isinstance(service.gateway, AsyncKiwoomClient)
    assert service.gateway.request_delay == 0.1


@pytest.mark.asyncio
async def test_gateway_injection_syncs_realtime_and_skips_unconfigured_account(
    db_session: Session,
    seed_kiwoom_env: dict,
):
    """주입된 가짜 게이트웨이로 당일 동기화, 미설정 계좌 스킵, 재동기화 멱등성을 검증합니다."""
    today = datetime.date.today()
    yesterday_str = (today - datetime.timedelta(days=1)).strftime("%Y%m%d")
    today_str = today.strftime("%Y%m%d")

    gateway = FakeKiwoomGateway(
        accounts_config={
            "5526-9093": {"app_key": "k1", "secret_key": "s1"},
        },
        domestic_by_token={
            "token::5526-9093": [
                {
                    "ord_no": "ORD_KR_1",
                    "stk_cd": "A005930",
                    "stk_nm": "삼성전자",
                    "io_tp_nm": "+매수",
                    "cntr_pric": "70000",
                    "cntr_qty": "2",
                    "cntr_tm": "093012",
                }
            ]
        },
        overseas_by_token_and_date={
            ("token::5526-9093", yesterday_str): [
                {
                    "ord_no": "ORD_US_YDAY",
                    "stk_cd": "AAPL",
                    "frgn_stk_nm": "Apple",
                    "slby_tp": "2",
                    "cntr_uv": "200.0",
                    "cntr_qty": "1",
                    "cntr_tm": "231000",
                },
                {
                    "ord_no": "ORD_US_ZERO",
                    "stk_cd": "AAPL",
                    "frgn_stk_nm": "Apple",
                    "slby_tp": "2",
                    "cntr_uv": "200.0",
                    "cntr_qty": "0",
                },
            ]
        },
    )

    service = KiwoomTransactionService(gateway=gateway)
    first = await service.sync_transactions(db_session, days=1)

    assert first["status"] == "success"
    assert first["success_count"] == 2
    assert first["failed_accounts"] == []
    # 주입된 게이트웨이는 서비스가 임의로 닫지 않습니다.
    assert gateway.closed is False
    assert gateway.overseas_calls == [
        (yesterday_str, "token::5526-9093"),
        (today_str, "token::5526-9093"),
    ]
    assert gateway.throttle_count == 3

    saved = db_session.query(Transaction).all()
    assert len(saved) == 2
    by_ext = {tx.external_id: tx for tx in saved}
    assert by_ext["ORD_KR_1"].asset.ticker == "005930"
    assert by_ext["ORD_US_YDAY"].currency == "USD"
    assert by_ext["ORD_US_YDAY"].memo == "키움 자동저장 (해외체결)"

    second = await service.sync_transactions(db_session, days=1)
    assert second["success_count"] == 0


@pytest.mark.asyncio
async def test_gateway_injection_preserves_token_error_and_retroactive_overseas_memo(
    db_session: Session,
    seed_kiwoom_env: dict,
):
    """계좌 토큰 오류 보고 및 소급 해외체결 정규화(동일 파싱 경로)를 검증합니다."""
    today = datetime.date.today()
    today_str = today.strftime("%Y%m%d")
    start_str = (today - datetime.timedelta(days=2)).strftime("%Y%m%d")

    gateway = FakeKiwoomGateway(
        accounts_config={
            "5526-9093": {"app_key": "k1", "secret_key": "s1"},
            "6066-7729": {"app_key": "k2", "secret_key": "s2"},
        },
        token_errors={"5526-9093": RuntimeError("토큰 발급 실패")},
        overseas_by_token_and_date={
            ("token::6066-7729", today_str): [
                {
                    "ord_no": "ORD_US_RETRO",
                    "stk_cd": "AAPL",
                    "stk_nm": "Apple",
                    "io_tp_nm": "매도",
                    "cntr_pric": "210.5",
                    "cntr_qty": "2",
                    "ord_tm": "041500",
                }
            ]
        },
    )

    service = KiwoomTransactionService(gateway=gateway)
    result = await service.sync_transactions(db_session, days=3)

    assert result["status"] == "success"
    assert result["failed_accounts"] == [
        {"account_name": "5526-9093", "error": "토큰 발급 실패"}
    ]
    assert gateway.ledger_calls == [(start_str, today_str, "token::6066-7729")]
    assert result["success_count"] == 1

    saved = db_session.query(Transaction).filter(Transaction.external_id == "ORD_US_RETRO").one()
    assert saved.type == "SELL"
    assert saved.total_amount == 421.0
    assert saved.memo == "키움 자동저장 (해외체결 소급)"


@pytest.mark.asyncio
async def test_unified_pipeline_manual_match_and_legacy_dedup_for_normal_and_exchange(
    db_session: Session,
    seed_kiwoom_env: dict,
):
    """일반 거래(정확 일치)와 환전 거래(허용 오차 일치)의 수동 매칭 및 레거시 중복 방지를 검증합니다."""
    today = datetime.date.today()
    today_str = today.strftime("%Y%m%d")
    acc = seed_kiwoom_env["accounts"]["5526-9093"]
    samsung = seed_kiwoom_env["assets"]["005930"]
    krw = seed_kiwoom_env["assets"]["KRW"]
    usd = seed_kiwoom_env["assets"]["USD"]

    manual_stock = Transaction(
        account_id=acc.id,
        asset_id=samsung.id,
        transaction_date=today,
        type="BUY",
        quantity=3.0,
        price=70000.0,
        total_amount=210000.0,
        currency="KRW",
        source="MANUAL",
        external_id=None,
    )
    manual_fx = Transaction(
        account_id=acc.id,
        asset_id=krw.id,
        target_asset_id=usd.id,
        transaction_date=today,
        type="EXCHANGE",
        quantity=100.0,
        price=1400.0,
        total_amount=140000.0,
        currency="KRW",
        source="MANUAL",
        external_id=None,
    )
    legacy_stock = Transaction(
        account_id=acc.id,
        asset_id=samsung.id,
        transaction_date=today,
        type="SELL",
        quantity=1.0,
        price=71000.0,
        total_amount=71000.0,
        currency="KRW",
        source="AUTO_KIWOOM",
        external_id=None,
    )
    legacy_fx = Transaction(
        account_id=acc.id,
        asset_id=usd.id,
        target_asset_id=krw.id,
        transaction_date=today,
        type="EXCHANGE",
        quantity=70000.0,
        price=1400.0,
        total_amount=50.0,
        currency="USD",
        source="AUTO_KIWOOM",
        external_id=None,
    )
    db_session.add_all([manual_stock, manual_fx, legacy_stock, legacy_fx])
    db_session.commit()

    gateway = FakeKiwoomGateway(
        accounts_config={"5526-9093": {"app_key": "k1", "secret_key": "s1"}},
        domestic_by_token={
            "token::5526-9093": [
                {
                    "ord_no": "ORD_MATCH_KR",
                    "stk_cd": "005930",
                    "stk_nm": "삼성전자",
                    "io_tp_nm": "+매수",
                    "cntr_pric": "70000",
                    "cntr_qty": "3",
                },
                {
                    "stk_cd": "005930",
                    "stk_nm": "삼성전자",
                    "io_tp_nm": "-매도",
                    "cntr_pric": "71000",
                    "cntr_qty": "1",
                },
            ]
        },
        ledger_by_token={
            "token::5526-9093": [
                {
                    "trde_dt": today_str,
                    "seq": "FX001",
                    "trde_kind_nm": "환전",
                    "rmrk_nm": "외화매수환전",
                    "trde_amt": "140005",
                    "fc_trde_amt": "100.0",
                    "trde_unit": "1400.05",
                },
                {
                    "trde_dt": today_str,
                    "trde_kind_nm": "환전",
                    "rmrk_nm": "외화매도환전",
                    "io_tp_nm": "외화매도",
                    "trde_amt": "70000",
                    "fc_trde_amt": "50.0",
                    "trde_unit": "1400.0",
                },
            ]
        },
    )

    service = KiwoomTransactionService(gateway=gateway)
    result = await service.sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert result["success_count"] == 2
    assert all(item["is_manual_matched"] for item in result["synced_transactions"])

    db_session.refresh(manual_stock)
    db_session.refresh(manual_fx)
    assert manual_stock.source == "AUTO_KIWOOM"
    assert manual_stock.external_id == "ORD_MATCH_KR"
    assert manual_fx.source == "AUTO_KIWOOM"
    assert manual_fx.external_id == f"{today_str}_FX001"
    assert db_session.query(Transaction).count() == 4


@pytest.mark.asyncio
async def test_gateway_invariants_cross_dedup_proc_tm_and_withholding_tax_guard(
    db_session: Session,
    seed_kiwoom_env: dict,
):
    """국내 교차 중복 방지, 소급 매매 proc_tm 제외, 원천징수세 분리, 과거 소급 보호 가드를 검증합니다."""
    today = datetime.date.today()
    today_str = today.strftime("%Y%m%d")
    acc = seed_kiwoom_env["accounts"]["5526-9093"]
    samsung = seed_kiwoom_env["assets"]["005930"]
    macquarie = seed_kiwoom_env["assets"]["001230"]

    # 기존 당일 체결(교차 중복 대상) + 기존 부모 배당(과거 소급 보호 가드 대상)
    existing_exec = Transaction(
        account_id=acc.id,
        asset_id=samsung.id,
        transaction_date=today,
        type="BUY",
        quantity=5.0,
        price=70000.0,
        total_amount=350000.0,
        currency="KRW",
        source="AUTO_KIWOOM",
        external_id="ORD_EXISTING_KR",
    )
    existing_parent_div = Transaction(
        account_id=acc.id,
        asset_id=macquarie.id,
        transaction_date=today,
        type="INTEREST",
        quantity=0.0,
        price=0.0,
        total_amount=10000.0,
        currency="KRW",
        source="AUTO_KIWOOM",
        external_id=f"{today_str}_DIV_OLD",
    )
    db_session.add_all([existing_exec, existing_parent_div])
    db_session.commit()

    gateway = FakeKiwoomGateway(
        accounts_config={"5526-9093": {"app_key": "k1", "secret_key": "s1"}},
        ledger_by_token={
            "token::5526-9093": [
                # 교차 중복으로 스킵되어야 함
                {
                    "trde_dt": today_str,
                    "cntr_dt": today_str,
                    "seq": "TR_DUP",
                    "rmrk_nm": "장내매수",
                    "stex_nm": "KRX",
                    "stk_cd": "005930",
                    "stk_nm": "삼성전자",
                    "trde_amt": "350000",
                    "trde_qty_jwa_cnt": "5",
                },
                # 신규 소급 매매: proc_tm만 존재하므로 traded_at에 시각이 붙지 않아야 함
                {
                    "trde_dt": today_str,
                    "cntr_dt": today_str,
                    "seq": "TR_NEW",
                    "rmrk_nm": "장내매수",
                    "stex_nm": "KRX",
                    "stk_cd": "005930",
                    "stk_nm": "삼성전자",
                    "trde_amt": "140000",
                    "trde_qty_jwa_cnt": "2",
                    "proc_tm": "181500",
                },
                # 기존 부모 배당: 파생 TAX도 보호 가드로 스킵되어야 함
                {
                    "trde_dt": today_str,
                    "seq": "DIV_OLD",
                    "rmrk_nm": "배당금",
                    "stk_cd": "001230",
                    "stk_nm": "맥쿼리인프라",
                    "trde_amt": "10000",
                    "incm_resi_tax": "1540",
                    "crnc_cd": "KRW",
                },
                # 신규 국내 배당: 원천징수세 _TAX 파생 분리 기록되어야 함
                {
                    "trde_dt": today_str,
                    "seq": "DIV_NEW",
                    "rmrk_nm": "배당금",
                    "stk_cd": "001230",
                    "stk_nm": "맥쿼리인프라",
                    "trde_amt": "20000",
                    "incm_resi_tax": "3080",
                    "crnc_cd": "KRW",
                    "proc_tm": "091200",
                },
            ]
        },
    )

    service = KiwoomTransactionService(gateway=gateway)
    result = await service.sync_transactions(db_session, days=3)

    assert result["status"] == "success"
    assert result["success_count"] == 3  # TR_NEW, DIV_NEW, DIV_NEW_TAX

    by_ext = {
        tx.external_id: tx
        for tx in db_session.query(Transaction).filter(Transaction.account_id == acc.id).all()
    }
    assert f"{today_str}_TR_DUP" not in by_ext
    assert f"{today_str}_TR_NEW" in by_ext
    assert f"{today_str}_DIV_OLD_TAX" not in by_ext
    assert by_ext[f"{today_str}_DIV_NEW"].total_amount == 20000.0
    assert by_ext[f"{today_str}_DIV_NEW_TAX"].type == "TAX"
    assert by_ext[f"{today_str}_DIV_NEW_TAX"].total_amount == 3080.0

    synced_by_type_and_amt = {
        (item["type"], item["total_amount"]): item for item in result["synced_transactions"]
    }
    # 소급 매매는 proc_tm 폴백 제외 -> 날짜만 반환
    assert synced_by_type_and_amt[("BUY", 140000.0)]["traded_at"] == today.isoformat()
    # 비매매 배당은 proc_tm 유지
    assert synced_by_type_and_amt[("INTEREST", 20000.0)]["traded_at"] == f"{today.isoformat()} 09:12"
