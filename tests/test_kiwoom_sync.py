# -*- coding: utf-8 -*-
"""가짜 키움 게이트웨이 주입 기반 KiwoomTransactionService 도메인·계약 테스트 모듈.

HTTP 계층(httpx)이나 전역 인증 싱글톤 패치 없이 공개 인터페이스(sync_transactions)와
FakeKiwoomGateway 심(seam)만으로 동기화 파이프라인의 관찰 가능한 동작과 불변식을 검증합니다.
HTTP 전송·429 백오프·kt00015 연속조회 헤더 프로토콜은 tests/test_async_kiwoom_client.py에서 검증합니다.
"""

import datetime
from unittest.mock import patch

import pytest
from sqlalchemy.orm import Session

from src.backend.models import Account, Asset, Transaction, User
from src.backend.services.kiwoom_sync_service import KiwoomTransactionService
from src.kiwoom.client import AsyncKiwoomClient

SINGLE_ACCOUNT = "5526-9093"
US_ACCOUNT = "6066-7729"
SINGLE_TOKEN = f"token::{SINGLE_ACCOUNT}"
US_TOKEN = f"token::{US_ACCOUNT}"
_MULTI_ACCOUNTS_CONFIG = {
    SINGLE_ACCOUNT: {"app_key": "k1", "secret_key": "s1"},
    US_ACCOUNT: {"app_key": "k2", "secret_key": "s2"},
}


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
        """FakeKiwoomGateway를 초기화합니다.

        Args:
            accounts_config: 설정 파일에 등록된 계좌별 인증 설정 맵.
            domestic_by_token: 토큰별 국내 당일 체결 응답 목록.
            overseas_by_token_and_date: (토큰, 조회일자)별 해외 체결 응답 목록.
            ledger_by_token: 토큰별 종합거래내역 원장 응답 목록.
            token_errors: 계좌명별 토큰 발급 시 발생시킬 예외 맵.
        """
        self.accounts_config: dict[str, dict] = accounts_config if accounts_config is not None else {}
        self._domestic_by_token = domestic_by_token or {}
        self._overseas_by_token_and_date = overseas_by_token_and_date or {}
        self._ledger_by_token = ledger_by_token or {}
        self._token_errors = token_errors or {}
        self.throttle_count = 0
        self.token_calls: list[str | None] = []
        self.overseas_calls: list[tuple[str | None, str | None]] = []
        self.ledger_calls: list[tuple[str, str, str | None]] = []
        self.closed = False

    async def throttle(self) -> None:
        """연속 API 호출 스로틀링 횟수를 기록합니다."""
        self.throttle_count += 1

    async def get_valid_token(self, account_name: str | None = None) -> str:
        """계좌명 기반 모의 토큰을 반환하거나 설정된 예외를 발생시킵니다.

        Args:
            account_name: 토큰을 요청할 계좌명.

        Returns:
            str: 모의 Bearer 토큰 문자열.
        """
        self.token_calls.append(account_name)
        if account_name in self._token_errors:
            raise self._token_errors[account_name]
        return f"token::{account_name}"

    async def get_domestic_executions(self, token: str | None = None) -> list[dict]:
        """국내 당일 체결 응답을 반환합니다."""
        return list(self._domestic_by_token.get(token or "", []))

    async def get_overseas_executions(
        self,
        target_date: str | None = None,
        token: str | None = None,
    ) -> list[dict]:
        """해외 체결 응답을 반환하고 호출 일자·토큰을 기록합니다."""
        self.overseas_calls.append((target_date, token))
        return list(self._overseas_by_token_and_date.get((token or "", target_date), []))

    async def get_comprehensive_ledger(
        self,
        start_dt: str,
        end_dt: str,
        token: str | None = None,
    ) -> list[dict]:
        """종합거래내역 원장 응답을 반환하고 호출 기간·토큰을 기록합니다."""
        self.ledger_calls.append((start_dt, end_dt, token))
        return list(self._ledger_by_token.get(token or "", []))

    async def aclose(self) -> None:
        """종료 호출 여부를 기록합니다."""
        self.closed = True


def _make_single_gateway(
    domestic: list[dict] | None = None,
    overseas_by_date: dict[str | None, list[dict]] | None = None,
    ledger: list[dict] | None = None,
    account_name: str = SINGLE_ACCOUNT,
) -> FakeKiwoomGateway:
    """단일 계좌용 FakeKiwoomGateway를 생성합니다.

    Args:
        domestic: 국내 당일 체결 응답 목록.
        overseas_by_date: 조회일자별 해외 체결 응답 목록.
        ledger: 종합거래내역 원장 응답 목록.
        account_name: 단일 동기화 대상 계좌명.

    Returns:
        FakeKiwoomGateway: 구성된 가짜 게이트웨이 인스턴스.
    """
    token = f"token::{account_name}"
    return FakeKiwoomGateway(
        accounts_config={account_name: {"app_key": "k1", "secret_key": "s1"}},
        domestic_by_token={token: domestic} if domestic else {},
        overseas_by_token_and_date=(
            {(token, dt): rows for dt, rows in overseas_by_date.items()}
            if overseas_by_date
            else {}
        ),
        ledger_by_token={token: ledger} if ledger else {},
    )


def _make_ledger_domestic_trade(
    trde_dt: str,
    cntr_dt: str,
    trde_no: str,
    stk_cd: str,
    stk_nm: str,
    rmrk_nm: str,
    qty: str,
    trde_amt: str,
    proc_tm: str = "01:57:03",
    **extra,
) -> dict:
    """kt00015 소급 국내 주식 매매 항목을 생성합니다.

    Args:
        trde_dt: 결제/거래일자(YYYYMMDD).
        cntr_dt: 실제 체결일자(YYYYMMDD).
        trde_no: 원장 거래번호.
        stk_cd: 종목코드(접두사 A 포함 가능).
        stk_nm: 종목명.
        rmrk_nm: 적요명(예: 장내매수, 장내매도).
        qty: 거래 수량 문자열.
        trde_amt: 원화 거래금액 문자열.
        proc_tm: 원장 처리시각 문자열.
        **extra: 추가 응답 필드(trde_tm, cntr_tm, prcsr 등).

    Returns:
        dict: kt00015 응답 단일 매매 항목 딕셔너리.
    """
    item = {
        "trde_dt": trde_dt,
        "cntr_dt": cntr_dt,
        "trde_no": trde_no,
        "rmrk_nm": rmrk_nm,
        "stk_cd": stk_cd,
        "stk_nm": stk_nm,
        "stex_nm": "KRX",
        "crnc_cd": "KRW",
        "trde_qty_jwa_cnt": qty,
        "trde_amt": trde_amt,
        "fc_trde_amt": "0.00",
        "proc_tm": proc_tm,
    }
    item.update(extra)
    return item


def _make_split_kodex_kospi100_ledger_items() -> list[dict]:
    """KODEX 코스피100(237350) 호가별 분할 체결 3행(19+22+24주=65주) 원장 항목을 생성합니다."""
    return [
        _make_ledger_domestic_trade("20260624", "20260622", "000000011", "A237350", "KODEX 코스피100", "장내매수", "19", "292296"),
        _make_ledger_domestic_trade("20260624", "20260622", "000000012", "A237350", "KODEX 코스피100", "장내매수", "22", "338470"),
        _make_ledger_domestic_trade("20260624", "20260622", "000000013", "A237350", "KODEX 코스피100", "장내매수", "24", "369249"),
    ]


@pytest.fixture
def setup_test_data(db_session: Session) -> dict:
    """인메모리 SQLite 테스트용 사용자·계좌·기본 자산을 생성합니다."""
    user = User(name="홍길동")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    account1 = Account(user_id=user.id, name=SINGLE_ACCOUNT, provider="키움증권", alias="주식", account_type="BROKERAGE", is_active=True)
    account2 = Account(user_id=user.id, name=US_ACCOUNT, provider="키움증권", alias="미국주식", account_type="BROKERAGE", is_active=True)
    db_session.add_all([account1, account2])

    assets = {
        "KRW": Asset(ticker="KRW", name="원화예수금", major_category="현금", sub_category="원화예수금", country="KR"),
        "USD": Asset(ticker="USD", name="달러예수금", major_category="현금", sub_category="달러예수금", country="US"),
        "005930": Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR"),
        "AAPL": Asset(ticker="AAPL", name="Apple", major_category="주식", sub_category="코어(지수)", country="US"),
        "001230": Asset(ticker="001230", name="맥쿼리인프라", major_category="주식", sub_category="알파(성장)", country="KR"),
    }
    db_session.add_all(assets.values())
    db_session.commit()

    return {
        "user": user,
        "accounts": {SINGLE_ACCOUNT: account1, US_ACCOUNT: account2},
        "assets": assets,
    }


