# -*- coding: utf-8 -*-
"""키움증권 REST API를 통해 거래내역 및 체결내역을 동기화하는 서비스 모듈입니다."""

import asyncio
import logging
import datetime
import re
from typing import NamedTuple
import httpx
from sqlalchemy.orm import Session
from ..models import Account, Asset, Transaction
from src.kiwoom.auth import KiwoomAuthManager
from src.kiwoom.client import AsyncKiwoomClient

logger = logging.getLogger("KiwoomTransactionService")

# 키움 REST API 초당 호출 제한(429) 회피를 위한 연속 요청 간 기본 지연 시간(초)
KIWOOM_API_REQUEST_DELAY_SEC = 0.25

# 미국 주식은 한국 시간 기준 야간(22:30~익일 06:00)에 장이 열리므로 실시간 당일 동기화 시 전일(T-1) 및 당일(T) 2일치 오프셋을 순회
OVERSEAS_REALTIME_DAY_OFFSETS = [1, 0]

# 종합원장 소급 매매 파싱 시 제외할 해외 거래소 식별 키워드
_FOREIGN_EXCHANGE_KEYWORDS = ("미국", "해외", "나스닥", "뉴욕", "아멕스", "NYSE", "NASDAQ", "AMEX")


def _safe_float(val, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default

def _parse_traded_at(
    date_obj_or_str: datetime.date | datetime.datetime | str,
    time_str: str | None = None
) -> str:
    """날짜 객체/문자열과 체결 시각 문자열을 조합하여 YYYY-MM-DD HH:MM 또는 YYYY-MM-DD 포맷을 반환합니다.

    Args:
        date_obj_or_str (datetime.date | datetime.datetime | str): 거래일자 객체 또는 YYYYMMDD/YYYY-MM-DD 문자열
        time_str (str | None, optional): 체결시각 문자열 (예: "143015", "93000", "1430"). 기본값 None.

    Returns:
        str: 포맷팅된 거래일시 문자열 (예: "2026-08-03 14:30" 또는 "2026-08-03")
    """
    if isinstance(date_obj_or_str, (datetime.date, datetime.datetime)):
        formatted_date = date_obj_or_str.strftime("%Y-%m-%d")
    else:
        raw_date_str = str(date_obj_or_str).replace("-", "").strip()
        if len(raw_date_str) == 8:
            formatted_date = f"{raw_date_str[:4]}-{raw_date_str[4:6]}-{raw_date_str[6:8]}"
        else:
            formatted_date = str(date_obj_or_str)

    if time_str:
        raw_time_str = str(time_str).strip().replace(":", "")
        if raw_time_str:
            if len(raw_time_str) == 5:
                raw_time_str = raw_time_str.zfill(6)
            elif len(raw_time_str) == 3:
                raw_time_str = raw_time_str.zfill(4)
            if len(raw_time_str) >= 4:
                hour_str = raw_time_str[:2]
                minute_str = raw_time_str[2:4]
                if hour_str != "00" or minute_str != "00":
                    return f"{formatted_date} {hour_str}:{minute_str}"
    return formatted_date


def _select_ledger_time(tx: dict, include_proc_tm: bool = True) -> str | None:
    """종합원장(kt00015) 항목에서 trde_tm → cntr_tm(→ 선택적으로 proc_tm) 순으로 유효한 시각 문자열을 선택합니다.

    공백 문자열이나 자정 더미값("000000", "00:00:00" 등)은 무효로 간주해 다음 후보로 폴백합니다.

    Args:
        tx (dict): kt00015 응답 단일 항목 딕셔너리.
        include_proc_tm (bool, optional): proc_tm 처리시각 폴백 허용 여부. 기본값 True.

    Returns:
        str | None: 첫 번째 유효 시각 문자열. 없으면 None.
    """
    fields = ("trde_tm", "cntr_tm", "proc_tm") if include_proc_tm else ("trde_tm", "cntr_tm")
    probe_date = datetime.date(2000, 1, 1)
    for field in fields:
        candidate = tx.get(field)
        if candidate and " " in _parse_traded_at(probe_date, candidate):
            return str(candidate)
    return None

def normalize_ticker(ticker: str | None) -> str | None:
    """국내 주식 종목코드에 붙은 'A' 접두사(예: A000660)를 제거하여 정제합니다.

    Args:
        ticker (str | None): 정제할 티커 종목코드

    Returns:
        str | None: 정제된 6자리 숫자 종목코드 또는 원본 티커
    """
    if not ticker:
        return ticker
    return re.sub(r"^A(\d{6})$", r"\1", ticker)


def _format_ledger_external_id(raw_ext_id: str | int | None, dt_str: str) -> str | None:
    """종합원장(kt00015) 수집 항목의 external_id를 {trde_dt}_{raw_id} 규격으로 포맷팅합니다.

    Args:
        raw_ext_id (str | int | None): API 원본 일련번호 또는 거래번호
        dt_str (str): YYYYMMDD 형태의 거래일자 문자열

    Returns:
        str | None: 포맷팅된 외부 식별자 (예: "20260910_000000002") 또는 None
    """
    if not raw_ext_id:
        return None
    raw_str = str(raw_ext_id).strip()
    if not raw_str:
        return None
    return raw_str if raw_str.startswith(f"{dt_str}_") else f"{dt_str}_{raw_str}"


def _get_candidate_external_ids(ext_id: str | None, tx_date: datetime.date) -> set[str]:
    """신규 포맷({YYYYMMDD}_{ID})과 레거시 ID 간의 상호 매칭을 위한 후보 식별자 세트를 반환합니다.

    Args:
        ext_id (str | None): 비교 대상 외부 식별자
        tx_date (datetime.date): 거래 일자 객체

    Returns:
        set[str]: 레거시 및 신규 규격이 포함된 식별자 세트
    """
    if not ext_id:
        return set()
    dt_prefix = tx_date.strftime("%Y%m%d")
    candidates = {ext_id}
    if "_" in ext_id:
        candidates.add(ext_id.split("_", 1)[1])
    else:
        candidates.add(f"{dt_prefix}_{ext_id}")
    return candidates


def _is_ledger_external_id(ext_id: str | None) -> bool:
    """external_id가 종합원장(kt00015) 규격({YYYYMMDD}_...)인지 판별합니다.

    Args:
        ext_id (str | None): 판별할 외부 식별자 문자열.

    Returns:
        bool: 8자리 날짜와 밑줄 접두사(예: "20261221_000000001")로 시작하면 True, 주문번호나 None이면 False.
    """
    return bool(ext_id and re.match(r"^\d{8}_", ext_id))


class _LedgerTradeGroupKey(NamedTuple):
    """소급 국내 매매 교차 중복 판별 그룹 키."""

    asset_id: int
    tx_date: datetime.date
    tx_type: str


class _LedgerTradeCandidate(NamedTuple):
    """교차 중복 판별 대상 소급 국내 매매 후보."""

    index: int
    quantity: float
    total_amount: float


def _find_cross_source_duplicate_indices(
    db: Session,
    account_id: int,
    raw_transactions: list[dict],
) -> set[int]:
    """소급 국내 매매(kt00015) 중 기존 당일 체결(ka10076)과 교차 중복되는 항목의 인덱스를 반환합니다.

    1단계로 배치 내 중복 및 DB에 이미 존재하는 원장 external_id 항목을 선제외하고,
    2단계로 미매칭 소급 국내 매매(BUY/SELL, KRW)를 (계좌, 자산, 체결일, 거래유형) 단위로 그룹화해
    기존 AUTO_KIWOOM 비원장 체결 수량과 비교합니다.

    Args:
        db (Session): SQLAlchemy 데이터베이스 세션.
        account_id (int): 동기화 대상 계좌 ID.
        raw_transactions (list[dict]): 파싱된 거래 후보 목록.

    Returns:
        set[int]: 선필터링 또는 교차 중복으로 스킵할 raw_transactions 인덱스 집합.
    """
    skip_indices: set[int] = set()
    seen_ext_ids: set[str] = set()
    asset_cache: dict[str, Asset | None] = {}
    grouped_candidates: dict[_LedgerTradeGroupKey, list[_LedgerTradeCandidate]] = {}

    for idx, tx_data in enumerate(raw_transactions):
        ext_id = tx_data.get("external_id")
        if ext_id:
            if ext_id in seen_ext_ids:
                continue
            seen_ext_ids.add(ext_id)

        if not tx_data.get("is_retroactive_domestic_ledger"):
            continue
        if tx_data.get("type") not in ("BUY", "SELL"):
            continue
        if tx_data.get("currency", "KRW") != "KRW":
            continue

        ticker = normalize_ticker(tx_data.get("ticker"))
        if not ticker:
            continue

        if ticker not in asset_cache:
            asset_cache[ticker] = db.query(Asset).filter(Asset.ticker == ticker).first()
        asset = asset_cache[ticker]
        if not asset or asset.country == "US":
            continue

        tx_date = tx_data["date"]
        if ext_id and _find_existing_by_external_id(db, account_id, asset.id, tx_date, ext_id):
            skip_indices.add(idx)
            continue

        qty = tx_data["quantity"]
        total_amt = tx_data.get("total_amount")
        if total_amt is None:
            total_amt = qty * tx_data["price"]
        group_key = _LedgerTradeGroupKey(asset.id, tx_date, tx_data["type"])
        grouped_candidates.setdefault(group_key, []).append(
            _LedgerTradeCandidate(idx, qty, total_amt)
        )

    for group_key, items in grouped_candidates.items():
        db_auto_txs = db.query(Transaction).filter(
            Transaction.account_id == account_id,
            Transaction.asset_id == group_key.asset_id,
            Transaction.transaction_date == group_key.tx_date,
            Transaction.type == group_key.tx_type,
            Transaction.currency == "KRW",
            Transaction.source == "AUTO_KIWOOM",
        ).all()
        existing_exec_txs = [
            tx for tx in db_auto_txs if not _is_ledger_external_id(tx.external_id)
        ]
        existing_exec_qty = sum(tx.quantity for tx in existing_exec_txs)
        if existing_exec_qty <= 0:
            continue

        remaining_ledger_qty = sum(item.quantity for item in items)
        if existing_exec_qty >= remaining_ledger_qty:
            for item in items:
                skip_indices.add(item.index)
            logger.info(
                f"소급 국내 매매 교차 중복 차단(그룹 일괄 스킵): asset_id={group_key.asset_id}, "
                f"date={group_key.tx_date}, type={group_key.tx_type}, existing_exec_qty={existing_exec_qty}, "
                f"remaining_ledger_qty={remaining_ledger_qty}"
            )
            continue

        exec_pool = list(existing_exec_txs)
        for item in items:
            match_idx = next(
                (
                    pool_idx for pool_idx, ex in enumerate(exec_pool)
                    if ex.quantity == item.quantity and ex.total_amount == item.total_amount
                ),
                None,
            )
            if match_idx is not None:
                exec_pool.pop(match_idx)
                skip_indices.add(item.index)
                logger.info(
                    f"소급 국내 매매 교차 중복 차단(부분 반영 1:1 소비): asset_id={group_key.asset_id}, "
                    f"date={group_key.tx_date}, type={group_key.tx_type}, qty={item.quantity}, "
                    f"total_amount={item.total_amount}"
                )

    return skip_indices


def _find_existing_by_external_id(
    db: Session,
    account_id: int,
    asset_id: int,
    tx_date: datetime.date,
    ext_id: str,
    tx_type: str | None = None,
) -> Transaction | None:
    """신규·레거시 external_id 후보군으로 기존 거래를 조회합니다.

    Args:
        db (Session): SQLAlchemy 데이터베이스 세션.
        account_id (int): 계좌 ID.
        asset_id (int): 자산 ID.
        tx_date (datetime.date): 거래 일자.
        ext_id (str): 기준 external_id 문자열.
        tx_type (str | None, optional): 거래 유형 필터 (지정 시 해당 유형만 조회). 기본값 None.

    Returns:
        Transaction | None: 매칭된 기존 거래 객체 또는 None.
    """
    candidate_ids = _get_candidate_external_ids(ext_id, tx_date)
    query = db.query(Transaction).filter(
        Transaction.account_id == account_id,
        Transaction.asset_id == asset_id,
        Transaction.transaction_date == tx_date,
        Transaction.external_id.in_(candidate_ids),
    )
    if tx_type is not None:
        query = query.filter(Transaction.type == tx_type)
    return query.first()


def _is_valid_domestic_ledger_trade(
    trde_amt: float,
    fc_trde_amt: float,
    stex_nm: str,
    stk_cd: str | None
) -> bool:
    """종합원장(kt00015) 매매 거래가 정상 국내 주식 매매인지 검증합니다.

    다음 조건 중 하나라도 해당하면 해외주식 매매이거나 비정상 데이터로 판단하여 제외(False 반환)합니다:
    1) 원화 거래금액(trde_amt) <= 0
    2) 외화 거래금액(fc_trde_amt) > 0
    3) 거래소명(stex_nm)이 '미국' 또는 해외 거래소인 경우
    4) 종목코드(stk_cd)가 표준 6자리 숫자가 아닌 경우

    Args:
        trde_amt (float): 원화 거래금액
        fc_trde_amt (float): 외화 거래금액
        stex_nm (str): 거래소명 (예: 'KRX', '미국' 등)
        stk_cd (str | None): 종목코드 (예: '005930', 'VOO')

    Returns:
        bool: 정상 국내 주식 매매 거래 여부
    """
    if trde_amt <= 0:
        return False
    if fc_trde_amt > 0:
        return False

    stex_upper = stex_nm.upper()
    if any(keyword.upper() in stex_upper for keyword in _FOREIGN_EXCHANGE_KEYWORDS):
        return False

    clean_ticker = normalize_ticker(stk_cd)
    if not clean_ticker or not re.match(r"^\d{6}$", clean_ticker):
        return False

    return True


class KiwoomTransactionService:
    """키움증권 계좌의 당일 체결 내역 및 배당금 입금 내역을 DB에 자동 저장하는 서비스 클래스입니다.

    이 클래원은 키움증권 REST API를 호출하여 최신 거래(매수/매도/배당) 내역을 수집하고,
    DB의 자산 정보 유효성 검증 및 중복 적재 방지 처리를 수행합니다.
    """

    def __init__(self, request_delay: float = KIWOOM_API_REQUEST_DELAY_SEC):
        """KiwoomTransactionService 인스턴스를 초기화합니다.

        Args:
            request_delay: 연속 API 호출 사이의 스로틀링 지연 시간(초). 기본값 0.25초.
        """
        self.auth_manager = KiwoomAuthManager()
        self.base_url = self.auth_manager.base_url if self.auth_manager.base_url else "https://api.kiwoom.com"
        self.request_delay = request_delay

    async def _throttle(self) -> None:
        """연속적인 키움 REST API 호출 사이에 지연을 두어 Rate Limit(429) 발생을 방지합니다."""
        if self.request_delay > 0:
            await asyncio.sleep(self.request_delay)

    async def sync_transactions(self, db: Session, days: int = 7) -> dict:
        """키움증권 Open API를 통해 거래내역 및 체결내역을 동기화하여 DB에 저장합니다.

        설정된 모든 활성화 키움증권 계좌를 루프 돌며 각각 동기화를 수행합니다.

        Args:
            db (Session): SQLAlchemy 데이터베이스 세션
            days (int): 조회할 기간 범위 (기본값 7일). 1인 경우 실시간 당일 조회를 처리합니다.

        Returns:
            dict: 동기화 결과를 담은 딕셔너리. (성공 건수, 보류 건수, 상세 내역 등)
        """
        logger.info(f"키움증권 거래내역 동기화 프로세스 시작 (조회일수: {days})...")

        # 1. DB에서 활성화된 키움증권 계좌 목록 획득
        accounts = db.query(Account).filter(Account.provider == "키움증권", Account.is_active == True).all()
        if not accounts:
            logger.error("활성화된 키움증권 계좌를 DB에서 찾을 수 없습니다.")
            return {
                "status": "error",
                "message": "활성화된 키움증권 계좌가 존재하지 않습니다."
            }

        total_success_count = 0
        synced_list = []
        unregistered_list = []
        failed_accounts_list = []

        today_str = datetime.date.today().strftime("%Y%m%d")
        start_date_str = (datetime.date.today() - datetime.timedelta(days=days - 1)).strftime("%Y%m%d")

        has_called_api = False
        async with httpx.AsyncClient() as http_client:
            for account in accounts:
                if isinstance(self.auth_manager.accounts_config, dict) and self.auth_manager.accounts_config:
                    if account.name not in self.auth_manager.accounts_config:
                        logger.info(f"계좌 {account.name}은(는) settings.toml에 설정 정보가 없어 자동동기화 대상에서 제외(스킵)합니다.")
                        continue

                if has_called_api:
                    await self._throttle()
                has_called_api = True

                logger.info(f"계좌 동기화 시작: {account.name} (ID: {account.id})")
                try:
                    # 해당 계좌에 대응하는 토큰 발급
                    token = await self.auth_manager.get_valid_token(account.name)
                except Exception as e:
                    logger.error(f"계좌 {account.name} 인증 토큰 획득 실패 (동기화 생략): {e}")
                    failed_accounts_list.append({
                        "account_name": account.name,
                        "error": str(e)
                    })
                    continue

                raw_transactions = []

                try:
                    # ... 데이터 수집 및 DB 저장 로직 ...
                    if days == 1:
                        # 당일 동기화 (체결요청 + 당일 배당금)
                        domestic_executions = await self._fetch_domestic_executions(token, client=http_client)
                        for exe in domestic_executions:
                            ext_id = exe.get("ord_no") or exe.get("cntr_no")
                            tm_str = exe.get("cntr_tm") or exe.get("trde_tm") or exe.get("ord_tm")
                            raw_transactions.append({
                                "date": datetime.date.today(),
                                "traded_at": _parse_traded_at(datetime.date.today(), tm_str),
                                "ticker": exe.get("stk_cd"),
                                "name": exe.get("stk_nm"),
                                "type": "BUY" if "매수" in exe.get("io_tp_nm", "") else "SELL",
                                "quantity": _safe_float(exe.get("cntr_qty")),
                                "price": _safe_float(exe.get("cntr_pric")),
                                "currency": "KRW",
                                "external_id": str(ext_id) if ext_id else None,
                                "memo": f"키움 자동저장 (체결)"
                            })

                        # 미국 주식은 시차(한국 밤~익일 새벽)를 고려하여 어제(T-1)와 오늘(T) 2일치를 조회
                        for d_offset in OVERSEAS_REALTIME_DAY_OFFSETS:
                            await self._throttle()
                            dt_obj = datetime.date.today() - datetime.timedelta(days=d_offset)
                            dt_str = dt_obj.strftime("%Y%m%d")
                            overseas_executions = await self._fetch_overseas_executions(token, target_date=dt_str, client=http_client)
                            for exe in overseas_executions:
                                qty = _safe_float(exe.get("cntr_qty"))
                                if qty <= 0:
                                    continue
                                slby_nm = exe.get("slby_tp_nm") or exe.get("io_tp_nm") or ""
                                slby_tp = str(exe.get("slby_tp", ""))
                                is_buy = "매수" in slby_nm or slby_tp == "2"
                                price_val = _safe_float(exe.get("cntr_uv") or exe.get("cntr_pric"))
                                ext_id = exe.get("ord_no") or exe.get("cntr_no")
                                tm_str = exe.get("cntr_tm") or exe.get("trde_tm") or exe.get("ord_tm")

                                raw_transactions.append({
                                    "date": dt_obj,
                                    "traded_at": _parse_traded_at(dt_obj, tm_str),
                                    "ticker": exe.get("stk_cd"),
                                    "name": exe.get("frgn_stk_nm") or exe.get("stk_nm"),
                                    "type": "BUY" if is_buy else "SELL",
                                    "quantity": qty,
                                    "price": price_val,
                                    "total_amount": qty * price_val,
                                    "currency": "USD",
                                    "external_id": str(ext_id) if ext_id else None,
                                    "memo": f"키움 자동저장 (해외체결)"
                                })

                        await self._throttle()
                        daily_ledger = await self._fetch_comprehensive_ledger(token, today_str, today_str, client=http_client)
                        raw_transactions.extend(self._parse_ledger_entries(daily_ledger, is_retroactive=False))
                    else:
                        ledger_data = await self._fetch_comprehensive_ledger(token, start_date_str, today_str, client=http_client)
                        raw_transactions.extend(self._parse_ledger_entries(ledger_data, is_retroactive=True))

                        for d in range(days):
                            await self._throttle()
                            dt_obj = datetime.date.today() - datetime.timedelta(days=d)
                            dt_str = dt_obj.strftime("%Y%m%d")
                            overseas_exes = await self._fetch_overseas_executions(token, target_date=dt_str, client=http_client)
                            for exe in overseas_exes:
                                qty = _safe_float(exe.get("cntr_qty"))
                                if qty <= 0:
                                    continue
                                slby_nm = exe.get("slby_tp_nm") or exe.get("io_tp_nm") or ""
                                slby_tp = str(exe.get("slby_tp", ""))
                                is_buy = "매수" in slby_nm or slby_tp == "2"
                                price_val = _safe_float(exe.get("cntr_uv") or exe.get("cntr_pric"))
                                ext_id = exe.get("ord_no") or exe.get("cntr_no")
                                tm_str = exe.get("cntr_tm") or exe.get("trde_tm") or exe.get("ord_tm")

                                raw_transactions.append({
                                    "date": dt_obj,
                                    "traded_at": _parse_traded_at(dt_obj, tm_str),
                                    "ticker": exe.get("stk_cd"),
                                    "name": exe.get("frgn_stk_nm") or exe.get("stk_nm"),
                                    "type": "BUY" if is_buy else "SELL",
                                    "quantity": qty,
                                    "price": price_val,
                                    "total_amount": qty * price_val,
                                    "currency": "USD",
                                    "external_id": str(ext_id) if ext_id else None,
                                    "memo": f"키움 자동저장 (해외체결 소급)"
                                })

                    # 소급 국내 매매 교차 중복 사전 판별 (1단계 external_id 선필터링 + 2단계 그룹 합계/1:1 소비 가드)
                    cross_source_skip_indices = _find_cross_source_duplicate_indices(
                        db, account.id, raw_transactions
                    )

                    # DB 적재 및 검증 처리
                    success_count = 0
                    seen_ext_ids = set()
                    # 기존 DB에 이미 존재해 스킵된 부모 INTEREST와 이번 배치에서 적재·매칭된 부모 INTEREST를 추적해
                    # 과거 배당 소급 조회 시 파생 TAX 이중 차감을 방지합니다.
                    skipped_parent_ext_ids = set()
                    handled_parent_ext_ids = set()
                    for idx, tx_data in enumerate(raw_transactions):
                        ext_id = tx_data.get("external_id")
                        if ext_id:
                            if ext_id in seen_ext_ids:
                                logger.info(f"배치 내 중복 체결번호 스킵: {ext_id}")
                                continue
                            seen_ext_ids.add(ext_id)

                        if idx in cross_source_skip_indices:
                            continue

                        if tx_data["type"] == "EXCHANGE":
                            if self._sync_exchange_transaction(db, account, tx_data, unregistered_list, synced_list):
                                success_count += 1
                            continue

                        ticker = normalize_ticker(tx_data.get("ticker"))
                        if not ticker:
                            continue

                        asset = db.query(Asset).filter(Asset.ticker == ticker).first()
                        if not asset:
                            unregistered_list.append({
                                "ticker": ticker,
                                "name": tx_data["name"],
                                "type": tx_data["type"],
                                "quantity": tx_data["quantity"],
                                "price": tx_data["price"],
                                "total_amount": tx_data.get("total_amount", tx_data["price"]),
                                "currency": tx_data.get("currency", "USD" if asset and asset.country == "US" else "KRW"),
                                "traded_at": tx_data.get("traded_at")
                            })
                            logger.warning(f"미등록 자산 발견으로 저장 생략: {ticker} ({tx_data['name']})")
                            continue

                        if asset.country == "US" and tx_data["type"] not in ["TAX"]:
                            tx_data["currency"] = "USD"

                        total_amt = tx_data.get("total_amount")
                        if total_amt is None:
                            total_amt = tx_data["quantity"] * tx_data["price"] if tx_data["type"] in ["BUY", "SELL"] else tx_data["price"]

                        parent_ext_id = tx_data.get("parent_external_id")
                        if parent_ext_id:
                            if parent_ext_id in skipped_parent_ext_ids:
                                logger.info(
                                    f"부모 배당·분배금({parent_ext_id})이 이미 존재하여 스킵되었으므로 파생 배당세 저장 스킵: {asset.name} ({ext_id})"
                                )
                                continue
                            if parent_ext_id not in handled_parent_ext_ids and _find_existing_by_external_id(
                                db, account.id, asset.id, tx_data["date"], parent_ext_id, tx_type="INTEREST"
                            ):
                                logger.info(
                                    f"DB에 부모 배당·분배금({parent_ext_id})이 이미 존재하므로 파생 배당세 저장 스킵: {asset.name} ({ext_id})"
                                )
                                continue

                        # 1) 동일 체결번호(external_id)가 이미 DB에 존재하는 경우 -> 100% 중복 스킵
                        if ext_id:
                            exists_by_ext_id = _find_existing_by_external_id(
                                db, account.id, asset.id, tx_data["date"], ext_id
                            )
                            if exists_by_ext_id:
                                if tx_data["type"] == "INTEREST" and exists_by_ext_id.type == "INTEREST":
                                    skipped_parent_ext_ids.add(ext_id)
                                logger.info(f"이미 존재(체결번호 중복)하여 저장 스킵: {asset.name} ({ext_id})")
                                continue

                        # 2) 수동 입력 거래중 1:1 매칭 가능한 건(external_id가 NULL인 MANUAL 거래) 찾기
                        manual_candidates = db.query(Transaction).filter(
                            Transaction.account_id == account.id,
                            Transaction.asset_id == asset.id,
                            Transaction.transaction_date == tx_data["date"],
                            Transaction.type == tx_data["type"],
                            Transaction.source == "MANUAL",
                            Transaction.external_id.is_(None)
                        ).all()

                        manual_tx = next(
                            (
                                m for m in manual_candidates
                                if m.quantity == tx_data["quantity"]
                                and m.price == tx_data["price"]
                                and m.total_amount == total_amt
                            ),
                            None
                        )

                        if manual_tx:
                            manual_tx.external_id = ext_id
                            manual_tx.source = "AUTO_KIWOOM"
                            if tx_data["type"] == "INTEREST" and ext_id:
                                handled_parent_ext_ids.add(ext_id)
                            success_count += 1
                            synced_list.append({
                                "type": tx_data["type"],
                                "asset_name": asset.name,
                                "quantity": tx_data["quantity"],
                                "price": tx_data["price"],
                                "total_amount": total_amt,
                                "currency": tx_data["currency"],
                                "is_manual_matched": True,
                                "traded_at": tx_data.get("traded_at")
                            })
                            logger.info(f"기존 수동 거래와 키움 체결 매칭 완료: {asset.name} ({ext_id})")
                            continue

                        # 3) external_id도 없고 수동 거래 매칭 대상도 없는 경우: 단순 중복 체크
                        if not ext_id:
                            exists_legacy = db.query(Transaction).filter(
                                Transaction.account_id == account.id,
                                Transaction.asset_id == asset.id,
                                Transaction.transaction_date == tx_data["date"],
                                Transaction.type == tx_data["type"],
                                Transaction.quantity == tx_data["quantity"],
                                Transaction.price == tx_data["price"],
                                Transaction.total_amount == total_amt
                            ).first()
                            if exists_legacy:
                                logger.info(f"이미 존재하는 거래내역으로 저장 스킵: {asset.name} ({tx_data['date']})")
                                continue

                        # 4) 신규 거래 적재(Insert)
                        new_tx = Transaction(
                            account_id=account.id,
                            asset_id=asset.id,
                            transaction_date=tx_data["date"],
                            type=tx_data["type"],
                            quantity=tx_data["quantity"],
                            price=tx_data["price"],
                            total_amount=total_amt,
                            currency=tx_data["currency"],
                            memo=tx_data["memo"],
                            source="AUTO_KIWOOM",
                            external_id=ext_id
                        )
                        db.add(new_tx)
                        if tx_data["type"] == "INTEREST" and ext_id:
                            handled_parent_ext_ids.add(ext_id)
                        success_count += 1
                        synced_list.append({
                            "type": tx_data["type"],
                            "asset_name": asset.name,
                            "quantity": tx_data["quantity"],
                            "price": tx_data["price"],
                            "total_amount": total_amt,
                            "currency": tx_data["currency"],
                            "is_manual_matched": False,
                            "traded_at": tx_data.get("traded_at")
                        })

                    if success_count > 0:
                        db.commit()
                        logger.info(f"계좌 {account.name} 동기화 성공: {success_count}건 저장 완료.")
                        total_success_count += success_count

                except Exception as e:
                    db.rollback()
                    logger.error(f"계좌 {account.name} 동기화 처리 중 예외 발생 (스킵): {str(e)}")
                    failed_accounts_list.append({
                        "account_name": account.name,
                        "error": str(e)
                    })
                    continue

        return {
            "status": "success",
            "success_count": total_success_count,
            "pending_count": len(unregistered_list),
            "synced_transactions": synced_list,
            "unregistered_assets": unregistered_list,
            "failed_accounts": failed_accounts_list
        }

    def _sync_exchange_transaction(
        self,
        db: Session,
        account: Account,
        tx_data: dict,
        unregistered_list: list,
        synced_list: list
    ) -> bool:
        """개별 환전(EXCHANGE) 트랜잭션의 유효성 검증, 중복 검사 및 DB 저장을 처리합니다.

        Args:
            db (Session): SQLAlchemy 세션
            account (Account): 동기화 대상 계좌
            tx_data (dict): 파싱된 환전 거래 딕셔너리
            unregistered_list (list): 미등록 자산 목록 누적 리스트
            synced_list (list): 동기화 성공 내역 누적 리스트

        Returns:
            bool: 신규 적재 또는 기존 수동 거래 매칭 성공 여부
        """
        source_ticker = normalize_ticker(tx_data.get("source_ticker"))
        target_ticker = normalize_ticker(tx_data.get("target_ticker"))
        source_asset = db.query(Asset).filter(Asset.ticker == source_ticker).first()
        target_asset = db.query(Asset).filter(Asset.ticker == target_ticker).first()

        if not source_asset or not target_asset:
            missing_name = source_ticker if not source_asset else target_ticker
            unregistered_list.append({
                "ticker": missing_name,
                "name": tx_data.get("name", "환전 예수금"),
                "type": "EXCHANGE",
                "quantity": tx_data["quantity"],
                "price": tx_data["price"],
                "total_amount": tx_data["total_amount"],
                "currency": tx_data["currency"],
                "traded_at": tx_data.get("traded_at")
            })
            logger.warning(f"환전 필수 현금 자산 미등록으로 저장 생략: {source_ticker} -> {target_ticker}")
            return False

        ext_id = tx_data.get("external_id")

        # 1) 동일 거래번호(external_id) 중복 체크
        if ext_id:
            candidate_ids = _get_candidate_external_ids(ext_id, tx_data["date"])
            exists_by_ext_id = db.query(Transaction).filter(
                Transaction.account_id == account.id,
                Transaction.type == "EXCHANGE",
                Transaction.transaction_date == tx_data["date"],
                Transaction.external_id.in_(candidate_ids)
            ).first()
            if exists_by_ext_id:
                logger.info(f"이미 존재(환전 거래번호 중복)하여 저장 스킵: {ext_id}")
                return False

        # 2) 수동 입력 환전 거래 중 1:1 매칭 가능한 건 찾기
        manual_candidates = db.query(Transaction).filter(
            Transaction.account_id == account.id,
            Transaction.asset_id == source_asset.id,
            Transaction.target_asset_id == target_asset.id,
            Transaction.transaction_date == tx_data["date"],
            Transaction.type == "EXCHANGE",
            Transaction.source == "MANUAL",
            Transaction.external_id.is_(None)
        ).all()

        manual_tx = next(
            (
                m for m in manual_candidates
                if abs(m.total_amount - tx_data["total_amount"]) < 10.0
                or abs(m.quantity - tx_data["quantity"]) < 0.01
            ),
            None
        )

        if manual_tx:
            manual_tx.external_id = ext_id
            manual_tx.source = "AUTO_KIWOOM"
            synced_list.append({
                "type": "EXCHANGE",
                "asset_name": f"{source_asset.name} ➔ {target_asset.name}",
                "quantity": tx_data["quantity"],
                "price": tx_data["price"],
                "total_amount": tx_data["total_amount"],
                "currency": tx_data["currency"],
                "is_manual_matched": True,
                "traded_at": tx_data.get("traded_at")
            })
            logger.info(f"기존 수동 환전 거래와 키움 체결 매칭 완료: {ext_id}")
            return True

        # 3) external_id 없고 수동 매칭 대상도 없는 경우 단순 중복 체크
        if not ext_id:
            exists_legacy = db.query(Transaction).filter(
                Transaction.account_id == account.id,
                Transaction.asset_id == source_asset.id,
                Transaction.target_asset_id == target_asset.id,
                Transaction.transaction_date == tx_data["date"],
                Transaction.type == "EXCHANGE",
                Transaction.quantity == tx_data["quantity"],
                Transaction.total_amount == tx_data["total_amount"]
            ).first()
            if exists_legacy:
                logger.info(f"이미 존재하는 환전 거래로 저장 스킵: {tx_data['date']}")
                return False

        # 4) 신규 환전 거래 생성
        new_tx = Transaction(
            account_id=account.id,
            asset_id=source_asset.id,
            target_asset_id=target_asset.id,
            transaction_date=tx_data["date"],
            type="EXCHANGE",
            quantity=tx_data["quantity"],
            price=tx_data["price"],
            total_amount=tx_data["total_amount"],
            currency=tx_data["currency"],
            exchange_rate=tx_data.get("exchange_rate"),
            memo=tx_data["memo"],
            source="AUTO_KIWOOM",
            external_id=ext_id
        )
        db.add(new_tx)
        synced_list.append({
            "type": "EXCHANGE",
            "asset_name": f"{source_asset.name} ➔ {target_asset.name}",
            "quantity": tx_data["quantity"],
            "price": tx_data["price"],
            "total_amount": tx_data["total_amount"],
            "currency": tx_data["currency"],
            "is_manual_matched": False,
            "traded_at": tx_data.get("traded_at")
        })
        return True

    def _parse_ledger_entries(self, ledger_entries: list, is_retroactive: bool = False) -> list:
        """종합거래내역(kt00015) 응답 리스트에서 배당금, 배당세, 소급매매 및 환전(정산 합산) 거래를 파싱합니다.

        Args:
            ledger_entries (list): kt00015 API 응답 trst_ovrl_trde_prps_array 리스트
            is_retroactive (bool): 소급 조회 여부 (소급일 때만 장내매수/매도 파싱)

        Returns:
            list: 정제된 raw_transaction 딕셔너리 리스트
        """
        raw_txs = []
        # 1. 일자별 환전정산 차액 맵 구축: {일자: 원화_차액} (입금은 차감 음수, 출금은 가산 양수)
        settlements = {}
        for tx in ledger_entries:
            rmrk = tx.get("rmrk_nm", "")
            if any(k in rmrk for k in ["환전정산", "정산입금", "정산출금"]):
                dt_str = tx.get("trde_dt")
                if not dt_str:
                    continue
                trde_dt = datetime.datetime.strptime(dt_str, "%Y%m%d").date()
                amt = _safe_float(tx.get("trde_amt") or tx.get("exct_amt"))
                io_tp_nm = tx.get("io_tp_nm", "")
                is_deposit = "입금" in io_tp_nm or "입금" in rmrk
                diff = -amt if is_deposit else amt
                settlements[trde_dt] = settlements.get(trde_dt, 0.0) + diff

        # 2. 거래 항목별 파싱
        for tx in ledger_entries:
            rmrk = tx.get("rmrk_nm", "")
            trde_kind = tx.get("trde_kind_nm", "")
            io_tp_nm = tx.get("io_tp_nm", "")
            dt_str = tx.get("trde_dt")
            if not dt_str:
                continue
            trde_dt = datetime.datetime.strptime(dt_str, "%Y%m%d").date()
            ext_id = _format_ledger_external_id(tx.get("seq") or tx.get("trde_no"), dt_str)
            tm_str = _select_ledger_time(tx)
            stk_cd = tx.get("stk_cd")

            # A. 배당금·분배금 (환전/정산 키워드 제외)
            if any(k in rmrk for k in ("배당금", "분배금")) and not any(k in rmrk for k in ["환전", "정산"]):
                fc_amt = _safe_float(tx.get("fc_exct_amt")) or _safe_float(tx.get("fc_trde_amt"))
                div_amt = fc_amt if fc_amt > 0 else _safe_float(tx.get("trde_amt"))
                label = "분배금" if "분배금" in rmrk else "배당금"
                memo_str = f"키움 자동저장 (소급 {label})" if is_retroactive else f"키움 자동저장 ({label})"
                traded_at = _parse_traded_at(trde_dt, tm_str)
                parent_ext_id = str(ext_id) if ext_id else None
                raw_txs.append({
                    "date": trde_dt,
                    "traded_at": traded_at,
                    "ticker": stk_cd,
                    "name": tx.get("stk_nm", "배당금 입금"),
                    "type": "INTEREST",
                    "quantity": 0.0,
                    "price": 0.0,
                    "total_amount": div_amt,
                    "currency": tx.get("crnc_cd") or "KRW",
                    "external_id": parent_ext_id,
                    "memo": memo_str
                })
                # 국내 원화 배당·분배금(fc_amt <= 0)은 원천징수세가 별도 행이 아니라 incm_resi_tax 필드로 포함되므로 파생 TAX로 분리 기록
                if fc_amt <= 0:
                    withholding_tax = _safe_float(tx.get("incm_resi_tax"))
                    if withholding_tax > 0:
                        raw_txs.append({
                            "date": trde_dt,
                            "traded_at": traded_at,
                            "ticker": stk_cd,
                            "name": tx.get("stk_nm", "배당세"),
                            "type": "TAX",
                            "quantity": 0.0,
                            "price": 0.0,
                            "total_amount": withholding_tax,
                            "currency": "KRW",
                            "external_id": f"{parent_ext_id}_TAX" if parent_ext_id else None,
                            "parent_external_id": parent_ext_id,
                            "memo": "키움 자동저장 (배당세)"
                        })

            # B. 배당세
            elif any(t_word in rmrk for t_word in ["배당세", "해외배당세출금", "원천징수"]):
                tax_amt = _safe_float(tx.get("trde_amt") or tx.get("fc_trde_amt") or tx.get("fc_exct_amt"))
                raw_txs.append({
                    "date": trde_dt,
                    "traded_at": _parse_traded_at(trde_dt, tm_str),
                    "ticker": stk_cd,
                    "name": tx.get("stk_nm", "해외배당세"),
                    "type": "TAX",
                    "quantity": 0.0,
                    "price": 0.0,
                    "total_amount": tax_amt,
                    "currency": tx.get("crnc_cd") or "KRW",
                    "external_id": str(ext_id) if ext_id else None,
                    "memo": "키움 자동저장 (해외배당세)"
                })

            # C. 환전 거래 (정산 거래 및 배당·분배금 제외)
            elif (
                trde_kind == "환전" or any(w in rmrk for w in ["외화매수", "외화매도", "환전", "원화주문"])
            ) and not any(w in rmrk for w in ["환전정산", "정산입금", "정산출금", "배당", "분배금"]):
                raw_krw_amt = _safe_float(tx.get("trde_amt") or tx.get("exct_amt"))
                fc_amt = _safe_float(tx.get("fc_trde_amt") or tx.get("fc_exct_amt"))
                unit_rate_str = str(tx.get("trde_unit", "0")).replace(",", "").strip()
                unit_rate = _safe_float(unit_rate_str)

                # 해당 일자의 정산 차액 1회 소비 (동일 일자 복수 환전 시 중복 가산 방지)
                settlement_diff = settlements.pop(trde_dt, 0.0)
                final_krw_amt = raw_krw_amt + settlement_diff
                final_rate = (final_krw_amt / fc_amt) if fc_amt > 0 else unit_rate

                is_sell_foreign = "외화매도" in rmrk or "외화매도" in io_tp_nm

                if not is_sell_foreign:
                    # 원화 -> 외화 (외화 매수 환전)
                    source_ticker, target_ticker = "KRW", "USD"
                    tot_amt, qty = final_krw_amt, fc_amt
                    curr = "KRW"
                    name_str = "외화매수환전 (KRW ➔ USD)"
                else:
                    # 외화 -> 원화 (외화 매도 환전)
                    source_ticker, target_ticker = "USD", "KRW"
                    tot_amt, qty = fc_amt, final_krw_amt
                    curr = "USD"
                    name_str = "외화매도환전 (USD ➔ KRW)"

                raw_txs.append({
                    "date": trde_dt,
                    "traded_at": _parse_traded_at(trde_dt, tm_str),
                    "type": "EXCHANGE",
                    "source_ticker": source_ticker,
                    "target_ticker": target_ticker,
                    "name": name_str,
                    "quantity": qty,
                    "price": final_rate,
                    "total_amount": tot_amt,
                    "currency": curr,
                    "exchange_rate": final_rate,
                    "external_id": str(ext_id) if ext_id else None,
                    "memo": "키움 자동저장 (환전)"
                })

            # D. 소급 주식 매매
            elif is_retroactive and any(m in rmrk for m in ["장내매수", "장내매도", "매매", "매수", "매도"]):
                trde_amt = _safe_float(tx.get("trde_amt"))
                fc_amt = _safe_float(tx.get("fc_trde_amt") or tx.get("fc_exct_amt"))
                stex_nm = str(tx.get("stex_nm") or "").strip()

                if not _is_valid_domestic_ledger_trade(trde_amt, fc_amt, stex_nm, stk_cd):
                    continue

                cntr_dt_str = tx.get("cntr_dt") or tx.get("trde_dt")
                cntr_date = datetime.datetime.strptime(cntr_dt_str, "%Y%m%d").date()
                qty = _safe_float(tx.get("trde_qty_jwa_cnt"))
                price = trde_amt / qty if qty > 0 else 0
                trade_tm_str = _select_ledger_time(tx, include_proc_tm=False)

                raw_txs.append({
                    "date": cntr_date,
                    "traded_at": _parse_traded_at(cntr_date, trade_tm_str),
                    "ticker": stk_cd,
                    "name": tx.get("stk_nm"),
                    "type": "BUY" if "매수" in rmrk else "SELL",
                    "quantity": qty,
                    "price": price,
                    "total_amount": trde_amt,
                    "currency": "KRW",
                    "external_id": str(ext_id) if ext_id else None,
                    "memo": "키움 자동저장 (소급 매매)",
                    "is_retroactive_domestic_ledger": True,
                })

        return raw_txs

    async def _post_api_with_headers(
        self,
        url: str,
        headers: dict,
        payload: dict,
        client: httpx.AsyncClient | None = None
    ) -> tuple[dict, dict[str, str]]:
        """키움 API POST 요청을 수행하고 응답 JSON과 정규화된 헤더를 함께 반환합니다.

        Args:
            url (str): API 엔드포인트 URL
            headers (dict): 요청 헤더
            payload (dict): 요청 바디 (JSON)
            client (httpx.AsyncClient | None, optional): 재사용할 HTTP 클라이언트. 기본값 None.

        Returns:
            tuple[dict, dict[str, str]]: (파싱된 JSON 응답, 소문자 키 응답 헤더 딕셔너리)
        """
        api_id = headers.get("api-id", "")
        auth_header = headers.get("authorization", "")
        token = auth_header.replace("Bearer ", "", 1) if auth_header.startswith("Bearer ") else auth_header
        extra_headers = {
            k: v for k, v in headers.items()
            if k.lower() not in ("content-type", "api-id", "authorization")
        }

        kiwoom_client = AsyncKiwoomClient(
            auth_manager=self.auth_manager,
            http_client=client,
            base_url=self.base_url,
        )
        try:
            return await kiwoom_client.post_with_headers(
                url,
                api_id=api_id,
                payload=payload,
                token=token,
                extra_headers=extra_headers or None,
                timeout=15.0,
                max_attempts=3,
            )
        finally:
            if client is None:
                await kiwoom_client.aclose()

    async def _post_api(
        self,
        url: str,
        headers: dict,
        payload: dict,
        client: httpx.AsyncClient | None = None
    ) -> dict:
        """키움 API POST 요청을 단일 비동기 키움 클라이언트를 통해 수행합니다.

        Args:
            url (str): API 엔드포인트 URL
            headers (dict): 요청 헤더
            payload (dict): 요청 바디 (JSON)
            client (httpx.AsyncClient | None, optional): 재사용할 HTTP 클라이언트. 기본값 None.

        Returns:
            dict: 파싱된 JSON 응답 딕셔너리
        """
        data, _ = await self._post_api_with_headers(url, headers=headers, payload=payload, client=client)
        return data

    async def _fetch_domestic_executions(self, token: str, client: httpx.AsyncClient | None = None) -> list:
        """국내 주식 당일 체결 내역을 조회합니다 (ka10076)."""
        url = f"{self.base_url}/api/dostk/acnt"
        headers = {
            "Content-Type": "application/json;charset=UTF-8",
            "api-id": "ka10076",
            "authorization": f"Bearer {token}"
        }
        payload = {
            "qry_tp": "0",   # 전체
            "sell_tp": "0",  # 전체
            "stex_tp": "0"   # 통합
        }
        data = await self._post_api(url, headers=headers, payload=payload, client=client)
        if data.get("return_code") in [0, "0"]:
            return data.get("cntr", [])
        return []

    async def _fetch_overseas_executions(
        self,
        token: str,
        target_date: str | None = None,
        client: httpx.AsyncClient | None = None
    ) -> list:
        """미국 주식 체결 내역을 조회합니다 (ust21510).
        
        Args:
            token (str): Bearer 인증 토큰
            target_date (str | None, optional): 조회일자 (YYYYMMDD 형식). 생략 시 당일 체결 조회.
            client (httpx.AsyncClient | None, optional): 재사용할 HTTP 비동기 클라이언트
        """
        url = f"{self.base_url}/api/us/acnt"
        headers = {
            "Content-Type": "application/json;charset=UTF-8",
            "api-id": "ust21510",
            "authorization": f"Bearer {token}"
        }
        payload = {
            "qry_tp": "0",  # 전체
            "sell_tp": "0"  # 전체
        }
        if target_date:
            payload["ord_dt"] = target_date

        data = await self._post_api(url, headers=headers, payload=payload, client=client)
        if data.get("return_code") in [0, "0"]:
            return data.get("result_list", [])
        return []

    async def _fetch_comprehensive_ledger(
        self,
        token: str,
        start_dt: str,
        end_dt: str,
        client: httpx.AsyncClient | None = None,
        max_pages: int = 20,
    ) -> list:
        """종합거래내역을 연속조회(cont-yn/next-key)로 모두 수집합니다 (kt00015).

        Args:
            token (str): Bearer 인증 토큰.
            start_dt (str): 조회 시작일자 (YYYYMMDD).
            end_dt (str): 조회 종료일자 (YYYYMMDD).
            client (httpx.AsyncClient | None, optional): 재사용할 HTTP 비동기 클라이언트.
            max_pages (int, optional): 무한루프 방지용 최대 페이지 상한. 기본값 20.

        Returns:
            list: 모든 페이지에서 순서대로 병합된 trst_ovrl_trde_prps_array 항목 리스트.
        """
        url = f"{self.base_url}/api/dostk/acnt"
        payload = {
            "strt_dt": start_dt,
            "end_dt": end_dt,
            "tp": "0",             # 전체
            "gds_tp": "0",         # 전체
            "dmst_stex_tp": "%",   # 전체
            "qry_sort_tp": "2"     # 과거거래순
        }

        entries: list = []
        cont_yn = "N"
        next_key = ""

        for page in range(max_pages):
            if page > 0:
                await self._throttle()

            headers = {
                "Content-Type": "application/json;charset=UTF-8",
                "api-id": "kt00015",
                "authorization": f"Bearer {token}",
                "cont-yn": cont_yn,
                "next-key": next_key,
            }
            data, res_headers = await self._post_api_with_headers(
                url,
                headers=headers,
                payload=payload,
                client=client,
            )
            if data.get("return_code") not in [0, "0"]:
                break

            entries.extend(data.get("trst_ovrl_trde_prps_array") or [])

            res_cont_yn = res_headers.get("cont-yn", "")
            res_next_key = res_headers.get("next-key", "")
            if res_cont_yn != "Y" or not res_next_key.strip():
                break

            cont_yn = "Y"
            next_key = res_next_key

        return entries
