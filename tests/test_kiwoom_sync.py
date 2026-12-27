import datetime
import httpx
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.orm import Session
from src.backend.models import Account, Asset, Transaction, User
from src.backend.services.kiwoom_sync_service import (
    KIWOOM_API_REQUEST_DELAY_SEC,
    KiwoomTransactionService,
    _parse_traded_at,
)


@pytest.fixture(autouse=True)
def mock_sync_throttle_sleep():
    """동기화 테스트 중 스로틀링 대기로 인한 시간 지연을 방지하고 호출 횟수를 검증합니다."""
    with patch(
        "src.backend.services.kiwoom_sync_service.asyncio.sleep",
        new_callable=AsyncMock,
    ) as mock_sleep:
        yield mock_sleep


@pytest.fixture
def setup_test_data(db_session: Session):
    # 1. 테스트 유저 생성
    user = User(name="홍길동")
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    # 2. 키움증권 계좌 2개 생성
    account1 = Account(
        user_id=user.id,
        name="5526-9093",
        provider="키움증권",
        alias="주식",
        account_type="BROKERAGE"
    )
    account2 = Account(
        user_id=user.id,
        name="6066-7729",
        provider="키움증권",
        alias="미국주식",
        account_type="BROKERAGE"
    )
    db_session.add_all([account1, account2])
    
    # 3. 테스트용 등록 자산 생성
    krw_cash = Asset(
        ticker="KRW",
        name="원화예수금",
        major_category="현금",
        sub_category="원화예수금",
        country="KR"
    )
    usd_cash = Asset(
        ticker="USD",
        name="달러예수금",
        major_category="현금",
        sub_category="달러예수금",
        country="US"
    )
    samsung = Asset(
        ticker="005930",
        name="삼성전자",
        major_category="주식",
        sub_category="알파(성장)",
        country="KR"
    )
    apple = Asset(
        ticker="AAPL",
        name="Apple",
        major_category="주식",
        sub_category="코어(지수)",
        country="US"
    )
    macquarie = Asset(
        ticker="001230",
        name="맥쿼리인프라",
        major_category="주식",
        sub_category="알파(성장)",
        country="KR"
    )
    db_session.add_all([krw_cash, usd_cash, samsung, apple, macquarie])
    db_session.commit()
    
    return {
        "user": user,
        "accounts": {
            "5526-9093": account1,
            "6066-7729": account2
        },
        "assets": {
            "KRW": krw_cash,
            "USD": usd_cash,
            "005930": samsung,
            "AAPL": apple,
            "001230": macquarie
        }
    }