def _seed_tiger_usd_bond_etf(db_session: Session) -> Asset:
    """국내 상장 ETF 자산(329750)을 DB에 추가합니다."""
    etf = Asset(ticker="329750", name="TIGER 미국달러단기채권액티브", major_category="주식", sub_category="알파(성장)", country="KR")
    db_session.add(etf)
    db_session.commit()
    return etf


def _seed_kodex_etfs(db_session: Session) -> dict[str, Asset]:
    """교차 중복 방지 테스트용 국내 상장 ETF 자산들을 DB에 추가합니다."""
    etfs = {
        "360750": Asset(ticker="360750", name="KODEX 미국S&P500", major_category="주식", sub_category="코어(지수)", country="KR"),
        "379810": Asset(ticker="379810", name="KODEX 미국나스닥100TR", major_category="주식", sub_category="코어(지수)", country="KR"),
        "237350": Asset(ticker="237350", name="KODEX 코스피100", major_category="주식", sub_category="코어(지수)", country="KR"),
    }
    db_session.add_all(etfs.values())
    db_session.commit()
    return etfs


# ---------------------------------------------------------------------------
# 1. 게이트웨이 기본/주입 계약, 라우터, 계좌 관리, 스로틀링, 병합 원장
# ---------------------------------------------------------------------------

def test_default_service_uses_async_kiwoom_client_gateway():
    """게이트웨이를 지정하지 않으면 프로덕션 어댑터(AsyncKiwoomClient)를 기본으로 사용합니다."""
    service = KiwoomTransactionService(request_delay=0.1)
    assert isinstance(service.gateway, AsyncKiwoomClient)
    assert service.gateway.request_delay == 0.1


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomTransactionService.sync_transactions")
async def test_sync_transactions_api_endpoint(mock_sync, client):
    """FastAPI 라우터 엔드포인트(/api/kiwoom/sync-transactions) 호출을 검증합니다."""
    mock_sync.return_value = {
        "status": "success",
        "success_count": 2,
        "pending_count": 0,
        "synced_transactions": [],
        "unregistered_assets": [],
    }
    response = client.post("/api/kiwoom/sync-transactions?days=7")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["success_count"] == 2
    mock_sync.assert_called_once()


@pytest.mark.asyncio
async def test_sync_transactions_multi_accounts(db_session: Session, setup_test_data: dict):
    """다중 계좌별 토큰 스위칭 분리 적재, 미등록 자산 보류, 주입 게이트웨이 미종료, 재동기화 멱등성을 검증합니다."""
    today = datetime.date.today()
    today_str = today.strftime("%Y%m%d")

    gateway = FakeKiwoomGateway(
        domestic_by_token={
            SINGLE_TOKEN: [
                {"stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "+매수", "cntr_pric": 72000, "cntr_qty": 10},
            ],
        },
        overseas_by_token_and_date={
            (US_TOKEN, today_str): [
                {"ord_no": "ORD_AAPL_001", "stk_cd": "AAPL", "frgn_stk_nm": "Apple", "slby_tp": "1", "slby_tp_nm": "매도", "cntr_uv": "185.0", "cntr_qty": "5"},
                {"ord_no": "ORD_NVDA_001", "stk_cd": "NVDA", "frgn_stk_nm": "NVIDIA", "slby_tp": "2", "slby_tp_nm": "매수", "cntr_uv": "120.0", "cntr_qty": "3"},
            ],
        },
        ledger_by_token={
            SINGLE_TOKEN: [
                {"trde_dt": "20260719", "rmrk_nm": "배당금", "stk_cd": "001230", "stk_nm": "맥쿼리인프라", "trde_amt": 15000, "trde_qty_jwa_cnt": 0},
            ],
        },
    )

    service = KiwoomTransactionService(gateway=gateway)
    first = await service.sync_transactions(db_session, days=1)

    assert first["status"] == "success"
    assert first["success_count"] == 3
    assert first["pending_count"] == 1
    assert gateway.closed is False

    acc1 = setup_test_data["accounts"][SINGLE_ACCOUNT]
    acc2 = setup_test_data["accounts"][US_ACCOUNT]
    assert db_session.query(Transaction).filter(Transaction.account_id == acc1.id).count() == 2
    txs_acc2 = db_session.query(Transaction).filter(Transaction.account_id == acc2.id).all()
    assert len(txs_acc2) == 1
    assert txs_acc2[0].asset.ticker == "AAPL"

    second = await service.sync_transactions(db_session, days=1)
    assert second["success_count"] == 0


@pytest.mark.asyncio
async def test_sync_transactions_account_failure_reporting(db_session: Session, setup_test_data: dict):
    """계좌 토큰 오류 발생 시 failed_accounts에 보고하고 나머지 정상 계좌는 계속 동기화하는지 검증합니다."""
    today = datetime.date.today()
    today_str = today.strftime("%Y%m%d")
    start_str = (today - datetime.timedelta(days=2)).strftime("%Y%m%d")

    gateway = FakeKiwoomGateway(
        accounts_config=_MULTI_ACCOUNTS_CONFIG,
        token_errors={SINGLE_ACCOUNT: RuntimeError("인증 토큰 오류 발생")},
        overseas_by_token_and_date={
            (US_TOKEN, today_str): [
                {"ord_no": "ORD_US_OK", "stk_cd": "AAPL", "stk_nm": "Apple", "io_tp_nm": "매도", "cntr_pric": "210.5", "cntr_qty": "2", "ord_tm": "041500"},
            ],
        },
    )

    service = KiwoomTransactionService(gateway=gateway)
    result = await service.sync_transactions(db_session, days=3)

    assert result["status"] == "success"
    assert result["failed_accounts"] == [{"account_name": SINGLE_ACCOUNT, "error": "인증 토큰 오류 발생"}]
    assert gateway.ledger_calls == [(start_str, today_str, US_TOKEN)]
    assert result["success_count"] == 1
    saved = db_session.query(Transaction).filter(Transaction.external_id == "ORD_US_OK").one()
    assert saved.type == "SELL"
    assert saved.total_amount == 421.0
    assert saved.memo == "키움 자동저장 (해외체결 소급)"


@pytest.mark.asyncio
async def test_sync_transactions_skips_unconfigured_accounts(db_session: Session, setup_test_data: dict):
    """accounts_config에 미등록된 활성 계좌는 오류 보고 없이 스킵되고 토큰을 요청하지 않는지 검증합니다."""
    unconfigured = Account(
        user_id=setup_test_data["user"].id,
        name="6106-8763",
        provider="키움증권",
        alias="달러지갑",
        account_type="BROKERAGE",
        is_active=True,
    )
    db_session.add(unconfigured)
    db_session.commit()

    gateway = FakeKiwoomGateway(accounts_config=_MULTI_ACCOUNTS_CONFIG)

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert "6106-8763" not in [f["account_name"] for f in result["failed_accounts"]]
    assert "6106-8763" not in gateway.token_calls
    assert gateway.token_calls == [SINGLE_ACCOUNT, US_ACCOUNT]


@pytest.mark.asyncio
async def test_sync_transactions_throttles_consecutive_requests_for_multi_days(db_session: Session, setup_test_data: dict):
    """다일 동기화(days=10) 시 연속 API 호출 및 계좌 전환 사이에 스로틀링이 수행되는지 검증합니다."""
    gateway = FakeKiwoomGateway(accounts_config=_MULTI_ACCOUNTS_CONFIG)

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=10)

    assert result["status"] == "success"
    # 계좌1(원장1 + 해외10 -> 10회) + 계좌전환(1회) + 계좌2(원장1 + 해외10 -> 10회) = 총 21회
    assert gateway.throttle_count == 21


@pytest.mark.asyncio
async def test_sync_transactions_multi_page_ledger_results_and_idempotency(db_session: Session, setup_test_data: dict):
    """게이트웨이가 연속조회로 병합 반환한 다중 원장 항목 전체를 누락 없이 적재하고 재동기화 멱등성을 보장하는지 검증합니다."""
    today_str = datetime.date.today().strftime("%Y%m%d")
    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": today_str, "trde_no": f"{idx:09d}", "rmrk_nm": "배당금", "stk_cd": "001230", "stk_nm": "맥쿼리인프라", "trde_amt": str(idx * 1000), "trde_qty_jwa_cnt": "0"}
            for idx in (1, 2, 3)
        ],
    )

    service = KiwoomTransactionService(gateway=gateway)
    first = await service.sync_transactions(db_session, days=7)

    assert first["status"] == "success"
    assert first["success_count"] == 3
    assert [tx["total_amount"] for tx in first["synced_transactions"]] == [1000.0, 2000.0, 3000.0]

    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    saved_ext_ids = [
        tx.external_id
        for tx in db_session.query(Transaction).filter(Transaction.account_id == acc.id).order_by(Transaction.external_id.asc()).all()
    ]
    assert saved_ext_ids == [f"{today_str}_000000001", f"{today_str}_000000002", f"{today_str}_000000003"]

    second = await service.sync_transactions(db_session, days=7)
    assert second["success_count"] == 0