@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_transactions_multi_accounts(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """다중 계좌별 토큰 스위칭 조회 및 분리 적재 시나리오를 테스트합니다."""
    # Auth Manager Mock
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    
    # 계좌별 다른 토큰 반환 모의
    async def mock_get_token(account_name=None):
        if account_name == "5526-9093":
            return "token_5526"
        elif account_name == "6066-7729":
            return "token_6066"
        return "default_token"
    mock_auth.get_valid_token = mock_get_token

    # API Response Mocking (토큰 헤더에 따라 다르게 반환)
    # - token_5526: 국내체결(삼성전자 10주 매수), 배당금(맥쿼리 15000원 입금)
    # - token_6066: 미국체결(Apple 5주 매도, NVDA 3주 매수)
    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        auth_header = headers.get("authorization", "")
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        
        if auth_header == "Bearer token_5526":
            if api_id == "ka10076": # 국내 체결
                mock_response.json = lambda: {
                    "return_code": 0,
                    "cntr": [
                        {
                            "stk_cd": "005930",
                            "stk_nm": "삼성전자",
                            "io_tp_nm": "+매수",
                            "cntr_pric": 72000,
                            "cntr_qty": 10,
                            "ord_stt": "체결"
                        }
                    ]
                }
            elif api_id == "ust21510": # 미국 체결 없음
                mock_response.json = lambda: {"return_code": 0, "result_list": []}
            elif api_id == "kt00015": # 배당금
                mock_response.json = lambda: {
                    "return_code": 0,
                    "trst_ovrl_trde_prps_array": [
                        {
                            "trde_dt": "20260719",
                            "rmrk_nm": "배당금",
                            "stk_cd": "001230",
                            "stk_nm": "맥쿼리인프라",
                            "trde_amt": 15000,
                            "trde_qty_jwa_cnt": 0,
                            "exct_amt": 15000,
                            "cmsn": 0
                        }
                    ]
                }
        elif auth_header == "Bearer token_6066":
            if api_id == "ka10076": # 국내 체결 없음
                mock_response.json = lambda: {"return_code": 0, "cntr": []}
            elif api_id == "ust21510": # 미국 체결
                mock_response.json = lambda: {
                    "return_code": 0,
                    "result_list": [
                        {
                            "ord_no": "ORD_AAPL_001",
                            "stk_cd": "AAPL",
                            "frgn_stk_nm": "Apple",
                            "slby_tp": "1",
                            "slby_tp_nm": "매도",
                            "cntr_uv": "185.0",
                            "cntr_qty": "5",
                            "ord_stat": "체결완료"
                        },
                        {
                            "ord_no": "ORD_NVDA_001",
                            "stk_cd": "NVDA", # 미등록 자산
                            "frgn_stk_nm": "NVIDIA",
                            "slby_tp": "2",
                            "slby_tp_nm": "매수",
                            "cntr_uv": "120.0",
                            "cntr_qty": "3",
                            "ord_stat": "체결완료"
                        }
                    ]
                }
            elif api_id == "kt00015": # 배당 없음
                mock_response.json = lambda: {"return_code": 0, "trst_ovrl_trde_prps_array": []}
        else:
            mock_response.json = lambda: {"return_code": -1, "return_msg": "Unknown Token"}
            
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    
    # 동기화 시도 (두 계좌 모두 동기화가 순차적으로 구동되어야 함)
    result = await service.sync_transactions(db_session, days=1)
    
    assert result["status"] == "success"
    # 총 성공건수 = account1(삼성 매수 1 + 맥쿼리 배당 1) + account2(Apple 매도 1) = 3
    # 총 보류건수 = account2(NVDA 매수 1) = 1
    assert result["success_count"] == 3
    assert result["pending_count"] == 1
    
    # DB 저장 분리 검증
    acc1 = setup_test_data["accounts"]["5526-9093"]
    acc2 = setup_test_data["accounts"]["6066-7729"]
    
    txs_acc1 = db_session.query(Transaction).filter(Transaction.account_id == acc1.id).all()
    assert len(txs_acc1) == 2
    
    txs_acc2 = db_session.query(Transaction).filter(Transaction.account_id == acc2.id).all()
    assert len(txs_acc2) == 1
    assert txs_acc2[0].asset.ticker == "AAPL"

    # 중복 저장 방지 검증 (동일 데이터로 재호출 시 두 계좌 모두 추가 적재 건수가 0이어야 함)
    result_second = await service.sync_transactions(db_session, days=1)
    assert result_second["success_count"] == 0


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomTransactionService.sync_transactions")
async def test_sync_transactions_api_endpoint(mock_sync, client):
    """FastAPI 라우터 엔드포인트 호출을 검증합니다."""
    mock_sync.return_value = {
        "status": "success",
        "success_count": 2,
        "pending_count": 0,
        "synced_transactions": [],
        "unregistered_assets": []
    }
    
    response = client.post("/api/kiwoom/sync-transactions?days=7")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["success_count"] == 2
    mock_sync.assert_called_once()


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager.get_valid_token")
async def test_sync_transactions_account_failure_reporting(mock_get_token, setup_test_data, db_session: Session):
    """특정 계좌 동기화 중 예외 발생 시 failed_accounts 목록에 담겨 반환되는지 검증합니다."""
    # 토큰 발급 시 예외 발생시킴
    mock_get_token.side_effect = Exception("인증 토큰 오류 발생")

    service = KiwoomTransactionService()
    service.auth_manager.accounts_config = {
        "5526-9093": {"app_key": "k1", "secret_key": "s1"},
        "6066-7729": {"app_key": "k2", "secret_key": "s2"}
    }
    result = await service.sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert "failed_accounts" in result
    assert len(result["failed_accounts"]) == 2
    assert result["failed_accounts"][0]["account_name"] == "5526-9093"
    assert "인증 토큰 오류 발생" in result["failed_accounts"][0]["error"]


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
async def test_sync_transactions_skips_unconfigured_accounts(
    mock_auth_class, db_session: Session, setup_test_data
):
    """settings.toml에 등록되지 않은 활성 계좌(예: 6106-8763)는 에러 보고서에 포함되지 않고 스킵되는지 검증합니다."""
    # DB에 settings.toml 미등록 계좌(6106-8763) 추가 생성
    user = setup_test_data["user"]
    unconfigured_account = Account(
        user_id=user.id,
        name="6106-8763",
        provider="키움증권",
        alias="달러지갑",
        account_type="BROKERAGE",
        is_active=True
    )
    db_session.add(unconfigured_account)
    db_session.commit()

    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    # accounts_config에는 5526-9093, 6066-7729 만 포함 (6106-8763 누락)
    mock_auth.accounts_config = {
        "5526-9093": {"app_key": "k1", "secret_key": "s1"},
        "6066-7729": {"app_key": "k2", "secret_key": "s2"},
    }
    mock_auth.get_valid_token = AsyncMock(return_value="mock_token")

    service = KiwoomTransactionService()

    with patch.object(service, "_fetch_domestic_executions", new_callable=AsyncMock, return_value=[]), \
         patch.object(service, "_fetch_overseas_executions", new_callable=AsyncMock, return_value=[]), \
         patch.object(service, "_fetch_comprehensive_ledger", new_callable=AsyncMock, return_value=[]):
        result = await service.sync_transactions(db_session, days=1)

    # 6106-8763은 failed_accounts에 포함되지 않아야 함
    failed = result.get("failed_accounts", [])
    failed_account_names = [f["account_name"] for f in failed]
    assert "6106-8763" not in failed_account_names

    # get_valid_token은 5526-9093, 6066-7729 에 대해서만 호출되어야 함 (6106-8763 제외)
    called_accounts = [call.args[0] for call in mock_auth.get_valid_token.call_args_list]
    assert "6106-8763" not in called_accounts



@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_with_a_prefix_ticker(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """국내 주식 종목코드에 'A' 접두사(예: A005930)가 포함된 경우 DB의 등록 자산(005930)과 매칭되어 저장되는지 테스트합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="token_test")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "ka10076":
            mock_response.json = lambda: {
                "return_code": 0,
                "cntr": [
                    {
                        "stk_cd": "A005930",
                        "stk_nm": "삼성전자",
                        "io_tp_nm": "매수",
                        "cntr_qty": "5",
                        "cntr_pric": "70000"
                    }
                ]
            }
        elif api_id == "ust21510":
            mock_response.json = lambda: {"return_code": 0, "cntr": []}
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": []}

        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert result["success_count"] == 2
    assert result["pending_count"] == 0
    assert len(result["unregistered_assets"]) == 0
    assert result["synced_transactions"][0]["asset_name"] == "삼성전자"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_binding_manual_transaction(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """기존 수동 등록 거래(external_id=None)가 있을 때 키움 체결 데이터 수신 시 1:1 매칭(바인딩)되는지 테스트합니다."""
    import datetime

    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="token_test")

    acc1 = setup_test_data["accounts"]["5526-9093"]
    samsung = setup_test_data["assets"]["005930"]

    # 수동 거래 사전 생성
    manual_tx = Transaction(
        account_id=acc1.id,
        asset_id=samsung.id,
        transaction_date=datetime.date.today(),
        type="BUY",
        quantity=10.0,
        price=70000.0,
        total_amount=700000.0,
        currency="KRW",
        source="MANUAL",
        external_id=None,
        memo="수동 입력 거래"
    )
    db_session.add(manual_tx)
    db_session.commit()

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "ka10076":
            mock_response.json = lambda: {
                "return_code": 0,
                "cntr": [
                    {
                        "ord_no": "ORD_001",
                        "stk_cd": "005930",
                        "stk_nm": "삼성전자",
                        "io_tp_nm": "매수",
                        "cntr_qty": "10",
                        "cntr_pric": "70000"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": []}

        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    db_session.refresh(manual_tx)
    assert manual_tx.source == "AUTO_KIWOOM"
    assert manual_tx.external_id == "ORD_001"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_split_executions(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """동일 일자/종목/수량/단가로 2개의 다른 체결번호가 수신될 때 분할 매매가 누락 없이 각각 저장되는지 테스트합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="token_test")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "ka10076":
            mock_response.json = lambda: {
                "return_code": 0,
                "cntr": [
                    {
                        "ord_no": "SPLIT_001",
                        "stk_cd": "005930",
                        "stk_nm": "삼성전자",
                        "io_tp_nm": "매수",
                        "cntr_qty": "10",
                        "cntr_pric": "70000"
                    },
                    {
                        "ord_no": "SPLIT_002",
                        "stk_cd": "005930",
                        "stk_nm": "삼성전자",
                        "io_tp_nm": "매수",
                        "cntr_qty": "10",
                        "cntr_pric": "70000"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": []}

        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    # 계좌 2개 x 분할매수 2건 = 총 4건
    assert result["success_count"] == 4
    
    acc1 = setup_test_data["accounts"]["5526-9093"]
    txs = db_session.query(Transaction).filter(Transaction.account_id == acc1.id).all()
    assert len(txs) == 2
    ext_ids = {t.external_id for t in txs}
    assert ext_ids == {"SPLIT_001", "SPLIT_002"}




@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_transactions_traded_at_field(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """동기화 결과(synced_transactions 및 unregistered_assets)에 traded_at 필드가 날짜/시간 포맷으로 포함되는지 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="token_traded_at")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        
        if api_id == "ka10076": # 국내 체결 (시간 14:30:15 포함)
            mock_response.json = lambda: {
                "return_code": 0,
                "cntr": [
                    {
                        "stk_cd": "005930",
                        "stk_nm": "삼성전자",
                        "io_tp_nm": "+매수",
                        "cntr_pric": 72000,
                        "cntr_qty": 10,
                        "cntr_tm": "143015"
                    }
                ]
            }
        elif api_id == "ust21510": # 미국 체결 (미등록 종목, 시간 22:15:00 포함)
            json_data = kwargs.get("json", {})
            today_str_num = datetime.date.today().strftime("%Y%m%d")
            if json_data.get("ord_dt") == today_str_num:
                mock_response.json = lambda: {
                    "return_code": 0,
                    "result_list": [
                        {
                            "ord_no": "ORD_NVDA_TRADED_AT",
                            "stk_cd": "NVDA",
                            "frgn_stk_nm": "NVIDIA",
                            "slby_tp": "2",
                            "slby_tp_nm": "매수",
                            "cntr_uv": "120.0",
                            "cntr_qty": "3",
                            "cntr_tm": "221500"
                        }
                    ]
                }
            else:
                mock_response.json = lambda: {"return_code": 0, "result_list": []}
        elif api_id == "kt00015": # 배당금 (시간 없음)
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    {
                        "trde_dt": "20260719",
                        "rmrk_nm": "배당금",
                        "stk_cd": "001230",
                        "stk_nm": "맥쿼리인프라",
                        "trde_amt": 15000,
                        "trde_qty_jwa_cnt": 0
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    # synced_transactions 검증
    synced = result["synced_transactions"]
    assert len(synced) >= 2
    samsung_tx = next(t for t in synced if t["asset_name"] == "삼성전자")
    today_str = datetime.date.today().strftime("%Y-%m-%d")
    assert "traded_at" in samsung_tx
    assert samsung_tx["traded_at"] == f"{today_str} 14:30"

    macquarie_tx = next(t for t in synced if t["asset_name"] == "맥쿼리인프라")
    assert "traded_at" in macquarie_tx
    assert macquarie_tx["traded_at"] == "2026-07-19"

    # unregistered_assets 검증
    unregistered = result["unregistered_assets"]
    assert len(unregistered) >= 1
    nvda_tx = next(t for t in unregistered if t["ticker"] == "NVDA")
    assert "traded_at" in nvda_tx
    assert nvda_tx["traded_at"] == f"{today_str} 22:15"


def test_parse_traded_at_helper():
    """_parse_traded_at 헬퍼 함수의 3/4/5/6자리 시각 패딩, 날짜 포맷팅 및 예외 케이스 처리 단원 검증."""
    # 3자리 시각 ("930" -> 09:30)
    assert _parse_traded_at("20260803", "930") == "2026-08-03 09:30"
    # 4자리 시각 ("1430" -> 14:30)
    assert _parse_traded_at("20260803", "1430") == "2026-08-03 14:30"
    # 5자리 시각 ("93000" -> 09:30)
    assert _parse_traded_at("20260803", "93000") == "2026-08-03 09:30"
    # 6자리 시각 ("143015" -> 14:30)
    assert _parse_traded_at("20260803", "143015") == "2026-08-03 14:30"
    # 00시 00분 또는 시각 정보 없음
    assert _parse_traded_at("20260803", "000000") == "2026-08-03"
    assert _parse_traded_at("20260803", None) == "2026-08-03"
    # datetime 객체 전달
    dt = datetime.datetime(2026, 8, 3, 14, 30)
    assert _parse_traded_at(dt.date(), "143000") == "2026-08-03 14:30"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_overseas_dividend_and_tax(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """해외 배당금(정산금액 fc_exct_amt) 및 해외 배당세(TAX) 동기화 동작을 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015":
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    {
                        "trde_dt": "20260807",
                        "trde_no": "000000004",
                        "rmrk_nm": "배당금(외화)입금",
                        "stk_cd": "AAPL",
                        "stk_nm": "Apple",
                        "crnc_cd": "USD",
                        "fc_trde_amt": "80.63",
                        "fc_exct_amt": "80.63",
                        "trde_amt": "000000000000000",
                        "trde_qty_jwa_cnt": ""
                    },
                    {
                        "trde_dt": "20260807",
                        "trde_no": "000000005",
                        "rmrk_nm": "해외배당세출금",
                        "stk_cd": "AAPL",
                        "stk_nm": "Apple",
                        "crnc_cd": "KRW",
                        "fc_trde_amt": "0.00",
                        "trde_amt": "000000000017610",
                        "trde_qty_jwa_cnt": ""
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"

    apple_asset = setup_test_data["assets"]["AAPL"]
    account = setup_test_data["accounts"]["5526-9093"]

    # DB에 배당금(INTEREST) 및 배당세(TAX)가 정상 적재되었는지 검증
    interest_tx = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == apple_asset.id,
        Transaction.type == "INTEREST"
    ).first()
    assert interest_tx is not None
    assert interest_tx.total_amount == 80.63
    assert interest_tx.price == 0.0
    assert interest_tx.quantity == 0.0
    assert interest_tx.currency == "USD"
    assert interest_tx.external_id == "20260807_000000004"

    tax_tx = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == apple_asset.id,
        Transaction.type == "TAX"
    ).first()
    assert tax_tx is not None
    assert tax_tx.total_amount == 17610.0
    assert tax_tx.price == 0.0
    assert tax_tx.quantity == 0.0
    assert tax_tx.currency == "KRW"
    assert tax_tx.external_id == "20260807_000000005"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_exchange_transaction_with_settlement(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """원화주문 외화매수(가환전) 및 환전정산입금(차액 환급) 합산 환전 트랜잭션 동기화를 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015":
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    {
                        "trde_dt": "20260804",
                        "trde_no": "000000002",
                        "rmrk_nm": "원화주문 외화매수",
                        "trde_kind_nm": "환전",
                        "io_tp_nm": "외화매수",
                        "crnc_cd": "USD",
                        "trde_amt": "000000005892502",
                        "fc_trde_amt": "3997.41",
                        "trde_unit": "1,474.08",
                        "proc_tm": "08:19:53"
                    },
                    {
                        "trde_dt": "20260804",
                        "trde_no": "000000003",
                        "rmrk_nm": "환전정산입금",
                        "trde_kind_nm": "입출금",
                        "io_tp_nm": "입금",
                        "crnc_cd": "KRW",
                        "trde_amt": "000000000161216",
                        "fc_trde_amt": "0.00",
                        "proc_tm": "16:24:02"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    assert result["success_count"] >= 1

    krw_asset = setup_test_data["assets"]["KRW"]
    usd_asset = setup_test_data["assets"]["USD"]
    account = setup_test_data["accounts"]["5526-9093"]

    exchange_tx = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.type == "EXCHANGE",
        Transaction.transaction_date == datetime.date(2026, 8, 4)
    ).first()

    assert exchange_tx is not None
    assert exchange_tx.asset_id == krw_asset.id
    assert exchange_tx.target_asset_id == usd_asset.id
    # 5,892,502 - 161,216 = 5,731,286
    assert abs(exchange_tx.total_amount - 5731286.0) < 1.0
    assert exchange_tx.quantity == 3997.41
    # 환율 = 5,731,286 / 3,997.41 = 1433.75
    assert abs(exchange_tx.price - 1433.75) < 0.01
    assert abs(exchange_tx.exchange_rate - 1433.75) < 0.01
    assert exchange_tx.currency == "KRW"
    assert exchange_tx.source == "AUTO_KIWOOM"
    assert exchange_tx.external_id == "20260804_000000002"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_exchange_transaction_manual_match(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """기존 수동 입력된 환전 거래(MANUAL, external_id=None)와의 1:1 매칭 업데이트를 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    krw_asset = setup_test_data["assets"]["KRW"]
    usd_asset = setup_test_data["assets"]["USD"]
    account = setup_test_data["accounts"]["5526-9093"]

    # 수동 환전 거래 미리 등록
    manual_tx = Transaction(
        account_id=account.id,
        asset_id=krw_asset.id,
        target_asset_id=usd_asset.id,
        transaction_date=datetime.date(2026, 8, 4),
        type="EXCHANGE",
        quantity=3997.41,
        price=1433.75,
        total_amount=5731286.5875,
        currency="KRW",
        exchange_rate=1433.75,
        memo="수동 등록 환전",
        source="MANUAL",
        external_id=None
    )
    db_session.add(manual_tx)
    db_session.commit()
    db_session.refresh(manual_tx)

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015":
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    {
                        "trde_dt": "20260804",
                        "trde_no": "000000002",
                        "rmrk_nm": "원화주문 외화매수",
                        "trde_kind_nm": "환전",
                        "io_tp_nm": "외화매수",
                        "crnc_cd": "USD",
                        "trde_amt": "000000005892502",
                        "fc_trde_amt": "3997.41",
                        "trde_unit": "1,474.08",
                        "proc_tm": "08:19:53"
                    },
                    {
                        "trde_dt": "20260804",
                        "trde_no": "000000003",
                        "rmrk_nm": "환전정산입금",
                        "trde_kind_nm": "입출금",
                        "io_tp_nm": "입금",
                        "crnc_cd": "KRW",
                        "trde_amt": "000000000161216",
                        "fc_trde_amt": "0.00",
                        "proc_tm": "16:24:02"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"

    db_session.refresh(manual_tx)
    assert manual_tx.source == "AUTO_KIWOOM"
    assert manual_tx.external_id == "20260804_000000002"

    # 중복 생성 없이 총 EXCHANGE 트랜잭션은 1건이어야 함
    all_exchanges = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.type == "EXCHANGE"
    ).all()
    assert len(all_exchanges) == 1


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_exchange_transaction_sell_usd(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """달러 매도 환전(USD -> KRW) 동기화를 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015":
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    {
                        "trde_dt": "20260810",
                        "trde_no": "000000010",
                        "rmrk_nm": "외화매도환전",
                        "trde_kind_nm": "환전",
                        "io_tp_nm": "외화매도",
                        "crnc_cd": "USD",
                        "trde_amt": "000000001400000",
                        "fc_trde_amt": "1000.00",
                        "trde_unit": "1,400.00",
                        "proc_tm": "10:30:00"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"

    krw_asset = setup_test_data["assets"]["KRW"]
    usd_asset = setup_test_data["assets"]["USD"]
    account = setup_test_data["accounts"]["5526-9093"]

    exchange_tx = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.type == "EXCHANGE",
        Transaction.transaction_date == datetime.date(2026, 8, 10)
    ).first()

    assert exchange_tx is not None
    # USD -> KRW 매도 환전
    assert exchange_tx.asset_id == usd_asset.id
    assert exchange_tx.target_asset_id == krw_asset.id
    assert exchange_tx.total_amount == 1000.0
    assert exchange_tx.quantity == 1400000.0
    assert exchange_tx.price == 1400.0
    assert exchange_tx.exchange_rate == 1400.0
    assert exchange_tx.currency == "USD"
    assert exchange_tx.source == "AUTO_KIWOOM"
    assert exchange_tx.external_id == "20260810_000000010"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_overseas_executions_days_1_includes_yesterday(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """days=1(실시간 당일 동기화)일 때 해외 주식 체결 조회(ust21510)가 시차를 고려하여 어제(T-1)와 오늘(T) 2일치를 조회하고 적재하는지 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    today = datetime.date.today()
    yesterday = today - datetime.timedelta(days=1)
    today_str = today.strftime("%Y%m%d")
    yesterday_str = yesterday.strftime("%Y%m%d")

    called_ord_dts = []

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        json_data = kwargs.get("json", {})
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "ust21510":
            ord_dt = json_data.get("ord_dt")
            called_ord_dts.append(ord_dt)
            if ord_dt == yesterday_str:
                # 어제 밤 22:37에 체결된 Apple 10주 매수 건 반환
                mock_response.json = lambda: {
                    "return_code": 0,
                    "result_list": [
                        {
                            "ord_no": "ORD_YESTERDAY_001",
                            "stk_cd": "AAPL",
                            "frgn_stk_nm": "Apple",
                            "slby_tp": "2",
                            "slby_tp_nm": "매수",
                            "cntr_uv": "200.0",
                            "cntr_qty": "10",
                            "cntr_tm": "223716",
                            "ord_stat": "체결완료"
                        }
                    ]
                }
            elif ord_dt == today_str:
                # 오늘 체결 없음
                mock_response.json = lambda: {"return_code": 0, "result_list": []}
            else:
                mock_response.json = lambda: {"return_code": 0, "result_list": []}
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": [], "trst_ovrl_trde_prps_array": []}

        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    # days=1임에도 어제(yesterday_str)와 오늘(today_str) 모두 ust21510으로 조회되어야 함
    assert yesterday_str in called_ord_dts, f"어제 일자({yesterday_str})가 ust21510 조회에 포함되지 않았습니다. 호출된 목록: {called_ord_dts}"
    assert today_str in called_ord_dts, f"오늘 일자({today_str})가 ust21510 조회에 포함되지 않았습니다. 호출된 목록: {called_ord_dts}"

    # DB에 어제 체결된 Apple 매수건이 정상 적재되었는지 검증
    account = setup_test_data["accounts"]["5526-9093"]
    apple_asset = setup_test_data["assets"]["AAPL"]

    apple_tx = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == apple_asset.id,
        Transaction.external_id == "ORD_YESTERDAY_001"
    ).first()

    assert apple_tx is not None
    assert apple_tx.transaction_date == yesterday
    assert apple_tx.quantity == 10.0
    assert apple_tx.price == 200.0
    assert apple_tx.total_amount == 2000.0
    assert apple_tx.currency == "USD"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_exchange_transactions_different_dates_same_trde_no(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """서로 다른 거래일자에 동일한 trde_no="000000002"를 가진 환전 거래가 각각 누락 없이 DB에 정상 커밋되는지 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015":
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    {
                        "trde_dt": "20260825",
                        "trde_no": "000000002",
                        "rmrk_nm": "원화주문 외화매수",
                        "trde_kind_nm": "환전",
                        "io_tp_nm": "외화매수",
                        "crnc_cd": "USD",
                        "trde_amt": "1400000",
                        "fc_trde_amt": "1000.00",
                        "trde_unit": "1400.00"
                    },
                    {
                        "trde_dt": "20260910",
                        "trde_no": "000000002",
                        "rmrk_nm": "원화주문 외화매수",
                        "trde_kind_nm": "환전",
                        "io_tp_nm": "외화매수",
                        "crnc_cd": "USD",
                        "trde_amt": "1350000",
                        "fc_trde_amt": "1000.00",
                        "trde_unit": "1350.00"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": [], "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"

    account = setup_test_data["accounts"]["5526-9093"]
    exchanges = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.type == "EXCHANGE"
    ).order_by(Transaction.transaction_date.asc()).all()

    # 2건 모두 정상 커밋되어야 함
    assert len(exchanges) == 2
    assert exchanges[0].transaction_date == datetime.date(2026, 8, 25)
    assert exchanges[0].external_id == "20260825_000000002"
    assert exchanges[0].total_amount == 1400000.0

    assert exchanges[1].transaction_date == datetime.date(2026, 9, 10)
    assert exchanges[1].external_id == "20260910_000000002"
    assert exchanges[1].total_amount == 1350000.0


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_exchange_legacy_external_id_backward_compatibility(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """과거 레거시 식별자(000000002)로 저장된 환전 거래가 있을 때, 신규 규격(20260825_000000002)으로 재동기화 시 중복으로 인식되어 스킵되는지 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    krw_asset = setup_test_data["assets"]["KRW"]
    usd_asset = setup_test_data["assets"]["USD"]
    account = setup_test_data["accounts"]["5526-9093"]

    # 레거시 external_id("000000002")로 저장된 기존 거래
    legacy_tx = Transaction(
        account_id=account.id,
        asset_id=krw_asset.id,
        target_asset_id=usd_asset.id,
        transaction_date=datetime.date(2026, 8, 25),
        type="EXCHANGE",
        quantity=1000.0,
        price=1400.0,
        total_amount=1400000.0,
        currency="KRW",
        exchange_rate=1400.0,
        memo="키움 자동저장 (환전)",
        source="AUTO_KIWOOM",
        external_id="000000002"
    )
    db_session.add(legacy_tx)
    db_session.commit()

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015":
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    {
                        "trde_dt": "20260825",
                        "trde_no": "000000002",
                        "rmrk_nm": "원화주문 외화매수",
                        "trde_kind_nm": "환전",
                        "io_tp_nm": "외화매수",
                        "crnc_cd": "USD",
                        "trde_amt": "1400000",
                        "fc_trde_amt": "1000.00",
                        "trde_unit": "1400.00"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": [], "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"

    # 중복 감지되어 신규 적재되지 않아야 함
    exchanges = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.type == "EXCHANGE"
    ).all()
    assert len(exchanges) == 1
    assert exchanges[0].external_id == "000000002"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_dividend_different_dates_and_legacy_compatibility(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """배당금 거래에서 서로 다른 일자 동일 trde_no 저장 및 레거시 external_id 중복 검사 하위 호환성을 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    apple_asset = setup_test_data["assets"]["AAPL"]
    account = setup_test_data["accounts"]["5526-9093"]

    # 1. 2026-08-01 레거시 배당금 거래 미리 생성
    legacy_div = Transaction(
        account_id=account.id,
        asset_id=apple_asset.id,
        transaction_date=datetime.date(2026, 8, 1),
        type="INTEREST",
        quantity=0.0,
        price=0.0,
        total_amount=50.0,
        currency="USD",
        memo="키움 자동저장 (배당금)",
        source="AUTO_KIWOOM",
        external_id="000000001"
    )
    db_session.add(legacy_div)
    db_session.commit()

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015":
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    # A. 2026-08-01 건 (레거시와 동일 날짜/trde_no -> 중복 스킵되어야 함)
                    {
                        "trde_dt": "20260801",
                        "trde_no": "000000001",
                        "rmrk_nm": "배당금(외화)입금",
                        "stk_cd": "AAPL",
                        "stk_nm": "Apple",
                        "crnc_cd": "USD",
                        "fc_trde_amt": "50.0",
                        "fc_exct_amt": "50.0",
                        "trde_amt": "0"
                    },
                    # B. 2026-09-01 건 (동일 trde_no이나 날짜가 다름 -> 신규 저장되어야 함)
                    {
                        "trde_dt": "20260901",
                        "trde_no": "000000001",
                        "rmrk_nm": "배당금(외화)입금",
                        "stk_cd": "AAPL",
                        "stk_nm": "Apple",
                        "crnc_cd": "USD",
                        "fc_trde_amt": "60.0",
                        "fc_exct_amt": "60.0",
                        "trde_amt": "0"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": [], "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=40)

    assert result["status"] == "success"

    divs = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == apple_asset.id,
        Transaction.type == "INTEREST"
    ).order_by(Transaction.transaction_date.asc()).all()

    # 레거시 1건 + 신규 1건 = 총 2건
    assert len(divs) == 2
    assert divs[0].transaction_date == datetime.date(2026, 8, 1)
    assert divs[0].external_id == "000000001"
    assert divs[0].total_amount == 50.0

    assert divs[1].transaction_date == datetime.date(2026, 9, 1)
    assert divs[1].external_id == "20260901_000000001"
    assert divs[1].total_amount == 60.0


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_overseas_stock_ignored_from_ledger_only_us_api_saved(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """종합원장에 해외주식 매수 내역(원화 0원)과 미국 체결 API에 정상 체결이 동시에 존재할 때 0달러 거래 없이 미국 체결 1건만 저장되는지 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    account = setup_test_data["accounts"]["6066-7729"]

    # VOO 자산 생성
    voo_asset = Asset(
        ticker="VOO",
        name="Vanguard S&P 500 ETF",
        major_category="주식",
        sub_category="코어(지수)",
        country="US"
    )
    db_session.add(voo_asset)
    db_session.commit()

    today_str = datetime.date.today().strftime("%Y%m%d")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015": # 종합원장 소급 조회 (원화 0원, 외화체결 9124.69달러, 미국 거래소)
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    {
                        "trde_dt": today_str,
                        "trde_no": "000000100",
                        "rmrk_nm": "장내매수",
                        "stk_cd": "VOO",
                        "stk_nm": "Vanguard S&P 500 ETF",
                        "stex_nm": "미국",
                        "trde_amt": "0",
                        "fc_trde_amt": "9124.69",
                        "trde_qty_jwa_cnt": "13"
                    }
                ]
            }
        elif api_id == "ust21510": # 미국 체결 API (정상 단가 701.90, 수량 13)
            mock_response.json = lambda: {
                "return_code": 0,
                "result_list": [
                    {
                        "ord_no": "ORD_VOO_001",
                        "stk_cd": "VOO",
                        "frgn_stk_nm": "Vanguard S&P 500 ETF",
                        "slby_tp": "2",
                        "slby_tp_nm": "매수",
                        "cntr_uv": "701.90",
                        "cntr_qty": "13",
                        "ord_stat": "체결완료"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": [], "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"

    # DB에 저장된 VOO 거래 검증
    voo_txs = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == voo_asset.id
    ).all()

    # 0달러 원장 거래는 스킵되고 오직 미국 체결 1건만 존재해야 함
    assert len(voo_txs) == 1
    saved_tx = voo_txs[0]
    assert saved_tx.type == "BUY"
    assert saved_tx.quantity == 13.0
    assert saved_tx.price == 701.90
    assert saved_tx.currency == "USD"
    assert saved_tx.external_id == "ORD_VOO_001"
    assert abs(saved_tx.total_amount - (13.0 * 701.90)) < 0.01

    # 0달러인 거래는 전혀 없어야 함
    zero_price_txs = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.price == 0.0,
        Transaction.type.in_(["BUY", "SELL"])
    ).all()
    assert len(zero_price_txs) == 0


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_filters_foreign_or_zero_amount_variations(
    mock_post, mock_auth_class, db_session: Session, setup_test_data
):
    """종합원장 소급 매매 파싱 시 trde_amt<=0, fc_trde_amt>0, 해외거래소, 비숫자 티커 건은 스킵되고 정상 국내주식만 저장되는지 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    account = setup_test_data["accounts"]["5526-9093"]
    samsung = setup_test_data["assets"]["005930"]
    today_str = datetime.date.today().strftime("%Y%m%d")

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None

        if api_id == "kt00015":
            mock_response.json = lambda: {
                "return_code": 0,
                "trst_ovrl_trde_prps_array": [
                    # 1. 외화 거래금액 > 0 (해외주식) -> 스킵되어야 함
                    {
                        "trde_dt": today_str,
                        "trde_no": "000000201",
                        "rmrk_nm": "장내매수",
                        "stk_cd": "AAPL",
                        "stk_nm": "Apple",
                        "stex_nm": "미국",
                        "trde_amt": "0",
                        "fc_trde_amt": "1500.00",
                        "trde_qty_jwa_cnt": "10"
                    },
                    # 2. 원화 거래금액 <= 0 -> 스킵되어야 함
                    {
                        "trde_dt": today_str,
                        "trde_no": "000000202",
                        "rmrk_nm": "장내매수",
                        "stk_cd": "005930",
                        "stk_nm": "삼성전자",
                        "stex_nm": "KRX",
                        "trde_amt": "0",
                        "fc_trde_amt": "0",
                        "trde_qty_jwa_cnt": "5"
                    },
                    # 3. 비숫자 티커 및 해외거래소 -> 스킵되어야 함
                    {
                        "trde_dt": today_str,
                        "trde_no": "000000203",
                        "rmrk_nm": "장내매수",
                        "stk_cd": "TSLA",
                        "stk_nm": "Tesla",
                        "stex_nm": "나스닥",
                        "trde_amt": "500000",
                        "fc_trde_amt": "0",
                        "trde_qty_jwa_cnt": "2"
                    },
                    # 4. 정상 국내 주식 매매 (원화 > 0, 외화 = 0, 6자리 숫자 종목코드, 국내 거래소) -> 저장되어야 함
                    {
                        "trde_dt": today_str,
                        "trde_no": "000000204",
                        "rmrk_nm": "장내매수",
                        "stk_cd": "005930",
                        "stk_nm": "삼성전자",
                        "stex_nm": "KRX",
                        "trde_amt": "720000",
                        "fc_trde_amt": "0",
                        "trde_qty_jwa_cnt": "10"
                    }
                ]
            }
        else:
            mock_response.json = lambda: {"return_code": 0, "cntr": [], "result_list": []}
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"

    # 계좌의 모든 주식 매매 트랜잭션 조회
    txs = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.type.in_(["BUY", "SELL"])
    ).all()

    # 오직 정상 국내주식 1건(삼성전자 10주 720,000원)만 저장되어야 함
    assert len(txs) == 1
    assert txs[0].asset_id == samsung.id
    assert txs[0].quantity == 10.0
    assert txs[0].price == 72000.0
    assert txs[0].total_amount == 720000.0
    assert txs[0].currency == "KRW"
    assert txs[0].external_id == f"{today_str}_000000204"


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_transactions_throttles_consecutive_requests_for_multi_days(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
    mock_sync_throttle_sleep,
):
    """다일 동기화(days=10) 시 연속 API 호출 및 계좌 전환 사이에 스로틀링 대기가 수행되는지 검증합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.accounts_config = {
        "5526-9093": {"app_key": "k1", "secret_key": "s1"},
        "6066-7729": {"app_key": "k2", "secret_key": "s2"},
    }
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    def mock_api_responses(url, *args, **kwargs):
        mock_response = MagicMock()
        mock_response.raise_for_status = lambda: None
        mock_response.json = lambda: {
            "return_code": 0,
            "cntr": [],
            "result_list": [],
            "trst_ovrl_trde_prps_array": [],
        }
        return mock_response

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=10)

    assert result["status"] == "success"
    # 계좌1(원장1 + 해외10 -> 10회 sleep) + 계좌2 전환(1회 sleep) + 계좌2(원장1 + 해외10 -> 10회 sleep) = 총 21회
    assert mock_sync_throttle_sleep.await_count == 21
    for call in mock_sync_throttle_sleep.await_args_list:
        assert call.args == (KIWOOM_API_REQUEST_DELAY_SEC,)


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_transactions_recovers_from_429_via_backoff_retry(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
    mock_sync_throttle_sleep,
):
    """다일 동기화 중 해외체결 API(ust21510)에서 429가 발생해도 지수 백오프 재시도로 복구되는지 검증합니다."""
    import httpx

    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.accounts_config = {
        "6066-7729": {"app_key": "k2", "secret_key": "s2"},
    }
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")

    today_str = datetime.date.today().strftime("%Y%m%d")
    us_today_calls = {"count": 0}

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        api_id = headers.get("api-id")
        json_data = kwargs.get("json", {})

        if api_id == "ust21510" and json_data.get("ord_dt") == today_str:
            us_today_calls["count"] += 1
            if us_today_calls["count"] == 1:
                req = httpx.Request("POST", url)
                return httpx.Response(429, text="Too Many Requests", request=req)
            return httpx.Response(
                200,
                json={
                    "return_code": 0,
                    "result_list": [
                        {
                            "ord_no": "ORD_RETRY_429",
                            "stk_cd": "AAPL",
                            "frgn_stk_nm": "Apple",
                            "slby_tp": "2",
                            "slby_tp_nm": "매수",
                            "cntr_uv": "190.0",
                            "cntr_qty": "2",
                            "ord_stat": "체결완료",
                        }
                    ],
                },
                request=httpx.Request("POST", url),
            )

        return httpx.Response(
            200,
            json={
                "return_code": 0,
                "cntr": [],
                "result_list": [],
                "trst_ovrl_trde_prps_array": [],
            },
            request=httpx.Request("POST", url),
        )

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=10)

    assert result["status"] == "success"
    assert result["failed_accounts"] == []
    assert us_today_calls["count"] == 2
    sleep_args = [call.args for call in mock_sync_throttle_sleep.await_args_list]
    assert sleep_args.count((1.0,)) == 1
    assert sleep_args.count((KIWOOM_API_REQUEST_DELAY_SEC,)) == 10

    account = setup_test_data["accounts"]["6066-7729"]
    apple = setup_test_data["assets"]["AAPL"]
    saved_tx = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == apple.id,
        Transaction.external_id == "ORD_RETRY_429",
    ).first()
    assert saved_tx is not None
    assert saved_tx.quantity == 2.0
    assert saved_tx.price == 190.0


def _make_single_account_auth(mock_auth_class):
    """단일 계좌(5526-9093)용 키움 인증 목 객체를 구성합니다."""
    mock_auth = mock_auth_class.return_value
    mock_auth.base_url = "https://api.kiwoom.com"
    mock_auth.accounts_config = {
        "5526-9093": {"app_key": "k1", "secret_key": "s1"},
    }
    mock_auth.get_valid_token = AsyncMock(return_value="valid_token")
    return mock_auth


def _make_kt00015_dividend_item(trde_dt: str, trde_no: str, trde_amt: str) -> dict:
    """연속조회 테스트용 kt00015 배당금 원장 항목을 생성합니다."""
    return {
        "trde_dt": trde_dt,
        "trde_no": trde_no,
        "rmrk_nm": "배당금",
        "stk_cd": "001230",
        "stk_nm": "맥쿼리인프라",
        "trde_amt": trde_amt,
        "trde_qty_jwa_cnt": "0",
    }


def _make_httpx_json_response(
    url: str,
    payload: dict,
    headers: dict | None = None,
) -> httpx.Response:
    """테스트용 httpx.Response JSON 응답 객체를 생성합니다."""
    return httpx.Response(
        200,
        headers=headers,
        json=payload,
        request=httpx.Request("POST", url),
    )


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_transactions_kt00015_pagination_merges_multiple_pages(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
    mock_sync_throttle_sleep,
):
    """kt00015 연속조회(3페이지) 시 cont-yn/next-key 헤더 전파, 페이지 간 스로틀링, 전체 병합 적재를 검증합니다."""
    _make_single_account_auth(mock_auth_class)

    today_str = datetime.date.today().strftime("%Y%m%d")
    captured_kt00015_headers = []

    pages = [
        (
            {"Cont-Yn": "Y", "Next-Key": "KEY_PAGE_2"},
            [_make_kt00015_dividend_item(today_str, "000000001", "1000")],
        ),
        (
            {"Cont-Yn": "Y", "Next-Key": "KEY_PAGE_3"},
            [_make_kt00015_dividend_item(today_str, "000000002", "2000")],
        ),
        (
            {"Cont-Yn": "N", "Next-Key": ""},
            [_make_kt00015_dividend_item(today_str, "000000003", "3000")],
        ),
    ]

    def mock_api_responses(url, *args, **kwargs):
        headers = kwargs.get("headers", {})
        if headers.get("api-id") == "kt00015":
            captured_kt00015_headers.append(
                (headers.get("cont-yn"), headers.get("next-key"))
            )
            res_headers, items = pages[len(captured_kt00015_headers) - 1]
            return _make_httpx_json_response(
                url,
                {"return_code": 0, "trst_ovrl_trde_prps_array": items},
                headers=res_headers,
            )
        return _make_httpx_json_response(url, {"return_code": 0, "cntr": [], "result_list": []})

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    assert captured_kt00015_headers == [
        ("N", ""),
        ("Y", "KEY_PAGE_2"),
        ("Y", "KEY_PAGE_3"),
    ]
    assert result["success_count"] == 3
    assert [tx["total_amount"] for tx in result["synced_transactions"]] == [1000.0, 2000.0, 3000.0]

    account = setup_test_data["accounts"]["5526-9093"]
    saved_txs = (
        db_session.query(Transaction)
        .filter(Transaction.account_id == account.id)
        .order_by(Transaction.external_id.asc())
        .all()
    )
    assert [tx.external_id for tx in saved_txs] == [
        f"{today_str}_000000001",
        f"{today_str}_000000002",
        f"{today_str}_000000003",
    ]
    # 페이지 전환 2회 + 해외체결 7회 = 총 9회 스로틀링
    assert mock_sync_throttle_sleep.await_count == 9
    for call in mock_sync_throttle_sleep.await_args_list:
        assert call.args == (KIWOOM_API_REQUEST_DELAY_SEC,)


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_transactions_kt00015_pagination_stops_at_max_pages(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
    mock_sync_throttle_sleep,
):
    """kt00015 응답이 계속 cont-yn=Y를 반환하더라도 최대 20페이지 상한에서 중단하는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)

    today_str = datetime.date.today().strftime("%Y%m%d")
    page_calls = {"count": 0}

    def mock_api_responses(url, *args, **kwargs):
        if kwargs.get("headers", {}).get("api-id") == "kt00015":
            page_calls["count"] += 1
            idx = page_calls["count"]
            return _make_httpx_json_response(
                url,
                {
                    "return_code": 0,
                    "trst_ovrl_trde_prps_array": [
                        _make_kt00015_dividend_item(today_str, f"{idx:09d}", "100")
                    ],
                },
                headers={"cont-yn": "Y", "next-key": f"KEY_{idx + 1}"},
            )
        return _make_httpx_json_response(url, {"return_code": 0, "cntr": [], "result_list": []})

    mock_post.side_effect = mock_api_responses

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=2)

    assert result["status"] == "success"
    assert page_calls["count"] == 20
    assert result["success_count"] == 20
    # 페이지 전환 19회 + 해외체결 2회 = 총 21회 스로틀링
    assert mock_sync_throttle_sleep.await_count == 21


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_transactions_kt00015_pagination_stops_on_error_code_and_blank_next_key(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
    mock_sync_throttle_sleep,
):
    """연속조회 중 return_code 실패 또는 빈 next-key 응답 시 즉시 중단하는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)

    today_str = datetime.date.today().strftime("%Y%m%d")
    case = {"mode": "error_on_page_2"}
    kt00015_calls = {"count": 0}

    def mock_api_responses(url, *args, **kwargs):
        if kwargs.get("headers", {}).get("api-id") == "kt00015":
            kt00015_calls["count"] += 1
            if case["mode"] == "error_on_page_2":
                if kt00015_calls["count"] == 1:
                    return _make_httpx_json_response(
                        url,
                        {
                            "return_code": 0,
                            "trst_ovrl_trde_prps_array": [
                                _make_kt00015_dividend_item(today_str, "000000011", "500")
                            ],
                        },
                        headers={"cont-yn": "Y", "next-key": "KEY_2"},
                    )
                return _make_httpx_json_response(
                    url,
                    {"return_code": -1, "return_msg": "조회 오류"},
                    headers={"cont-yn": "Y", "next-key": "KEY_3"},
                )
            return _make_httpx_json_response(
                url,
                {
                    "return_code": 0,
                    "trst_ovrl_trde_prps_array": [
                        _make_kt00015_dividend_item(today_str, "000000012", "600")
                    ],
                },
                headers={"cont-yn": "Y", "next-key": "   "},
            )
        return _make_httpx_json_response(url, {"return_code": 0, "cntr": [], "result_list": []})

    mock_post.side_effect = mock_api_responses
    service = KiwoomTransactionService()

    # 1) 2페이지에서 return_code 실패 시 3페이지를 요청하지 않고 1페이지 수집분만 적재
    res_err = await service.sync_transactions(db_session, days=2)
    assert res_err["status"] == "success"
    assert kt00015_calls["count"] == 2
    assert res_err["success_count"] == 1

    # 2) cont-yn=Y 이더라도 next-key가 공백 문자열이면 2페이지를 요청하지 않고 종료
    case["mode"] = "blank_next_key"
    kt00015_calls["count"] = 0
    res_blank = await service.sync_transactions(db_session, days=2)
    assert res_blank["status"] == "success"
    assert kt00015_calls["count"] == 1
    assert res_blank["success_count"] == 1


def _seed_tiger_usd_bond_etf(db_session: Session) -> Asset:
    """국내 상장 ETF 테스트 자산(TIGER 미국달러단기채권액티브, 329750)을 DB에 추가합니다."""
    etf = Asset(
        ticker="329750",
        name="TIGER 미국달러단기채권액티브",
        major_category="주식",
        sub_category="알파(성장)",
        country="KR",
    )
    db_session.add(etf)
    db_session.commit()
    return etf


def _make_kt00015_mock_post(items: list[dict]):
    """지정된 kt00015 원장 항목만 반환하는 httpx POST 목 함수를 생성합니다."""
    def mock_api_responses(url, *args, **kwargs):
        if kwargs.get("headers", {}).get("api-id") == "kt00015":
            return _make_httpx_json_response(
                url,
                {
                    "return_code": 0,
                    "trst_ovrl_trde_prps_array": items,
                },
            )
        return _make_httpx_json_response(url, {"return_code": 0, "cntr": [], "result_list": []})

    return mock_api_responses


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_domestic_etf_distribution_realtime_and_idempotency(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """당일 동기화 시 국내 ETF 수익분배금입금이 INTEREST로 적재되고 proc_tm/메모/external_id 및 멱등성이 보장되는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etf = _seed_tiger_usd_bond_etf(db_session)

    mock_post.side_effect = _make_kt00015_mock_post([
        {
            "trde_dt": "20261202",
            "trde_no": "000000007",
            "rmrk_nm": "수익분배금입금",
            "stk_cd": "A329750",
            "stk_nm": "TIGER 미국달러단기채권액티브",
            "crnc_cd": "KRW",
            "trde_amt": "425200",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "0",
            "trde_tm": "   ",
            "cntr_tm": "00:00:00",
            "proc_tm": "11:50:26",
        },
        {
            "trde_dt": "20261202",
            "trde_no": "000000008",
            "rmrk_nm": "배당금입금",
            "stk_cd": "001230",
            "stk_nm": "맥쿼리인프라",
            "crnc_cd": "KRW",
            "trde_amt": "15000",
            "fc_trde_amt": "0.00",
            "proc_tm": "09:15:42",
        },
    ])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=1)

    assert result["status"] == "success"
    assert result["success_count"] == 2
    assert result["pending_count"] == 0
    assert result["synced_transactions"][0]["traded_at"] == "2026-12-02 11:50"
    assert result["synced_transactions"][0]["total_amount"] == 425200.0
    assert result["synced_transactions"][0]["type"] == "INTEREST"
    assert result["synced_transactions"][1]["traded_at"] == "2026-12-02 09:15"

    account = setup_test_data["accounts"]["5526-9093"]
    saved_txs = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == etf.id,
    ).all()
    assert len(saved_txs) == 1
    tx = saved_txs[0]
    assert tx.type == "INTEREST"
    assert tx.quantity == 0.0
    assert tx.price == 0.0
    assert tx.total_amount == 425200.0
    assert tx.currency == "KRW"
    assert tx.external_id == "20261202_000000007"
    assert tx.memo == "키움 자동저장 (분배금)"
    assert tx.source == "AUTO_KIWOOM"

    div_tx = db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == setup_test_data["assets"]["001230"].id,
    ).one()
    assert div_tx.external_id == "20261202_000000008"
    assert div_tx.memo == "키움 자동저장 (배당금)"

    # 재동기화 시 중복 적재되지 않아야 함
    result_dup = await service.sync_transactions(db_session, days=1)
    assert result_dup["status"] == "success"
    assert result_dup["success_count"] == 0
    assert db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.asset_id == etf.id,
    ).count() == 1


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_domestic_etf_distribution_retroactive_and_exclusions(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """소급 동기화 시 분배금 메모/시각/중복 방지, 환전·정산 제외, 기존 배당금 메모 유지 및 시각 우선순위를 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    _seed_tiger_usd_bond_etf(db_session)

    mock_post.side_effect = _make_kt00015_mock_post([
        # 1) 소급 분배금 (proc_tm 폴백)
        {
            "trde_dt": "20261202",
            "trde_no": "000000007",
            "rmrk_nm": "수익분배금입금",
            "stk_cd": "A329750",
            "stk_nm": "TIGER 미국달러단기채권액티브",
            "crnc_cd": "KRW",
            "trde_amt": "425200",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "0",
            "proc_tm": "11:50:26",
        },
        # 2) 환전/정산 키워드 포함 분배금 -> INTEREST/EXCHANGE 제외 대상
        {
            "trde_dt": "20261202",
            "trde_no": "000000008",
            "rmrk_nm": "분배금환전",
            "stk_cd": "A329750",
            "stk_nm": "TIGER 미국달러단기채권액티브",
            "crnc_cd": "KRW",
            "trde_amt": "10000",
            "fc_trde_amt": "0.00",
        },
        {
            "trde_dt": "20261202",
            "trde_no": "000000009",
            "rmrk_nm": "분배금정산입금",
            "stk_cd": "A329750",
            "stk_nm": "TIGER 미국달러단기채권액티브",
            "crnc_cd": "KRW",
            "trde_amt": "20000",
            "fc_trde_amt": "0.00",
        },
        # 3) 기존 배당금 (trde_tm 최우선)
        {
            "trde_dt": "20261202",
            "trde_no": "000000010",
            "rmrk_nm": "배당금입금",
            "stk_cd": "001230",
            "stk_nm": "맥쿼리인프라",
            "crnc_cd": "KRW",
            "trde_amt": "15000",
            "trde_tm": "09:10:00",
            "cntr_tm": "10:20:00",
            "proc_tm": "11:30:00",
        },
        # 4) 기존 배당금 (cntr_tm 차순위)
        {
            "trde_dt": "20261202",
            "trde_no": "000000011",
            "rmrk_nm": "배당금입금",
            "stk_cd": "001230",
            "stk_nm": "맥쿼리인프라",
            "crnc_cd": "KRW",
            "trde_amt": "16000",
            "cntr_tm": "10:20:00",
            "proc_tm": "11:30:00",
        },
        # 5) 기존 배당금 (시각 필드 모두 없음 -> 날짜만 반환)
        {
            "trde_dt": "20261202",
            "trde_no": "000000012",
            "rmrk_nm": "배당금입금",
            "stk_cd": "001230",
            "stk_nm": "맥쿼리인프라",
            "crnc_cd": "KRW",
            "trde_amt": "17000",
        },
    ])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    assert result["success_count"] == 4
    interest_synced = [t for t in result["synced_transactions"] if t["type"] == "INTEREST"]
    assert len(interest_synced) == 4
    assert [t["traded_at"] for t in interest_synced] == [
        "2026-12-02 11:50",
        "2026-12-02 09:10",
        "2026-12-02 10:20",
        "2026-12-02",
    ]

    account = setup_test_data["accounts"]["5526-9093"]
    interest_txs = (
        db_session.query(Transaction)
        .filter(
            Transaction.account_id == account.id,
            Transaction.type == "INTEREST",
        )
        .order_by(Transaction.external_id.asc())
        .all()
    )
    assert [(tx.external_id, tx.total_amount, tx.memo) for tx in interest_txs] == [
        ("20261202_000000007", 425200.0, "키움 자동저장 (소급 분배금)"),
        ("20261202_000000010", 15000.0, "키움 자동저장 (소급 배당금)"),
        ("20261202_000000011", 16000.0, "키움 자동저장 (소급 배당금)"),
        ("20261202_000000012", 17000.0, "키움 자동저장 (소급 배당금)"),
    ]

    # 재동기화 시 중복 적재되지 않아야 함
    result_dup = await service.sync_transactions(db_session, days=7)
    assert result_dup["status"] == "success"
    assert result_dup["success_count"] == 0
    assert db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.type == "INTEREST",
    ).count() == 4


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_domestic_dividend_withholding_tax_split_and_idempotency(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """신규 국내 배당·분배금의 원천징수세(incm_resi_tax > 0) 2건 분리 적재, 세금 0원 미생성 및 재동기화 멱등성을 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etf = _seed_tiger_usd_bond_etf(db_session)
    samsung = setup_test_data["assets"]["005930"]
    account = setup_test_data["accounts"]["5526-9093"]

    mock_post.side_effect = _make_kt00015_mock_post([
        # 1) 국내 주식 배당금 (원천징수세 83,600원 포함)
        {
            "trde_dt": "20261127",
            "trde_no": "000000001",
            "rmrk_nm": "배당금입금",
            "stk_cd": "005930",
            "stk_nm": "삼성전자",
            "crnc_cd": "KRW",
            "trde_amt": "543200",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "83600",
            "proc_tm": "09:10:00",
        },
        # 2) 국내 ETF 분배금 (원천징수세 0원 -> TAX 미생성)
        {
            "trde_dt": "20261202",
            "trde_no": "000000007",
            "rmrk_nm": "수익분배금입금",
            "stk_cd": "A329750",
            "stk_nm": "TIGER 미국달러단기채권액티브",
            "crnc_cd": "KRW",
            "trde_amt": "425200",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "0",
            "proc_tm": "11:50:26",
        },
        # 3) 국내 ETF 분배금 (원천징수세 10,000원 -> 파생 TAX 생성)
        {
            "trde_dt": "20261203",
            "trde_no": "000000009",
            "rmrk_nm": "수익분배금입금",
            "stk_cd": "A329750",
            "stk_nm": "TIGER 미국달러단기채권액티브",
            "crnc_cd": "KRW",
            "trde_amt": "100000",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "10000",
            "proc_tm": "14:20:00",
        },
    ])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    # 삼성전자(INTEREST + TAX) 2건 + TIGER 12/02(INTEREST) 1건 + TIGER 12/03(INTEREST + TAX) 2건 = 총 5건
    assert result["success_count"] == 5
    assert result["pending_count"] == 0

    samsung_txs = (
        db_session.query(Transaction)
        .filter(
            Transaction.account_id == account.id,
            Transaction.asset_id == samsung.id,
        )
        .order_by(Transaction.external_id.asc())
        .all()
    )
    assert [
        (tx.type, tx.external_id, tx.quantity, tx.price, tx.total_amount, tx.currency, tx.memo, tx.source)
        for tx in samsung_txs
    ] == [
        ("INTEREST", "20261127_000000001", 0.0, 0.0, 543200.0, "KRW", "키움 자동저장 (소급 배당금)", "AUTO_KIWOOM"),
        ("TAX", "20261127_000000001_TAX", 0.0, 0.0, 83600.0, "KRW", "키움 자동저장 (배당세)", "AUTO_KIWOOM"),
    ]

    etf_txs = (
        db_session.query(Transaction)
        .filter(
            Transaction.account_id == account.id,
            Transaction.asset_id == etf.id,
        )
        .order_by(Transaction.external_id.asc())
        .all()
    )
    assert [
        (tx.type, tx.external_id, tx.total_amount, tx.currency, tx.memo)
        for tx in etf_txs
    ] == [
        ("INTEREST", "20261202_000000007", 425200.0, "KRW", "키움 자동저장 (소급 분배금)"),
        ("INTEREST", "20261203_000000009", 100000.0, "KRW", "키움 자동저장 (소급 분배금)"),
        ("TAX", "20261203_000000009_TAX", 10000.0, "KRW", "키움 자동저장 (배당세)"),
    ]

    # 재동기화 시 INTEREST 및 파생 TAX 모두 멱등하게 스킵되어야 함
    result_dup = await service.sync_transactions(db_session, days=7)
    assert result_dup["status"] == "success"
    assert result_dup["success_count"] == 0
    assert db_session.query(Transaction).filter(Transaction.account_id == account.id).count() == 5


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_domestic_dividend_withholding_tax_guard_for_existing_parent(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """이미 DB에 신규/레거시 external_id로 저장된 과거 국내 배당 소급 시 파생 TAX가 스킵되고 신규 분배금·배당은 정상 적재되는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etf = _seed_tiger_usd_bond_etf(db_session)
    samsung = setup_test_data["assets"]["005930"]
    macquarie = setup_test_data["assets"]["001230"]
    account = setup_test_data["accounts"]["5526-9093"]

    # 기존 DB 상태: 신규 포맷(20261127_000000001)과 레거시 포맷(000000005)의 과거 국내 배당 존재 (파생 TAX 없음)
    db_session.add_all([
        Transaction(
            account_id=account.id,
            asset_id=samsung.id,
            transaction_date=datetime.date(2026, 11, 27),
            type="INTEREST",
            quantity=0.0,
            price=0.0,
            total_amount=543200.0,
            currency="KRW",
            source="AUTO_KIWOOM",
            external_id="20261127_000000001",
            memo="키움 자동저장 (배당금)",
        ),
        Transaction(
            account_id=account.id,
            asset_id=macquarie.id,
            transaction_date=datetime.date(2026, 11, 28),
            type="INTEREST",
            quantity=0.0,
            price=0.0,
            total_amount=15000.0,
            currency="KRW",
            source="AUTO_KIWOOM",
            external_id="000000005",
            memo="키움 자동저장 (배당금)",
        ),
    ])
    db_session.commit()

    mock_post.side_effect = _make_kt00015_mock_post([
        # 1) 과거 삼성전자 배당 (신규 포맷 부모 존재) -> INTEREST/파생 TAX 모두 스킵
        {
            "trde_dt": "20261127",
            "trde_no": "000000001",
            "rmrk_nm": "배당금입금",
            "stk_cd": "005930",
            "stk_nm": "삼성전자",
            "crnc_cd": "KRW",
            "trde_amt": "543200",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "83600",
            "proc_tm": "09:10:00",
        },
        # 2) 과거 맥쿼리 배당 (레거시 포맷 부모 존재) -> INTEREST/파생 TAX 모두 스킵
        {
            "trde_dt": "20261128",
            "trde_no": "000000005",
            "rmrk_nm": "배당금입금",
            "stk_cd": "001230",
            "stk_nm": "맥쿼리인프라",
            "crnc_cd": "KRW",
            "trde_amt": "15000",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "2310",
            "proc_tm": "10:05:00",
        },
        # 3) 신규 TIGER ETF 수익분배금 (누락 복구 대상) -> 정상 저장
        {
            "trde_dt": "20261202",
            "trde_no": "000000007",
            "rmrk_nm": "수익분배금입금",
            "stk_cd": "A329750",
            "stk_nm": "TIGER 미국달러단기채권액티브",
            "crnc_cd": "KRW",
            "trde_amt": "425200",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "0",
            "proc_tm": "11:50:26",
        },
    ])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 1
    assert result["synced_transactions"][0]["asset_name"] == etf.name
    assert result["synced_transactions"][0]["total_amount"] == 425200.0

    # 과거 두 종목 모두 파생 TAX가 생성되지 않아야 함
    assert db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
        Transaction.type == "TAX",
    ).count() == 0
    assert db_session.query(Transaction).filter(
        Transaction.account_id == account.id,
    ).count() == 3


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_overseas_dividend_ignores_incm_resi_tax_and_keeps_separate_tax_row(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """해외 배당(fc_amt > 0)에 incm_resi_tax가 포함되어도 파생 TAX를 생성하지 않고 별도 해외배당세출금 행만 저장하는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    apple = setup_test_data["assets"]["AAPL"]
    account = setup_test_data["accounts"]["5526-9093"]

    mock_post.side_effect = _make_kt00015_mock_post([
        {
            "trde_dt": "20261201",
            "trde_no": "000000004",
            "rmrk_nm": "배당금(외화)입금",
            "stk_cd": "AAPL",
            "stk_nm": "Apple",
            "crnc_cd": "USD",
            "fc_trde_amt": "80.63",
            "fc_exct_amt": "80.63",
            "trde_amt": "0",
            "incm_resi_tax": "17610",
            "proc_tm": "08:30:00",
        },
        {
            "trde_dt": "20261201",
            "trde_no": "000000005",
            "rmrk_nm": "해외배당세출금",
            "stk_cd": "AAPL",
            "stk_nm": "Apple",
            "crnc_cd": "KRW",
            "fc_trde_amt": "0.00",
            "trde_amt": "17610",
            "proc_tm": "08:31:00",
        },
        # fc_exct_amt가 "0.00"이고 fc_trde_amt에만 외화 금액이 내려오는 경우에도 해외 배당으로 판별해 파생 TAX를 만들지 않아야 함
        {
            "trde_dt": "20261202",
            "trde_no": "000000006",
            "rmrk_nm": "배당금(외화)입금",
            "stk_cd": "AAPL",
            "stk_nm": "Apple",
            "crnc_cd": "USD",
            "fc_exct_amt": "0.00",
            "fc_trde_amt": "12.50",
            "trde_amt": "0",
            "incm_resi_tax": "2700",
            "proc_tm": "08:35:00",
        },
    ])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=7)

    assert result["status"] == "success"
    assert result["success_count"] == 3
    saved = (
        db_session.query(Transaction)
        .filter(
            Transaction.account_id == account.id,
            Transaction.asset_id == apple.id,
        )
        .order_by(Transaction.external_id.asc())
        .all()
    )
    assert [
        (tx.type, tx.external_id, tx.total_amount, tx.currency, tx.memo)
        for tx in saved
    ] == [
        ("INTEREST", "20261201_000000004", 80.63, "USD", "키움 자동저장 (소급 배당금)"),
        ("TAX", "20261201_000000005", 17610.0, "KRW", "키움 자동저장 (해외배당세)"),
        ("INTEREST", "20261202_000000006", 12.50, "USD", "키움 자동저장 (소급 배당금)"),
    ]


def _seed_kodex_etfs(db_session: Session) -> dict[str, Asset]:
    """교차 중복 방지 테스트용 국내 상장 ETF 자산들을 DB에 추가합니다."""
    etfs = {
        "360750": Asset(
            ticker="360750",
            name="KODEX 미국S&P500",
            major_category="주식",
            sub_category="코어(지수)",
            country="KR",
        ),
        "379810": Asset(
            ticker="379810",
            name="KODEX 미국나스닥100TR",
            major_category="주식",
            sub_category="코어(지수)",
            country="KR",
        ),
        "237350": Asset(
            ticker="237350",
            name="KODEX 코스피100",
            major_category="주식",
            sub_category="코어(지수)",
            country="KR",
        ),
    }
    db_session.add_all(etfs.values())
    db_session.commit()
    return etfs


def _make_kt00015_domestic_trade_item(
    trde_dt: str,
    cntr_dt: str,
    trde_no: str,
    stk_cd: str,
    stk_nm: str,
    rmrk_nm: str,
    qty: str,
    trde_amt: str,
    proc_tm: str = "01:57:03",
) -> dict:
    """테스트용 kt00015 소급 국내 주식 매매 항목을 생성합니다."""
    return {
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


def _make_split_kodex_kospi100_ledger_items() -> list[dict]:
    """KODEX 코스피100(237350) 호가별 분할 체결 3행(19+22+24주=65주) 원장 항목을 생성합니다."""
    return [
        _make_kt00015_domestic_trade_item(
            trde_dt="20260624",
            cntr_dt="20260622",
            trde_no="000000011",
            stk_cd="A237350",
            stk_nm="KODEX 코스피100",
            rmrk_nm="장내매수",
            qty="19",
            trde_amt="292296",
        ),
        _make_kt00015_domestic_trade_item(
            trde_dt="20260624",
            cntr_dt="20260622",
            trde_no="000000012",
            stk_cd="A237350",
            stk_nm="KODEX 코스피100",
            rmrk_nm="장내매수",
            qty="22",
            trde_amt="338470",
        ),
        _make_kt00015_domestic_trade_item(
            trde_dt="20260624",
            cntr_dt="20260622",
            trde_no="000000013",
            stk_cd="A237350",
            stk_nm="KODEX 코스피100",
            rmrk_nm="장내매수",
            qty="24",
            trde_amt="369249",
        ),
    ]


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_domestic_single_order_cross_source_dedup(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """당일 체결(ka10076)로 저장된 국내 단일 주문이 소급 원장(kt00015) 재수신 시 중복 적재되지 않고 원본이 보존되는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etfs = _seed_kodex_etfs(db_session)
    account = setup_test_data["accounts"]["5526-9093"]

    # 12/17 사례: 당일 체결(ka10076) 주문번호 external_id로 이미 저장된 2건
    existing_sp500 = Transaction(
        account_id=account.id,
        asset_id=etfs["360750"].id,
        transaction_date=datetime.date(2026, 12, 17),
        type="BUY",
        quantity=106.0,
        price=20000.0,
        total_amount=2120000.0,
        currency="KRW",
        source="AUTO_KIWOOM",
        external_id="0198060",
        memo="키움 자동저장 (체결)",
    )
    existing_nasdaq = Transaction(
        account_id=account.id,
        asset_id=etfs["379810"].id,
        transaction_date=datetime.date(2026, 12, 17),
        type="BUY",
        quantity=95.0,
        price=21000.0,
        total_amount=1995000.0,
        currency="KRW",
        source="AUTO_KIWOOM",
        external_id="0198061",
        memo="키움 자동저장 (체결)",
    )
    db_session.add_all([existing_sp500, existing_nasdaq])
    db_session.commit()

    # 소급 원장(kt00015) 응답: T+2 결제일(20261221) + trde_no 포맷, 체결일은 20261217
    mock_post.side_effect = _make_kt00015_mock_post([
        _make_kt00015_domestic_trade_item(
            trde_dt="20261221",
            cntr_dt="20261217",
            trde_no="000000001",
            stk_cd="A360750",
            stk_nm="KODEX 미국S&P500",
            rmrk_nm="장내매수",
            qty="106",
            trde_amt="2120000",
        ),
        _make_kt00015_domestic_trade_item(
            trde_dt="20261221",
            cntr_dt="20261217",
            trde_no="000000002",
            stk_cd="A379810",
            stk_nm="KODEX 미국나스닥100TR",
            rmrk_nm="장내매수",
            qty="95",
            trde_amt="1995000",
        ),
    ])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 0
    assert result["synced_transactions"] == []

    # DB 총 2건 유지, 기존 ka10076 행의 external_id와 memo 보존
    saved = (
        db_session.query(Transaction)
        .filter(Transaction.account_id == account.id)
        .order_by(Transaction.external_id.asc())
        .all()
    )
    assert [(tx.external_id, tx.memo, tx.quantity) for tx in saved] == [
        ("0198060", "키움 자동저장 (체결)", 106.0),
        ("0198061", "키움 자동저장 (체결)", 95.0),
    ]


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_domestic_split_execution_cross_source_dedup(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """당일 체결 1행(65주)과 소급 원장 호가별 분할 체결 3행(19+22+24주, 평균단가 반올림 오차 포함)이 교차 중복으로 차단되는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etfs = _seed_kodex_etfs(db_session)
    account = setup_test_data["accounts"]["5526-9093"]

    # ka10076: 주문 단위 1행 (65주, 평균단가 반올림으로 합산 총액과 10원 차이)
    db_session.add(
        Transaction(
            account_id=account.id,
            asset_id=etfs["237350"].id,
            transaction_date=datetime.date(2026, 6, 22),
            type="BUY",
            quantity=65.0,
            price=15385.0,
            total_amount=1000025.0,
            currency="KRW",
            source="AUTO_KIWOOM",
            external_id="0123456",
            memo="키움 자동저장 (체결)",
        )
    )
    db_session.commit()

    # kt00015: 호가별 3행 (19주 + 22주 + 24주 = 65주, 실제 총액 1,000,015원)
    mock_post.side_effect = _make_kt00015_mock_post(_make_split_kodex_kospi100_ledger_items())

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 0
    assert result["synced_transactions"] == []

    saved = db_session.query(Transaction).filter(Transaction.account_id == account.id).all()
    assert len(saved) == 1
    assert (saved[0].external_id, saved[0].memo, saved[0].quantity) == (
        "0123456",
        "키움 자동저장 (체결)",
        65.0,
    )


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_domestic_partial_match_consumes_one_to_one_and_is_idempotent(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """부분 반영 시 기존 체결 풀에서 (quantity, total_amount) 일치 건을 1:1 소비해 스킵하고 미반영분만 적재하며 재동기화 시 완전 멱등한지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etfs = _seed_kodex_etfs(db_session)
    account = setup_test_data["accounts"]["5526-9093"]

    # 장중 수동 동기화로 10주(200,000원) 1건만 먼저 반영된 상태
    db_session.add(
        Transaction(
            account_id=account.id,
            asset_id=etfs["360750"].id,
            transaction_date=datetime.date(2026, 12, 17),
            type="BUY",
            quantity=10.0,
            price=20000.0,
            total_amount=200000.0,
            currency="KRW",
            source="AUTO_KIWOOM",
            external_id="0100001",
            memo="키움 자동저장 (체결)",
        )
    )
    db_session.commit()

    # 소급 원장: 동일 (10주, 200,000원) 2건 + 추가 (5주, 100,000원) 1건 = 총 25주
    # 기존 10주 1건만 1:1 소비(pop)되어 스킵되고 나머지 10주 1건 + 5주 1건만 신규 적재되어야 함
    mock_post.side_effect = _make_kt00015_mock_post([
        _make_kt00015_domestic_trade_item(
            trde_dt="20261221",
            cntr_dt="20261217",
            trde_no="000000001",
            stk_cd="A360750",
            stk_nm="KODEX 미국S&P500",
            rmrk_nm="장내매수",
            qty="10",
            trde_amt="200000",
        ),
        _make_kt00015_domestic_trade_item(
            trde_dt="20261221",
            cntr_dt="20261217",
            trde_no="000000002",
            stk_cd="A360750",
            stk_nm="KODEX 미국S&P500",
            rmrk_nm="장내매수",
            qty="10",
            trde_amt="200000",
        ),
        _make_kt00015_domestic_trade_item(
            trde_dt="20261221",
            cntr_dt="20261217",
            trde_no="000000003",
            stk_cd="A360750",
            stk_nm="KODEX 미국S&P500",
            rmrk_nm="장내매수",
            qty="5",
            trde_amt="100000",
        ),
    ])

    service = KiwoomTransactionService()
    first = await service.sync_transactions(db_session, days=30)

    assert first["status"] == "success"
    assert first["success_count"] == 2
    assert [(tx["quantity"], tx["total_amount"]) for tx in first["synced_transactions"]] == [
        (10.0, 200000.0),
        (5.0, 100000.0),
    ]

    saved = (
        db_session.query(Transaction)
        .filter(Transaction.account_id == account.id)
        .order_by(Transaction.external_id.asc())
        .all()
    )
    assert [(tx.external_id, tx.quantity, tx.total_amount, tx.memo) for tx in saved] == [
        ("0100001", 10.0, 200000.0, "키움 자동저장 (체결)"),
        ("20261221_000000002", 10.0, 200000.0, "키움 자동저장 (소급 매매)"),
        ("20261221_000000003", 5.0, 100000.0, "키움 자동저장 (소급 매매)"),
    ]

    # 재동기화: 000000002, 000000003은 1단계 external_id 선필터링으로 제외되고
    # 남은 000000001(10주)은 기존 체결 0100001(10주)과 그룹 합계 일치(10 >= 10)로 스킵되어야 함
    second = await service.sync_transactions(db_session, days=30)
    assert second["status"] == "success"
    assert second["success_count"] == 0
    assert second["synced_transactions"] == []
    assert db_session.query(Transaction).filter(Transaction.account_id == account.id).count() == 3


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_domestic_legacy_null_external_id_cross_source_dedup(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """레거시 ka10076(AUTO_KIWOOM, external_id=None) 거래가 소급 원장(kt00015) 재수신 시 교차 중복으로 차단되고 원본이 보존되는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etfs = _seed_kodex_etfs(db_session)
    account = setup_test_data["accounts"]["5526-9093"]

    db_session.add(
        Transaction(
            account_id=account.id,
            asset_id=etfs["360750"].id,
            transaction_date=datetime.date(2026, 12, 17),
            type="BUY",
            quantity=106.0,
            price=20000.0,
            total_amount=2120000.0,
            currency="KRW",
            source="AUTO_KIWOOM",
            external_id=None,
            memo="키움 자동저장 (체결)",
        )
    )
    db_session.commit()

    mock_post.side_effect = _make_kt00015_mock_post([
        _make_kt00015_domestic_trade_item(
            trde_dt="20261221",
            cntr_dt="20261217",
            trde_no="000000001",
            stk_cd="A360750",
            stk_nm="KODEX 미국S&P500",
            rmrk_nm="장내매수",
            qty="106",
            trde_amt="2120000",
        ),
    ])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 0
    assert result["synced_transactions"] == []

    saved = db_session.query(Transaction).filter(Transaction.account_id == account.id).all()
    assert len(saved) == 1
    assert (saved[0].external_id, saved[0].memo, saved[0].quantity) == (
        None,
        "키움 자동저장 (체결)",
        106.0,
    )


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_domestic_split_execution_inserts_when_no_prior_exec_and_is_idempotent(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """기존 당일 체결이 없을 때 소급 원장 분할 체결 3행이 모두 정상 적재되고 원장 external_id 기반 재동기화가 멱등한지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etfs = _seed_kodex_etfs(db_session)
    account = setup_test_data["accounts"]["5526-9093"]

    mock_post.side_effect = _make_kt00015_mock_post(_make_split_kodex_kospi100_ledger_items())

    service = KiwoomTransactionService()
    first = await service.sync_transactions(db_session, days=30)

    assert first["status"] == "success"
    assert first["success_count"] == 3
    assert len(first["synced_transactions"]) == 3

    saved = (
        db_session.query(Transaction)
        .filter(
            Transaction.account_id == account.id,
            Transaction.asset_id == etfs["237350"].id,
        )
        .order_by(Transaction.external_id.asc())
        .all()
    )
    assert [(tx.external_id, tx.quantity, tx.total_amount) for tx in saved] == [
        ("20260624_000000011", 19.0, 292296.0),
        ("20260624_000000012", 22.0, 338470.0),
        ("20260624_000000013", 24.0, 369249.0),
    ]

    # 재동기화 시 원장 external_id 선필터링으로 0건 적재 (완전 멱등성)
    second = await service.sync_transactions(db_session, days=30)
    assert second["status"] == "success"
    assert second["success_count"] == 0
    assert second["synced_transactions"] == []
    assert db_session.query(Transaction).filter(Transaction.account_id == account.id).count() == 3


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_domestic_duplicate_ext_id_in_batch_still_blocked(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """동일 배치 내 중복된 원장 external_id가 기존 ka10076 체결 건과 교차 중복일 때 모두 스킵되는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    etfs = _seed_kodex_etfs(db_session)
    account = setup_test_data["accounts"]["5526-9093"]

    db_session.add(
        Transaction(
            account_id=account.id,
            asset_id=etfs["360750"].id,
            transaction_date=datetime.date(2026, 12, 17),
            type="BUY",
            quantity=106.0,
            price=20000.0,
            total_amount=2120000.0,
            currency="KRW",
            source="AUTO_KIWOOM",
            external_id="0198060",
            memo="키움 자동저장 (체결)",
        )
    )
    db_session.commit()

    dup_item = _make_kt00015_domestic_trade_item(
        trde_dt="20261221",
        cntr_dt="20261217",
        trde_no="000000001",
        stk_cd="A360750",
        stk_nm="KODEX 미국S&P500",
        rmrk_nm="장내매수",
        qty="106",
        trde_amt="2120000",
    )
    mock_post.side_effect = _make_kt00015_mock_post([dup_item, dict(dup_item)])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 0
    assert result["synced_transactions"] == []
    assert db_session.query(Transaction).filter(Transaction.account_id == account.id).count() == 1


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_domestic_trade_excludes_proc_tm(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """소급 국내 주식 매매에서 야간 정산 배치 시각(proc_tm, prcsr=DAILY)은 traded_at에서 제외되어 날짜만 반환되는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    _seed_kodex_etfs(db_session)

    buy_item = _make_kt00015_domestic_trade_item(
        trde_dt="20261221",
        cntr_dt="20261217",
        trde_no="000000001",
        stk_cd="A360750",
        stk_nm="KODEX 미국S&P500",
        rmrk_nm="장내매수",
        qty="106",
        trde_amt="2120000",
        proc_tm="01:57:03",
    )
    buy_item["prcsr"] = "DAILY"

    sell_item = _make_kt00015_domestic_trade_item(
        trde_dt="20261222",
        cntr_dt="20261218",
        trde_no="000000002",
        stk_cd="A379810",
        stk_nm="KODEX 미국나스닥100TR",
        rmrk_nm="장내매도",
        qty="10",
        trde_amt="210000",
        proc_tm="02:05:45",
    )
    sell_item["prcsr"] = "DAILY"

    mock_post.side_effect = _make_kt00015_mock_post([buy_item, sell_item])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 2
    assert [(tx["asset_name"], tx["type"], tx["traded_at"]) for tx in result["synced_transactions"]] == [
        ("KODEX 미국S&P500", "BUY", "2026-12-17"),
        ("KODEX 미국나스닥100TR", "SELL", "2026-12-18"),
    ]


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_domestic_trade_uses_trde_tm_or_cntr_tm(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """소급 국내 매매에서 trde_tm → cntr_tm 순으로 유효 시각이 반영되고, 모두 무효면 proc_tm 없이 날짜만 반환되는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    _seed_kodex_etfs(db_session)

    # 1) trde_tm, cntr_tm, proc_tm 모두 존재 -> trde_tm 우선
    with_trde_tm = _make_kt00015_domestic_trade_item(
        trde_dt="20261221",
        cntr_dt="20261217",
        trde_no="000000001",
        stk_cd="A360750",
        stk_nm="KODEX 미국S&P500",
        rmrk_nm="장내매수",
        qty="10",
        trde_amt="200000",
        proc_tm="01:57:03",
    )
    with_trde_tm["trde_tm"] = "10:15:30"
    with_trde_tm["cntr_tm"] = "14:20:00"

    # 2) trde_tm 공백, cntr_tm 유효 -> cntr_tm 반영
    with_cntr_tm = _make_kt00015_domestic_trade_item(
        trde_dt="20261222",
        cntr_dt="20261218",
        trde_no="000000002",
        stk_cd="A379810",
        stk_nm="KODEX 미국나스닥100TR",
        rmrk_nm="장내매수",
        qty="5",
        trde_amt="105000",
        proc_tm="01:57:03",
    )
    with_cntr_tm["trde_tm"] = "   "
    with_cntr_tm["cntr_tm"] = "14:20:45"

    # 3) trde_tm, cntr_tm 모두 자정 더미값 -> proc_tm 제외하고 날짜만 반환
    with_dummy_times = _make_kt00015_domestic_trade_item(
        trde_dt="20261223",
        cntr_dt="20261219",
        trde_no="000000003",
        stk_cd="A237350",
        stk_nm="KODEX 코스피100",
        rmrk_nm="장내매수",
        qty="3",
        trde_amt="46000",
        proc_tm="01:57:03",
    )
    with_dummy_times["trde_tm"] = "00:00:00"
    with_dummy_times["cntr_tm"] = "000000"

    mock_post.side_effect = _make_kt00015_mock_post([with_trde_tm, with_cntr_tm, with_dummy_times])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 3
    assert [(tx["asset_name"], tx["traded_at"]) for tx in result["synced_transactions"]] == [
        ("KODEX 미국S&P500", "2026-12-17 10:15"),
        ("KODEX 미국나스닥100TR", "2026-12-18 14:20"),
        ("KODEX 코스피100", "2026-12-19"),
    ]


@pytest.mark.asyncio
@patch("src.backend.services.kiwoom_sync_service.KiwoomAuthManager")
@patch("httpx.AsyncClient.post")
async def test_sync_retroactive_ledger_keeps_proc_tm_for_non_trade_entries(
    mock_post,
    mock_auth_class,
    db_session: Session,
    setup_test_data,
):
    """동일 소급 원장 배치에서 국내 매매는 proc_tm을 제외하고 분배금·배당세·환전은 proc_tm을 유지하는지 검증합니다."""
    _make_single_account_auth(mock_auth_class)
    _seed_kodex_etfs(db_session)
    _seed_tiger_usd_bond_etf(db_session)

    trade_item = _make_kt00015_domestic_trade_item(
        trde_dt="20261221",
        cntr_dt="20261217",
        trde_no="000000001",
        stk_cd="A360750",
        stk_nm="KODEX 미국S&P500",
        rmrk_nm="장내매수",
        qty="10",
        trde_amt="200000",
        proc_tm="01:57:03",
    )
    trade_item["prcsr"] = "DAILY"

    mock_post.side_effect = _make_kt00015_mock_post([
        trade_item,
        {
            "trde_dt": "20261202",
            "trde_no": "000000007",
            "rmrk_nm": "수익분배금입금",
            "stk_cd": "A329750",
            "stk_nm": "TIGER 미국달러단기채권액티브",
            "crnc_cd": "KRW",
            "trde_amt": "425200",
            "fc_trde_amt": "0.00",
            "incm_resi_tax": "0",
            "proc_tm": "11:50:26",
        },
        {
            "trde_dt": "20261201",
            "trde_no": "000000005",
            "rmrk_nm": "해외배당세출금",
            "stk_cd": "AAPL",
            "stk_nm": "Apple",
            "crnc_cd": "KRW",
            "fc_trde_amt": "0.00",
            "trde_amt": "17610",
            "proc_tm": "08:31:00",
        },
        {
            "trde_dt": "20261203",
            "trde_no": "000000010",
            "rmrk_nm": "외화매도환전",
            "trde_kind_nm": "환전",
            "io_tp_nm": "외화매도",
            "crnc_cd": "USD",
            "trde_amt": "1400000",
            "fc_trde_amt": "1000.00",
            "trde_unit": "1,400.00",
            "proc_tm": "10:30:00",
        },
    ])

    service = KiwoomTransactionService()
    result = await service.sync_transactions(db_session, days=30)

    assert result["status"] == "success"
    assert result["success_count"] == 4
    assert [(tx["type"], tx["traded_at"]) for tx in result["synced_transactions"]] == [
        ("BUY", "2026-12-17"),
        ("INTEREST", "2026-12-02 11:50"),
        ("TAX", "2026-12-01 08:31"),
        ("EXCHANGE", "2026-12-03 10:30"),
    ]