# ---------------------------------------------------------------------------
# 2. 당일/해외 체결 정규화, traded_at 포맷, 수동 매칭, 분할 체결
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sync_with_a_prefix_ticker(db_session: Session, setup_test_data: dict):
    """국내 종목코드 'A' 접두사(A005930)가 DB 등록 자산(005930)으로 정규화 매칭되는지 검증합니다."""
    gateway = _make_single_gateway(
        domestic=[{"stk_cd": "A005930", "stk_nm": "삼성전자", "io_tp_nm": "매수", "cntr_qty": "5", "cntr_pric": "70000"}],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert result["success_count"] == 1
    assert result["pending_count"] == 0
    assert result["synced_transactions"][0]["asset_name"] == "삼성전자"


@pytest.mark.asyncio
async def test_sync_binding_manual_transaction(db_session: Session, setup_test_data: dict):
    """기존 수동 등록 거래(external_id=None)가 동일 키움 체결 수신 시 1:1 바인딩되는지 검증합니다."""
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    samsung = setup_test_data["assets"]["005930"]
    manual_tx = Transaction(
        account_id=acc.id,
        asset_id=samsung.id,
        transaction_date=datetime.date.today(),
        type="BUY",
        quantity=10.0,
        price=70000.0,
        total_amount=700000.0,
        currency="KRW",
        source="MANUAL",
        external_id=None,
        memo="수동 입력 거래",
    )
    db_session.add(manual_tx)
    db_session.commit()

    gateway = _make_single_gateway(
        domestic=[{"ord_no": "ORD_001", "stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "매수", "cntr_qty": "10", "cntr_pric": "70000"}],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert result["synced_transactions"][0]["is_manual_matched"] is True
    db_session.refresh(manual_tx)
    assert manual_tx.source == "AUTO_KIWOOM"
    assert manual_tx.external_id == "ORD_001"


@pytest.mark.asyncio
async def test_sync_split_executions(db_session: Session, setup_test_data: dict):
    """동일 일자/종목/수량/단가의 서로 다른 체결번호 2건이 분할 매수로 각각 적재되는지 검증합니다."""
    gateway = FakeKiwoomGateway(
        domestic_by_token={
            tok: [
                {"ord_no": "SPLIT_001", "stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "매수", "cntr_qty": "10", "cntr_pric": "70000"},
                {"ord_no": "SPLIT_002", "stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "매수", "cntr_qty": "10", "cntr_pric": "70000"},
            ]
            for tok in (SINGLE_TOKEN, US_TOKEN)
        },
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert result["success_count"] == 4
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    ext_ids = {t.external_id for t in db_session.query(Transaction).filter(Transaction.account_id == acc.id).all()}
    assert ext_ids == {"SPLIT_001", "SPLIT_002"}


@pytest.mark.asyncio
async def test_sync_transactions_traded_at_field(db_session: Session, setup_test_data: dict):
    """동기화 결과의 traded_at 포맷(3/4/5/6자리 시각 패딩, 자정 더미, 시각 누락)을 공개 인터페이스에서 검증합니다."""
    today = datetime.date.today()
    today_num = today.strftime("%Y%m%d")
    today_iso = today.strftime("%Y-%m-%d")

    gateway = _make_single_gateway(
        domestic=[
            {"ord_no": "TM_6", "stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "+매수", "cntr_pric": 72000, "cntr_qty": 1, "cntr_tm": "143015"},
            {"ord_no": "TM_5", "stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "+매수", "cntr_pric": 72000, "cntr_qty": 1, "cntr_tm": "93000"},
            {"ord_no": "TM_4", "stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "+매수", "cntr_pric": 72000, "cntr_qty": 1, "cntr_tm": "1430"},
            {"ord_no": "TM_3", "stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "+매수", "cntr_pric": 72000, "cntr_qty": 1, "cntr_tm": "930"},
            {"ord_no": "TM_ZERO", "stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "+매수", "cntr_pric": 72000, "cntr_qty": 1, "cntr_tm": "000000"},
        ],
        overseas_by_date={
            today_num: [
                {"ord_no": "ORD_NVDA_TRADED_AT", "stk_cd": "NVDA", "frgn_stk_nm": "NVIDIA", "slby_tp": "2", "slby_tp_nm": "매수", "cntr_uv": "120.0", "cntr_qty": "3", "cntr_tm": "221500"},
            ],
        },
        ledger=[
            {"trde_dt": "20260719", "rmrk_nm": "배당금", "stk_cd": "001230", "stk_nm": "맥쿼리인프라", "trde_amt": 15000, "trde_qty_jwa_cnt": 0},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    samsung_times = [t["traded_at"] for t in result["synced_transactions"] if t["asset_name"] == "삼성전자"]
    assert samsung_times == [
        f"{today_iso} 14:30",
        f"{today_iso} 09:30",
        f"{today_iso} 14:30",
        f"{today_iso} 09:30",
        today_iso,
    ]
    macquarie_tx = next(t for t in result["synced_transactions"] if t["asset_name"] == "맥쿼리인프라")
    assert macquarie_tx["traded_at"] == "2026-07-19"
    nvda_tx = next(t for t in result["unregistered_assets"] if t["ticker"] == "NVDA")
    assert nvda_tx["traded_at"] == f"{today_iso} 22:15"


@pytest.mark.asyncio
async def test_sync_overseas_executions_days_1_includes_yesterday(db_session: Session, setup_test_data: dict):
    """days=1일 때 시차를 고려해 전일(T-1)과 당일(T) 해외 체결을 모두 조회하고 수량 0 이하 항목은 제외하는지 검증합니다."""
    today = datetime.date.today()
    yesterday = today - datetime.timedelta(days=1)
    today_str = today.strftime("%Y%m%d")
    yesterday_str = yesterday.strftime("%Y%m%d")

    gateway = _make_single_gateway(
        overseas_by_date={
            yesterday_str: [
                {"ord_no": "ORD_YESTERDAY_001", "stk_cd": "AAPL", "frgn_stk_nm": "Apple", "slby_tp": "2", "slby_tp_nm": "매수", "cntr_uv": "200.0", "cntr_qty": "10", "cntr_tm": "223716"},
                {"ord_no": "ORD_US_ZERO", "stk_cd": "AAPL", "frgn_stk_nm": "Apple", "slby_tp": "2", "cntr_uv": "200.0", "cntr_qty": "0"},
            ],
        },
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert gateway.overseas_calls == [(yesterday_str, SINGLE_TOKEN), (today_str, SINGLE_TOKEN)]
    assert gateway.throttle_count == 3

    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    txs = db_session.query(Transaction).filter(Transaction.account_id == acc.id).all()
    assert len(txs) == 1
    assert txs[0].external_id == "ORD_YESTERDAY_001"
    assert txs[0].transaction_date == yesterday
    assert txs[0].quantity == 10.0
    assert txs[0].price == 200.0
    assert txs[0].total_amount == 2000.0
    assert txs[0].currency == "USD"
    assert txs[0].memo == "키움 자동저장 (해외체결)"


@pytest.mark.asyncio
async def test_sync_retroactive_overseas_stock_ignored_from_ledger_only_us_api_saved(db_session: Session, setup_test_data: dict):
    """소급 원장의 해외주식(원화 0원)은 무시되고 미국 체결 API 정상 1건만 저장되는지 검증합니다."""
    voo = Asset(ticker="VOO", name="Vanguard S&P 500 ETF", major_category="주식", sub_category="코어(지수)", country="US")
    db_session.add(voo)
    db_session.commit()

    today_str = datetime.date.today().strftime("%Y%m%d")
    gateway = _make_single_gateway(
        account_name=US_ACCOUNT,
        ledger=[
            {"trde_dt": today_str, "trde_no": "000000100", "rmrk_nm": "장내매수", "stk_cd": "VOO", "stk_nm": "Vanguard S&P 500 ETF", "stex_nm": "미국", "trde_amt": "0", "fc_trde_amt": "9124.69", "trde_qty_jwa_cnt": "13"},
        ],
        overseas_by_date={
            today_str: [
                {"ord_no": "ORD_VOO_001", "stk_cd": "VOO", "frgn_stk_nm": "Vanguard S&P 500 ETF", "slby_tp": "2", "slby_tp_nm": "매수", "cntr_uv": "701.90", "cntr_qty": "13"},
            ],
        },
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    acc = setup_test_data["accounts"][US_ACCOUNT]
    voo_txs = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == voo.id).all()
    assert len(voo_txs) == 1
    saved = voo_txs[0]
    assert (saved.type, saved.quantity, saved.price, saved.currency, saved.external_id) == ("BUY", 13.0, 701.90, "USD", "ORD_VOO_001")
    assert abs(saved.total_amount - (13.0 * 701.90)) < 0.01
    assert db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.price == 0.0, Transaction.type.in_(["BUY", "SELL"])).count() == 0


@pytest.mark.asyncio
async def test_sync_retroactive_filters_foreign_or_zero_amount_variations(db_session: Session, setup_test_data: dict):
    """소급 원장 매매 중 외화금액>0, 원화금액<=0, 해외거래소, 비숫자 티커가 모두 필터링되는지 검증합니다."""
    today_str = datetime.date.today().strftime("%Y%m%d")
    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": today_str, "trde_no": "000000201", "rmrk_nm": "장내매수", "stk_cd": "AAPL", "stk_nm": "Apple", "stex_nm": "미국", "trde_amt": "0", "fc_trde_amt": "1500.00", "trde_qty_jwa_cnt": "10"},
            {"trde_dt": today_str, "trde_no": "000000202", "rmrk_nm": "장내매수", "stk_cd": "005930", "stk_nm": "삼성전자", "stex_nm": "KRX", "trde_amt": "0", "fc_trde_amt": "0", "trde_qty_jwa_cnt": "5"},
            {"trde_dt": today_str, "trde_no": "000000203", "rmrk_nm": "장내매수", "stk_cd": "TSLA", "stk_nm": "Tesla", "stex_nm": "나스닥", "trde_amt": "500000", "fc_trde_amt": "0", "trde_qty_jwa_cnt": "2"},
            {"trde_dt": today_str, "trde_no": "000000204", "rmrk_nm": "장내매수", "stk_cd": "005930", "stk_nm": "삼성전자", "stex_nm": "KRX", "trde_amt": "720000", "fc_trde_amt": "0", "trde_qty_jwa_cnt": "10"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    txs = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.type.in_(["BUY", "SELL"])).all()
    assert len(txs) == 1
    assert txs[0].asset_id == setup_test_data["assets"]["005930"].id
    assert (txs[0].quantity, txs[0].price, txs[0].total_amount, txs[0].currency, txs[0].external_id) == (10.0, 72000.0, 720000.0, "KRW", f"{today_str}_000000204")


# ---------------------------------------------------------------------------
# 3. 환전·정산, 허용 오차 매칭, 레거시 중복 방지
# ---------------------------------------------------------------------------

def _make_exchange_with_settlement_ledger() -> list[dict]:
    """가환전 및 환전정산입금 테스트용 원장 항목 2건을 반환합니다."""
    return [
        {"trde_dt": "20260804", "trde_no": "000000002", "rmrk_nm": "원화주문 외화매수", "trde_kind_nm": "환전", "io_tp_nm": "외화매수", "crnc_cd": "USD", "trde_amt": "000000005892502", "fc_trde_amt": "3997.41", "trde_unit": "1,474.08", "proc_tm": "08:19:53"},
        {"trde_dt": "20260804", "trde_no": "000000003", "rmrk_nm": "환전정산입금", "trde_kind_nm": "입출금", "io_tp_nm": "입금", "crnc_cd": "KRW", "trde_amt": "000000000161216", "fc_trde_amt": "0.00", "proc_tm": "16:24:02"},
    ]


@pytest.mark.asyncio
async def test_sync_exchange_transaction_with_settlement(db_session: Session, setup_test_data: dict):
    """원화주문 외화매수(가환전) 및 환전정산입금 차액이 합산되어 환전 거래로 저장되는지 검증합니다."""
    gateway = _make_single_gateway(ledger=_make_exchange_with_settlement_ledger())

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    assert result["success_count"] == 1
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    tx = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.type == "EXCHANGE").one()
    assert tx.asset_id == setup_test_data["assets"]["KRW"].id
    assert tx.target_asset_id == setup_test_data["assets"]["USD"].id
    assert abs(tx.total_amount - 5731286.0) < 1.0
    assert tx.quantity == 3997.41
    assert abs(tx.price - 1433.75) < 0.01
    assert abs(tx.exchange_rate - 1433.75) < 0.01
    assert (tx.currency, tx.source, tx.external_id) == ("KRW", "AUTO_KIWOOM", "20260804_000000002")


@pytest.mark.asyncio
async def test_sync_exchange_transaction_manual_match(db_session: Session, setup_test_data: dict):
    """허용 오차(total_amount_tol=10.0) 내 수동 환전 거래(MANUAL, external_id=None)가 1:1 바인딩되고 중복 생성되지 않는지 검증합니다."""
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    manual_settlement_fx = Transaction(
        account_id=acc.id,
        asset_id=setup_test_data["assets"]["KRW"].id,
        target_asset_id=setup_test_data["assets"]["USD"].id,
        transaction_date=datetime.date(2026, 8, 4),
        type="EXCHANGE",
        quantity=3997.41,
        price=1433.75,
        total_amount=5731286.5875,
        currency="KRW",
        exchange_rate=1433.75,
        memo="수동 등록 환전(정산)",
        source="MANUAL",
        external_id=None,
    )
    # 5원 차이(140000 vs 140005): 허용 오차(10원 미만) 내 바인딩 검증
    manual_tol_fx = Transaction(
        account_id=acc.id,
        asset_id=setup_test_data["assets"]["KRW"].id,
        target_asset_id=setup_test_data["assets"]["USD"].id,
        transaction_date=datetime.date(2026, 8, 5),
        type="EXCHANGE",
        quantity=100.0,
        price=1400.0,
        total_amount=140000.0,
        currency="KRW",
        exchange_rate=1400.0,
        memo="수동 등록 환전(허용오차)",
        source="MANUAL",
        external_id=None,
    )
    db_session.add_all([manual_settlement_fx, manual_tol_fx])
    db_session.commit()

    gateway = _make_single_gateway(
        ledger=_make_exchange_with_settlement_ledger() + [
            {"trde_dt": "20260805", "seq": "FX001", "trde_kind_nm": "환전", "rmrk_nm": "외화매수환전", "trde_amt": "140005", "fc_trde_amt": "100.0", "trde_unit": "1400.05"},
        ],
    )
    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    assert result["success_count"] == 2
    assert all(item["is_manual_matched"] for item in result["synced_transactions"])
    db_session.refresh(manual_settlement_fx)
    db_session.refresh(manual_tol_fx)
    assert (manual_settlement_fx.source, manual_settlement_fx.external_id) == ("AUTO_KIWOOM", "20260804_000000002")
    assert (manual_tol_fx.source, manual_tol_fx.external_id) == ("AUTO_KIWOOM", "20260805_FX001")
    assert db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.type == "EXCHANGE").count() == 2


@pytest.mark.asyncio
async def test_sync_exchange_transaction_sell_usd(db_session: Session, setup_test_data: dict):
    """달러 매도 환전(USD -> KRW) 동기화를 검증합니다."""
    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20260810", "trde_no": "000000010", "rmrk_nm": "외화매도환전", "trde_kind_nm": "환전", "io_tp_nm": "외화매도", "crnc_cd": "USD", "trde_amt": "000000001400000", "fc_trde_amt": "1000.00", "trde_unit": "1,400.00", "proc_tm": "10:30:00"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    tx = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.type == "EXCHANGE").one()
    assert tx.asset_id == setup_test_data["assets"]["USD"].id
    assert tx.target_asset_id == setup_test_data["assets"]["KRW"].id
    assert (tx.total_amount, tx.quantity, tx.price, tx.exchange_rate, tx.currency, tx.external_id) == (1000.0, 1400000.0, 1400.0, 1400.0, "USD", "20260810_000000010")


@pytest.mark.asyncio
async def test_sync_exchange_transactions_different_dates_same_trde_no(db_session: Session, setup_test_data: dict):
    """서로 다른 거래일자의 동일 trde_no 환전 거래가 모두 분리 적재되는지 검증합니다."""
    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20260825", "trde_no": "000000002", "rmrk_nm": "원화주문 외화매수", "trde_kind_nm": "환전", "io_tp_nm": "외화매수", "crnc_cd": "USD", "trde_amt": "1400000", "fc_trde_amt": "1000.00", "trde_unit": "1400.00"},
            {"trde_dt": "20260910", "trde_no": "000000002", "rmrk_nm": "원화주문 외화매수", "trde_kind_nm": "환전", "io_tp_nm": "외화매수", "crnc_cd": "USD", "trde_amt": "1350000", "fc_trde_amt": "1000.00", "trde_unit": "1350.00"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    exchanges = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.type == "EXCHANGE").order_by(Transaction.transaction_date.asc()).all()
    assert [(tx.transaction_date, tx.external_id, tx.total_amount) for tx in exchanges] == [
        (datetime.date(2026, 8, 25), "20260825_000000002", 1400000.0),
        (datetime.date(2026, 9, 10), "20260910_000000002", 1350000.0),
    ]


@pytest.mark.asyncio
async def test_sync_exchange_legacy_external_id_backward_compatibility(db_session: Session, setup_test_data: dict):
    """레거시 external_id 환전 거래가 신규 포맷 재동기화 시 중복으로 스킵되는지 검증합니다."""
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    db_session.add(Transaction(
        account_id=acc.id,
        asset_id=setup_test_data["assets"]["KRW"].id,
        target_asset_id=setup_test_data["assets"]["USD"].id,
        transaction_date=datetime.date(2026, 8, 25),
        type="EXCHANGE",
        quantity=1000.0,
        price=1400.0,
        total_amount=1400000.0,
        currency="KRW",
        exchange_rate=1400.0,
        memo="키움 자동저장 (환전)",
        source="AUTO_KIWOOM",
        external_id="000000002",
    ))
    db_session.commit()

    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20260825", "trde_no": "000000002", "rmrk_nm": "원화주문 외화매수", "trde_kind_nm": "환전", "io_tp_nm": "외화매수", "crnc_cd": "USD", "trde_amt": "1400000", "fc_trde_amt": "1000.00", "trde_unit": "1400.00"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    exchanges = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.type == "EXCHANGE").all()
    assert len(exchanges) == 1
    assert exchanges[0].external_id == "000000002"


@pytest.mark.asyncio
async def test_sync_legacy_null_external_id_dedup_for_normal_and_exchange(db_session: Session, setup_test_data: dict):
    """단일 4단계 파이프라인에서 external_id가 없는 기존 일반/환전 거래와 신규 무식별 거래의 중복 방지를 검증합니다."""
    today = datetime.date.today()
    today_str = today.strftime("%Y%m%d")
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]

    db_session.add_all([
        Transaction(account_id=acc.id, asset_id=setup_test_data["assets"]["005930"].id, transaction_date=today, type="SELL", quantity=1.0, price=71000.0, total_amount=71000.0, currency="KRW", source="AUTO_KIWOOM", external_id=None),
        Transaction(account_id=acc.id, asset_id=setup_test_data["assets"]["USD"].id, target_asset_id=setup_test_data["assets"]["KRW"].id, transaction_date=today, type="EXCHANGE", quantity=70000.0, price=1400.0, total_amount=50.0, currency="USD", source="AUTO_KIWOOM", external_id=None),
    ])
    db_session.commit()

    gateway = _make_single_gateway(
        domestic=[{"stk_cd": "005930", "stk_nm": "삼성전자", "io_tp_nm": "-매도", "cntr_pric": "71000", "cntr_qty": "1"}],
        ledger=[{"trde_dt": today_str, "trde_kind_nm": "환전", "rmrk_nm": "외화매도환전", "io_tp_nm": "외화매도", "trde_amt": "70000", "fc_trde_amt": "50.0", "trde_unit": "1400.0"}],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert result["success_count"] == 0
    assert db_session.query(Transaction).filter(Transaction.account_id == acc.id).count() == 2


# ---------------------------------------------------------------------------
# 4. 해외/국내 배당, ETF 분배금, 원천징수세 분리 및 과거 소급 보호 가드
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sync_overseas_dividend_and_tax(db_session: Session, setup_test_data: dict):
    """해외 배당금(fc_exct_amt)과 별도 해외배당세출금(TAX) 동기화를 검증합니다."""
    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20260807", "trde_no": "000000004", "rmrk_nm": "배당금(외화)입금", "stk_cd": "AAPL", "stk_nm": "Apple", "crnc_cd": "USD", "fc_trde_amt": "80.63", "fc_exct_amt": "80.63", "trde_amt": "0"},
            {"trde_dt": "20260807", "trde_no": "000000005", "rmrk_nm": "해외배당세출금", "stk_cd": "AAPL", "stk_nm": "Apple", "crnc_cd": "KRW", "fc_trde_amt": "0.00", "trde_amt": "17610"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    apple = setup_test_data["assets"]["AAPL"]
    saved = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == apple.id).order_by(Transaction.external_id.asc()).all()
    assert [(tx.type, tx.total_amount, tx.price, tx.quantity, tx.currency, tx.external_id) for tx in saved] == [
        ("INTEREST", 80.63, 0.0, 0.0, "USD", "20260807_000000004"),
        ("TAX", 17610.0, 0.0, 0.0, "KRW", "20260807_000000005"),
    ]


@pytest.mark.asyncio
async def test_sync_dividend_different_dates_and_legacy_compatibility(db_session: Session, setup_test_data: dict):
    """배당금의 서로 다른 일자 동일 trde_no 적재와 레거시 external_id 하위 호환성을 검증합니다."""
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    apple = setup_test_data["assets"]["AAPL"]
    db_session.add(Transaction(
        account_id=acc.id, asset_id=apple.id, transaction_date=datetime.date(2026, 8, 1),
        type="INTEREST", quantity=0.0, price=0.0, total_amount=50.0, currency="USD",
        memo="키움 자동저장 (배당금)", source="AUTO_KIWOOM", external_id="000000001",
    ))
    db_session.commit()

    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20260801", "trde_no": "000000001", "rmrk_nm": "배당금(외화)입금", "stk_cd": "AAPL", "stk_nm": "Apple", "crnc_cd": "USD", "fc_trde_amt": "50.0", "fc_exct_amt": "50.0", "trde_amt": "0"},
            {"trde_dt": "20260901", "trde_no": "000000001", "rmrk_nm": "배당금(외화)입금", "stk_cd": "AAPL", "stk_nm": "Apple", "crnc_cd": "USD", "fc_trde_amt": "60.0", "fc_exct_amt": "60.0", "trde_amt": "0"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=40)

    assert result["status"] == "success"
    divs = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == apple.id, Transaction.type == "INTEREST").order_by(Transaction.transaction_date.asc()).all()
    assert [(tx.transaction_date, tx.external_id, tx.total_amount) for tx in divs] == [
        (datetime.date(2026, 8, 1), "000000001", 50.0),
        (datetime.date(2026, 9, 1), "20260901_000000001", 60.0),
    ]


@pytest.mark.asyncio
async def test_sync_domestic_etf_distribution_realtime_and_idempotency(db_session: Session, setup_test_data: dict):
    """당일 동기화 시 국내 ETF 수익분배금입금이 INTEREST로 적재되고 proc_tm/메모/멱등성이 보장되는지 검증합니다."""
    etf = _seed_tiger_usd_bond_etf(db_session)
    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20261202", "trde_no": "000000007", "rmrk_nm": "수익분배금입금", "stk_cd": "A329750", "stk_nm": "TIGER 미국달러단기채권액티브", "crnc_cd": "KRW", "trde_amt": "425200", "fc_trde_amt": "0.00", "incm_resi_tax": "0", "trde_tm": "   ", "cntr_tm": "00:00:00", "proc_tm": "11:50:26"},
            {"trde_dt": "20261202", "trde_no": "000000008", "rmrk_nm": "배당금입금", "stk_cd": "001230", "stk_nm": "맥쿼리인프라", "crnc_cd": "KRW", "trde_amt": "15000", "fc_trde_amt": "0.00", "proc_tm": "09:15:42"},
        ],
    )

    service = KiwoomTransactionService(gateway=gateway)
    first = await service.sync_transactions(db_session, days=1)

    assert first["status"] == "success"
    assert first["success_count"] == 2
    assert [(t["type"], t["total_amount"], t["traded_at"]) for t in first["synced_transactions"]] == [
        ("INTEREST", 425200.0, "2026-12-02 11:50"),
        ("INTEREST", 15000.0, "2026-12-02 09:15"),
    ]

    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    tx = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == etf.id).one()
    assert (tx.type, tx.quantity, tx.price, tx.total_amount, tx.currency, tx.external_id, tx.memo, tx.source) == (
        "INTEREST", 0.0, 0.0, 425200.0, "KRW", "20261202_000000007", "키움 자동저장 (분배금)", "AUTO_KIWOOM"
    )
    div_tx = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == setup_test_data["assets"]["001230"].id).one()
    assert (div_tx.external_id, div_tx.memo) == ("20261202_000000008", "키움 자동저장 (배당금)")

    second = await service.sync_transactions(db_session, days=1)
    assert second["success_count"] == 0


@pytest.mark.asyncio
async def test_sync_domestic_etf_distribution_retroactive_and_exclusions(db_session: Session, setup_test_data: dict):
    """소급 분배금 메모/시각 우선순위(trde_tm > cntr_tm > proc_tm), 환전·정산 제외, 재동기화 멱등성을 검증합니다."""
    _seed_tiger_usd_bond_etf(db_session)
    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20261202", "trde_no": "000000007", "rmrk_nm": "수익분배금입금", "stk_cd": "A329750", "stk_nm": "TIGER 미국달러단기채권액티브", "crnc_cd": "KRW", "trde_amt": "425200", "fc_trde_amt": "0.00", "incm_resi_tax": "0", "proc_tm": "11:50:26"},
            {"trde_dt": "20261202", "trde_no": "000000008", "rmrk_nm": "분배금환전", "stk_cd": "A329750", "stk_nm": "TIGER 미국달러단기채권액티브", "crnc_cd": "KRW", "trde_amt": "10000", "fc_trde_amt": "0.00"},
            {"trde_dt": "20261202", "trde_no": "000000009", "rmrk_nm": "분배금정산입금", "stk_cd": "A329750", "stk_nm": "TIGER 미국달러단기채권액티브", "crnc_cd": "KRW", "trde_amt": "20000", "fc_trde_amt": "0.00"},
            {"trde_dt": "20261202", "trde_no": "000000010", "rmrk_nm": "배당금입금", "stk_cd": "001230", "stk_nm": "맥쿼리인프라", "crnc_cd": "KRW", "trde_amt": "15000", "trde_tm": "09:10:00", "cntr_tm": "10:20:00", "proc_tm": "11:30:00"},
            {"trde_dt": "20261202", "trde_no": "000000011", "rmrk_nm": "배당금입금", "stk_cd": "001230", "stk_nm": "맥쿼리인프라", "crnc_cd": "KRW", "trde_amt": "16000", "cntr_tm": "10:20:00", "proc_tm": "11:30:00"},
            {"trde_dt": "20261202", "trde_no": "000000012", "rmrk_nm": "배당금입금", "stk_cd": "001230", "stk_nm": "맥쿼리인프라", "crnc_cd": "KRW", "trde_amt": "17000"},
        ],
    )

    service = KiwoomTransactionService(gateway=gateway)
    first = await service.sync_transactions(db_session, days=7)

    assert first["status"] == "success"
    assert first["success_count"] == 4
    assert [t["traded_at"] for t in first["synced_transactions"]] == [
        "2026-12-02 11:50", "2026-12-02 09:10", "2026-12-02 10:20", "2026-12-02",
    ]
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    saved = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.type == "INTEREST").order_by(Transaction.external_id.asc()).all()
    assert [(tx.external_id, tx.total_amount, tx.memo) for tx in saved] == [
        ("20261202_000000007", 425200.0, "키움 자동저장 (소급 분배금)"),
        ("20261202_000000010", 15000.0, "키움 자동저장 (소급 배당금)"),
        ("20261202_000000011", 16000.0, "키움 자동저장 (소급 배당금)"),
        ("20261202_000000012", 17000.0, "키움 자동저장 (소급 배당금)"),
    ]

    second = await service.sync_transactions(db_session, days=7)
    assert second["success_count"] == 0


@pytest.mark.asyncio
async def test_sync_domestic_dividend_withholding_tax_split_and_idempotency(db_session: Session, setup_test_data: dict):
    """국내 배당·분배금의 원천징수세(incm_resi_tax > 0) 분리 적재, 세금 0원 미생성 및 재동기화 멱등성을 검증합니다."""
    etf = _seed_tiger_usd_bond_etf(db_session)
    samsung = setup_test_data["assets"]["005930"]
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]

    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20261127", "trde_no": "000000001", "rmrk_nm": "배당금입금", "stk_cd": "005930", "stk_nm": "삼성전자", "crnc_cd": "KRW", "trde_amt": "543200", "fc_trde_amt": "0.00", "incm_resi_tax": "83600", "proc_tm": "09:10:00"},
            {"trde_dt": "20261202", "trde_no": "000000007", "rmrk_nm": "수익분배금입금", "stk_cd": "A329750", "stk_nm": "TIGER 미국달러단기채권액티브", "crnc_cd": "KRW", "trde_amt": "425200", "fc_trde_amt": "0.00", "incm_resi_tax": "0", "proc_tm": "11:50:26"},
            {"trde_dt": "20261203", "trde_no": "000000009", "rmrk_nm": "수익분배금입금", "stk_cd": "A329750", "stk_nm": "TIGER 미국달러단기채권액티브", "crnc_cd": "KRW", "trde_amt": "100000", "fc_trde_amt": "0.00", "incm_resi_tax": "10000", "proc_tm": "14:20:00"},
        ],
    )

    service = KiwoomTransactionService(gateway=gateway)
    first = await service.sync_transactions(db_session, days=7)

    assert first["status"] == "success"
    assert first["success_count"] == 5

    samsung_txs = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == samsung.id).order_by(Transaction.external_id.asc()).all()
    assert [(tx.type, tx.external_id, tx.total_amount, tx.currency, tx.memo) for tx in samsung_txs] == [
        ("INTEREST", "20261127_000000001", 543200.0, "KRW", "키움 자동저장 (소급 배당금)"),
        ("TAX", "20261127_000000001_TAX", 83600.0, "KRW", "키움 자동저장 (배당세)"),
    ]
    etf_txs = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == etf.id).order_by(Transaction.external_id.asc()).all()
    assert [(tx.type, tx.external_id, tx.total_amount, tx.currency, tx.memo) for tx in etf_txs] == [
        ("INTEREST", "20261202_000000007", 425200.0, "KRW", "키움 자동저장 (소급 분배금)"),
        ("INTEREST", "20261203_000000009", 100000.0, "KRW", "키움 자동저장 (소급 분배금)"),
        ("TAX", "20261203_000000009_TAX", 10000.0, "KRW", "키움 자동저장 (배당세)"),
    ]

    second = await service.sync_transactions(db_session, days=7)
    assert second["success_count"] == 0
    assert db_session.query(Transaction).filter(Transaction.account_id == acc.id).count() == 5


@pytest.mark.asyncio
async def test_sync_domestic_dividend_withholding_tax_guard_for_existing_parent(db_session: Session, setup_test_data: dict):
    """신규/레거시 external_id로 이미 존재하는 과거 국내 배당 소급 시 파생 TAX가 스킵되고 신규 분배금만 적재되는지 검증합니다."""
    etf = _seed_tiger_usd_bond_etf(db_session)
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    db_session.add_all([
        Transaction(account_id=acc.id, asset_id=setup_test_data["assets"]["005930"].id, transaction_date=datetime.date(2026, 11, 27), type="INTEREST", quantity=0.0, price=0.0, total_amount=543200.0, currency="KRW", source="AUTO_KIWOOM", external_id="20261127_000000001", memo="키움 자동저장 (배당금)"),
        Transaction(account_id=acc.id, asset_id=setup_test_data["assets"]["001230"].id, transaction_date=datetime.date(2026, 11, 28), type="INTEREST", quantity=0.0, price=0.0, total_amount=15000.0, currency="KRW", source="AUTO_KIWOOM", external_id="000000005", memo="키움 자동저장 (배당금)"),
    ])
    db_session.commit()

    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20261127", "trde_no": "000000001", "rmrk_nm": "배당금입금", "stk_cd": "005930", "stk_nm": "삼성전자", "crnc_cd": "KRW", "trde_amt": "543200", "fc_trde_amt": "0.00", "incm_resi_tax": "83600", "proc_tm": "09:10:00"},
            {"trde_dt": "20261128", "trde_no": "000000005", "rmrk_nm": "배당금입금", "stk_cd": "001230", "stk_nm": "맥쿼리인프라", "crnc_cd": "KRW", "trde_amt": "15000", "fc_trde_amt": "0.00", "incm_resi_tax": "2310", "proc_tm": "10:05:00"},
            {"trde_dt": "20261202", "trde_no": "000000007", "rmrk_nm": "수익분배금입금", "stk_cd": "A329750", "stk_nm": "TIGER 미국달러단기채권액티브", "crnc_cd": "KRW", "trde_amt": "425200", "fc_trde_amt": "0.00", "incm_resi_tax": "0", "proc_tm": "11:50:26"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 1
    assert result["synced_transactions"][0]["asset_name"] == etf.name
    assert db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.type == "TAX").count() == 0
    assert db_session.query(Transaction).filter(Transaction.account_id == acc.id).count() == 3


@pytest.mark.asyncio
async def test_sync_overseas_dividend_ignores_incm_resi_tax_and_keeps_separate_tax_row(db_session: Session, setup_test_data: dict):
    """해외 배당(fc_exct_amt 또는 fc_trde_amt > 0)은 incm_resi_tax를 무시하고 별도 해외배당세출금 행만 저장하는지 검증합니다."""
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    apple = setup_test_data["assets"]["AAPL"]

    gateway = _make_single_gateway(
        ledger=[
            {"trde_dt": "20261201", "trde_no": "000000004", "rmrk_nm": "배당금(외화)입금", "stk_cd": "AAPL", "stk_nm": "Apple", "crnc_cd": "USD", "fc_trde_amt": "80.63", "fc_exct_amt": "80.63", "trde_amt": "0", "incm_resi_tax": "17610", "proc_tm": "08:30:00"},
            {"trde_dt": "20261201", "trde_no": "000000005", "rmrk_nm": "해외배당세출금", "stk_cd": "AAPL", "stk_nm": "Apple", "crnc_cd": "KRW", "fc_trde_amt": "0.00", "trde_amt": "17610", "proc_tm": "08:31:00"},
            {"trde_dt": "20261202", "trde_no": "000000006", "rmrk_nm": "배당금(외화)입금", "stk_cd": "AAPL", "stk_nm": "Apple", "crnc_cd": "USD", "fc_exct_amt": "0.00", "fc_trde_amt": "12.50", "trde_amt": "0", "incm_resi_tax": "2700", "proc_tm": "08:35:00"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    assert result["success_count"] == 3
    saved = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == apple.id).order_by(Transaction.external_id.asc()).all()
    assert [(tx.type, tx.external_id, tx.total_amount, tx.currency, tx.memo) for tx in saved] == [
        ("INTEREST", "20261201_000000004", 80.63, "USD", "키움 자동저장 (소급 배당금)"),
        ("TAX", "20261201_000000005", 17610.0, "KRW", "키움 자동저장 (해외배당세)"),
        ("INTEREST", "20261202_000000006", 12.50, "USD", "키움 자동저장 (소급 배당금)"),
    ]


# ---------------------------------------------------------------------------
# 5. 소급 국내 매매 교차 중복 제거 및 proc_tm 폴백 제외
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sync_retroactive_domestic_single_order_cross_source_dedup(db_session: Session, setup_test_data: dict):
    """당일 체결(ka10076)로 저장된 국내 단일 주문이 소급 원장 재수신 시 차단되고 원본이 보존되는지 검증합니다."""
    etfs = _seed_kodex_etfs(db_session)
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    db_session.add_all([
        Transaction(account_id=acc.id, asset_id=etfs["360750"].id, transaction_date=datetime.date(2026, 12, 17), type="BUY", quantity=106.0, price=20000.0, total_amount=2120000.0, currency="KRW", source="AUTO_KIWOOM", external_id="0198060", memo="키움 자동저장 (체결)"),
        Transaction(account_id=acc.id, asset_id=etfs["379810"].id, transaction_date=datetime.date(2026, 12, 17), type="BUY", quantity=95.0, price=21000.0, total_amount=1995000.0, currency="KRW", source="AUTO_KIWOOM", external_id="0198061", memo="키움 자동저장 (체결)"),
    ])
    db_session.commit()

    gateway = _make_single_gateway(
        ledger=[
            _make_ledger_domestic_trade("20261221", "20261217", "000000001", "A360750", "KODEX 미국S&P500", "장내매수", "106", "2120000"),
            _make_ledger_domestic_trade("20261221", "20261217", "000000002", "A379810", "KODEX 미국나스닥100TR", "장내매수", "95", "1995000"),
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 0
    saved = db_session.query(Transaction).filter(Transaction.account_id == acc.id).order_by(Transaction.external_id.asc()).all()
    assert [(tx.external_id, tx.memo, tx.quantity) for tx in saved] == [
        ("0198060", "키움 자동저장 (체결)", 106.0),
        ("0198061", "키움 자동저장 (체결)", 95.0),
    ]


@pytest.mark.asyncio
async def test_sync_retroactive_domestic_split_execution_cross_source_dedup(db_session: Session, setup_test_data: dict):
    """당일 체결 1행(65주)과 소급 호가 분할 3행(19+22+24주, 단가 반올림 오차 포함)이 교차 중복으로 차단되는지 검증합니다."""
    etfs = _seed_kodex_etfs(db_session)
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    db_session.add(Transaction(
        account_id=acc.id, asset_id=etfs["237350"].id, transaction_date=datetime.date(2026, 6, 22),
        type="BUY", quantity=65.0, price=15385.0, total_amount=1000025.0, currency="KRW",
        source="AUTO_KIWOOM", external_id="0123456", memo="키움 자동저장 (체결)",
    ))
    db_session.commit()

    gateway = _make_single_gateway(ledger=_make_split_kodex_kospi100_ledger_items())
    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 0
    saved = db_session.query(Transaction).filter(Transaction.account_id == acc.id).one()
    assert (saved.external_id, saved.memo, saved.quantity) == ("0123456", "키움 자동저장 (체결)", 65.0)


@pytest.mark.asyncio
async def test_sync_retroactive_domestic_partial_match_consumes_one_to_one_and_is_idempotent(db_session: Session, setup_test_data: dict):
    """부분 반영 시 기존 체결 풀을 1:1 소비해 스킵하고 미반영분만 적재하며 재동기화 시 완전 멱등한지 검증합니다."""
    etfs = _seed_kodex_etfs(db_session)
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    db_session.add(Transaction(
        account_id=acc.id, asset_id=etfs["360750"].id, transaction_date=datetime.date(2026, 12, 17),
        type="BUY", quantity=10.0, price=20000.0, total_amount=200000.0, currency="KRW",
        source="AUTO_KIWOOM", external_id="0100001", memo="키움 자동저장 (체결)",
    ))
    db_session.commit()

    gateway = _make_single_gateway(
        ledger=[
            _make_ledger_domestic_trade("20261221", "20261217", "000000001", "A360750", "KODEX 미국S&P500", "장내매수", "10", "200000"),
            _make_ledger_domestic_trade("20261221", "20261217", "000000002", "A360750", "KODEX 미국S&P500", "장내매수", "10", "200000"),
            _make_ledger_domestic_trade("20261221", "20261217", "000000003", "A360750", "KODEX 미국S&P500", "장내매수", "5", "100000"),
        ],
    )

    service = KiwoomTransactionService(gateway=gateway)
    first = await service.sync_transactions(db_session, days=30)
    assert first["success_count"] == 2
    assert [(tx["quantity"], tx["total_amount"]) for tx in first["synced_transactions"]] == [(10.0, 200000.0), (5.0, 100000.0)]

    saved = db_session.query(Transaction).filter(Transaction.account_id == acc.id).order_by(Transaction.external_id.asc()).all()
    assert [(tx.external_id, tx.quantity, tx.total_amount, tx.memo) for tx in saved] == [
        ("0100001", 10.0, 200000.0, "키움 자동저장 (체결)"),
        ("20261221_000000002", 10.0, 200000.0, "키움 자동저장 (소급 매매)"),
        ("20261221_000000003", 5.0, 100000.0, "키움 자동저장 (소급 매매)"),
    ]

    second = await service.sync_transactions(db_session, days=30)
    assert second["success_count"] == 0
    assert db_session.query(Transaction).filter(Transaction.account_id == acc.id).count() == 3


@pytest.mark.asyncio
async def test_sync_retroactive_domestic_legacy_null_external_id_cross_source_dedup(db_session: Session, setup_test_data: dict):
    """레거시 ka10076(external_id=None) 거래가 소급 원장 재수신 시 교차 중복으로 차단되고 원본이 보존되는지 검증합니다."""
    etfs = _seed_kodex_etfs(db_session)
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    db_session.add(Transaction(
        account_id=acc.id, asset_id=etfs["360750"].id, transaction_date=datetime.date(2026, 12, 17),
        type="BUY", quantity=106.0, price=20000.0, total_amount=2120000.0, currency="KRW",
        source="AUTO_KIWOOM", external_id=None, memo="키움 자동저장 (체결)",
    ))
    db_session.commit()

    gateway = _make_single_gateway(
        ledger=[_make_ledger_domestic_trade("20261221", "20261217", "000000001", "A360750", "KODEX 미국S&P500", "장내매수", "106", "2120000")],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["success_count"] == 0
    saved = db_session.query(Transaction).filter(Transaction.account_id == acc.id).one()
    assert (saved.external_id, saved.memo, saved.quantity) == (None, "키움 자동저장 (체결)", 106.0)


@pytest.mark.asyncio
async def test_sync_retroactive_domestic_split_execution_inserts_when_no_prior_exec_and_is_idempotent(db_session: Session, setup_test_data: dict):
    """기존 당일 체결이 없으면 소급 분할 체결 3행이 모두 적재되고 재동기화 시 완전 멱등한지 검증합니다."""
    etfs = _seed_kodex_etfs(db_session)
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    gateway = _make_single_gateway(ledger=_make_split_kodex_kospi100_ledger_items())

    service = KiwoomTransactionService(gateway=gateway)
    first = await service.sync_transactions(db_session, days=30)
    assert first["success_count"] == 3

    saved = db_session.query(Transaction).filter(Transaction.account_id == acc.id, Transaction.asset_id == etfs["237350"].id).order_by(Transaction.external_id.asc()).all()
    assert [(tx.external_id, tx.quantity, tx.total_amount) for tx in saved] == [
        ("20260624_000000011", 19.0, 292296.0),
        ("20260624_000000012", 22.0, 338470.0),
        ("20260624_000000013", 24.0, 369249.0),
    ]

    second = await service.sync_transactions(db_session, days=30)
    assert second["success_count"] == 0


@pytest.mark.asyncio
async def test_sync_retroactive_domestic_duplicate_ext_id_in_batch_still_blocked(db_session: Session, setup_test_data: dict):
    """동일 배치 내 중복된 원장 external_id가 기존 체결 건과 교차 중복일 때 모두 스킵되는지 검증합니다."""
    etfs = _seed_kodex_etfs(db_session)
    acc = setup_test_data["accounts"][SINGLE_ACCOUNT]
    db_session.add(Transaction(
        account_id=acc.id, asset_id=etfs["360750"].id, transaction_date=datetime.date(2026, 12, 17),
        type="BUY", quantity=106.0, price=20000.0, total_amount=2120000.0, currency="KRW",
        source="AUTO_KIWOOM", external_id="0198060", memo="키움 자동저장 (체결)",
    ))
    db_session.commit()

    dup_item = _make_ledger_domestic_trade("20261221", "20261217", "000000001", "A360750", "KODEX 미국S&P500", "장내매수", "106", "2120000")
    gateway = _make_single_gateway(ledger=[dup_item, dict(dup_item)])

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["success_count"] == 0
    assert db_session.query(Transaction).filter(Transaction.account_id == acc.id).count() == 1


@pytest.mark.asyncio
async def test_sync_retroactive_domestic_trade_excludes_proc_tm(db_session: Session, setup_test_data: dict):
    """소급 국내 매매에서 야간 정산 배치 시각(proc_tm, prcsr=DAILY)이 제외되고 날짜만 반환되는지 검증합니다."""
    _seed_kodex_etfs(db_session)
    gateway = _make_single_gateway(
        ledger=[
            _make_ledger_domestic_trade("20261221", "20261217", "000000001", "A360750", "KODEX 미국S&P500", "장내매수", "106", "2120000", proc_tm="01:57:03", prcsr="DAILY"),
            _make_ledger_domestic_trade("20261222", "20261218", "000000002", "A379810", "KODEX 미국나스닥100TR", "장내매도", "10", "210000", proc_tm="02:05:45", prcsr="DAILY"),
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["success_count"] == 2
    assert [(tx["asset_name"], tx["type"], tx["traded_at"]) for tx in result["synced_transactions"]] == [
        ("KODEX 미국S&P500", "BUY", "2026-12-17"),
        ("KODEX 미국나스닥100TR", "SELL", "2026-12-18"),
    ]


@pytest.mark.asyncio
async def test_sync_retroactive_domestic_trade_uses_trde_tm_or_cntr_tm(db_session: Session, setup_test_data: dict):
    """소급 국내 매매에서 trde_tm > cntr_tm 우선 적용, 모두 무효면 proc_tm 없이 날짜만 반환되는지 검증합니다."""
    _seed_kodex_etfs(db_session)
    gateway = _make_single_gateway(
        ledger=[
            _make_ledger_domestic_trade("20261221", "20261217", "000000001", "A360750", "KODEX 미국S&P500", "장내매수", "10", "200000", proc_tm="01:57:03", trde_tm="10:15:30", cntr_tm="14:20:00"),
            _make_ledger_domestic_trade("20261222", "20261218", "000000002", "A379810", "KODEX 미국나스닥100TR", "장내매수", "5", "105000", proc_tm="01:57:03", trde_tm="   ", cntr_tm="14:20:45"),
            _make_ledger_domestic_trade("20261223", "20261219", "000000003", "A237350", "KODEX 코스피100", "장내매수", "3", "46000", proc_tm="01:57:03", trde_tm="00:00:00", cntr_tm="000000"),
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["success_count"] == 3
    assert [(tx["asset_name"], tx["traded_at"]) for tx in result["synced_transactions"]] == [
        ("KODEX 미국S&P500", "2026-12-17 10:15"),
        ("KODEX 미국나스닥100TR", "2026-12-18 14:20"),
        ("KODEX 코스피100", "2026-12-19"),
    ]


@pytest.mark.asyncio
async def test_sync_retroactive_ledger_keeps_proc_tm_for_non_trade_entries(db_session: Session, setup_test_data: dict):
    """동일 소급 배치에서 국내 매매는 proc_tm을 제외하고 분배금·배당세·환전은 proc_tm을 유지하는지 검증합니다."""
    _seed_kodex_etfs(db_session)
    _seed_tiger_usd_bond_etf(db_session)
    gateway = _make_single_gateway(
        ledger=[
            _make_ledger_domestic_trade("20261221", "20261217", "000000001", "A360750", "KODEX 미국S&P500", "장내매수", "10", "200000", proc_tm="01:57:03", prcsr="DAILY"),
            {"trde_dt": "20261202", "trde_no": "000000007", "rmrk_nm": "수익분배금입금", "stk_cd": "A329750", "stk_nm": "TIGER 미국달러단기채권액티브", "crnc_cd": "KRW", "trde_amt": "425200", "fc_trde_amt": "0.00", "incm_resi_tax": "0", "proc_tm": "11:50:26"},
            {"trde_dt": "20261201", "trde_no": "000000005", "rmrk_nm": "해외배당세출금", "stk_cd": "AAPL", "stk_nm": "Apple", "crnc_cd": "KRW", "fc_trde_amt": "0.00", "trde_amt": "17610", "proc_tm": "08:31:00"},
            {"trde_dt": "20261203", "trde_no": "000000010", "rmrk_nm": "외화매도환전", "trde_kind_nm": "환전", "io_tp_nm": "외화매도", "crnc_cd": "USD", "trde_amt": "1400000", "fc_trde_amt": "1000.00", "trde_unit": "1,400.00", "proc_tm": "10:30:00"},
        ],
    )

    result = await KiwoomTransactionService(gateway=gateway).sync_transactions(db_session, days=30)

    assert result["success_count"] == 4
    assert [(tx["type"], tx["traded_at"]) for tx in result["synced_transactions"]] == [
        ("BUY", "2026-12-17"),
        ("INTEREST", "2026-12-02 11:50"),
        ("TAX", "2026-12-01 08:31"),
        ("EXCHANGE", "2026-12-03 10:30"),
    ]
