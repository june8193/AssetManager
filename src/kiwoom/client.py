# -*- coding: utf-8 -*-
"""단일 비동기 키움증권 REST API 클라이언트 (AsyncKiwoomClient) 모듈.

토큰 자동 관리, 커넥션 재사용(httpx.AsyncClient), 지수 백오프 재시도를 내장하여
프로젝트 내 모든 키움 REST 호출을 단일 비동기 경로로 통합합니다.
"""

import asyncio
from collections.abc import Mapping
import datetime
import logging
from typing import Any, Dict, List, Optional, Tuple, Union

import httpx

from src.utils import format_exception

logger = logging.getLogger(__name__)


class AsyncKiwoomClient:
    """키움증권 Open API(REST) 비동기 통합 클라이언트 클래스입니다."""

    DEFAULT_BASE_URL = "https://api.kiwoom.com"
    DEFAULT_REQUEST_DELAY_SEC = 0.25

    def __init__(
        self,
        auth_manager: Optional[Any] = None,
        http_client: Optional[httpx.AsyncClient] = None,
        base_url: Optional[str] = None,
        settings: Optional[Any] = None,
        request_delay: float = DEFAULT_REQUEST_DELAY_SEC,
    ) -> None:
        """AsyncKiwoomClient를 초기화합니다.

        Args:
            auth_manager (Optional[Any]): 키움 인증 관리자 (미지정 시 KiwoomAuthManager 지연 로드).
            http_client (Optional[httpx.AsyncClient]): 재사용할 비동기 HTTP 클라이언트.
            base_url (Optional[str]): API 기본 URL (미지정 시 인증 관리자 설정 또는 기본 URL 사용).
            settings (Optional[Any]): 주입할 통합 설정(Settings) 객체.
            request_delay (float): 연속 API 호출 간 스로틀링 지연 시간(초). 기본값 0.25초.
        """
        self._auth_manager = auth_manager
        self._http_client = http_client
        self._owns_client = http_client is None
        self._base_url = base_url
        self._settings = settings
        self.request_delay = request_delay

    async def throttle(self) -> None:
        """연속적인 키움 REST API 호출 사이에 지연을 두어 Rate Limit(429)을 완화합니다."""
        if self.request_delay > 0:
            await asyncio.sleep(self.request_delay)

    def _get_auth_manager(self) -> Any:
        """인증 관리자 인스턴스를 지연 로드하여 반환합니다."""
        if self._auth_manager is None:
            from src.kiwoom.auth import KiwoomAuthManager

            self._auth_manager = KiwoomAuthManager(settings=self._settings)
        return self._auth_manager

    @property
    def accounts_config(self) -> Dict[str, Dict[str, Any]]:
        """인증 관리자에 등록된 계좌별 인증 설정 맵을 반환합니다."""
        auth = self._get_auth_manager()
        return getattr(auth, "accounts_config", {}) or {}

    @property
    def base_url(self) -> str:
        """API 기본 URL을 반환합니다."""
        if self._base_url:
            return self._base_url
        if self._settings is not None and getattr(self._settings, "base_url", None):
            return self._settings.base_url
        auth = self._get_auth_manager()
        return getattr(auth, "base_url", None) or self.DEFAULT_BASE_URL

    def _get_http_client(self) -> httpx.AsyncClient:
        """재사용 가능한 httpx.AsyncClient 인스턴스를 반환합니다."""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient()
            self._owns_client = True
        return self._http_client

    async def aclose(self) -> None:
        """내부에서 생성한 httpx.AsyncClient를 안전하게 종료합니다."""
        if self._owns_client and self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    async def __aenter__(self) -> "AsyncKiwoomClient":
        """비동기 컨텍스트 매니저 진입."""
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """비동기 컨텍스트 매니저 종료 시 내부 HTTP 클라이언트를 정리합니다."""
        await self.aclose()

    @staticmethod
    def _is_transient_http_error(exc: Exception) -> bool:
        """일시적 네트워크/타임아웃, 429(Rate Limit) 또는 5xx 서버 오류 여부를 판정합니다.

        Args:
            exc: 발생한 예외 인스턴스

        Returns:
            bool: 재시도 대상 일시적 오류이면 True
        """
        is_retryable_status = isinstance(exc, httpx.HTTPStatusError) and (
            exc.response.status_code == 429 or exc.response.status_code >= 500
        )
        is_transient = isinstance(
            exc,
            (
                httpx.TimeoutException,
                httpx.NetworkError,
                httpx.RemoteProtocolError,
                TimeoutError,
            ),
        )
        return is_retryable_status or is_transient

    async def _run_with_backoff(
        self,
        operation: Any,
        max_attempts: int = 3,
        should_retry: Optional[Any] = None,
        on_retry_error: Optional[Any] = None,
    ) -> Any:
        """지수 백오프 재시도 정책으로 비동기 연산을 실행합니다."""
        for attempt in range(max_attempts):
            try:
                return await operation()
            except Exception as exc:
                if on_retry_error is not None:
                    on_retry_error(exc)
                retryable = (
                    should_retry(exc) if should_retry is not None else self._is_transient_http_error(exc)
                )
                if retryable and attempt < max_attempts - 1:
                    backoff = 1.0 * (2 ** attempt)
                    logger.warning(
                        "키움 API 일시적 오류 (시도 %d/%d): %s. %.1f초 후 재시도합니다.",
                        attempt + 1,
                        max_attempts,
                        format_exception(exc),
                        backoff,
                    )
                    await asyncio.sleep(backoff)
                    continue
                raise

    @staticmethod
    def _normalize_headers(raw_headers: Any) -> Dict[str, str]:
        """응답 헤더를 소문자 키 기준 딕셔너리로 정규화합니다.

        테스트 목(Mock) 응답 등 실제 매핑이 아니거나 키/값이 문자열이 아닌 항목은
        예외 없이 안전하게 제외합니다.

        Args:
            raw_headers (Any): httpx.Response.headers 등의 원본 헤더 객체.

        Returns:
            Dict[str, str]: 소문자 키와 문자열 값만 남긴 응답 헤더 딕셔너리.
        """
        if not isinstance(raw_headers, Mapping):
            return {}
        return {
            key.lower(): value
            for key, value in raw_headers.items()
            if isinstance(key, str) and isinstance(value, str)
        }

    async def get_valid_token(self, account_name: Optional[str] = None) -> str:
        """인증 관리자를 통해 유효한 접근 토큰을 획득(필요 시 갱신)합니다.

        Args:
            account_name (Optional[str]): 토큰을 발급받을 계좌명. 생략 시 기본 계좌를 사용합니다.

        Returns:
            str: 유효한 Bearer 접근 토큰.
        """
        auth = self._get_auth_manager()
        return await auth.get_valid_token(account_name)

    async def post_with_headers(
        self,
        path: str,
        api_id: str,
        payload: Optional[Dict[str, Any]] = None,
        token: Optional[str] = None,
        account_name: Optional[str] = None,
        extra_headers: Optional[Dict[str, str]] = None,
        timeout: float = 10.0,
        max_attempts: int = 3,
    ) -> Tuple[Dict[str, Any], Dict[str, str]]:
        """키움 REST API POST 요청을 수행하고 응답 JSON과 정규화된 헤더를 함께 반환합니다.

        Args:
            path (str): API 경로 (예: '/api/dostk/stkinfo') 또는 전체 URL.
            api_id (str): 키움 TR ID (예: 'ka10001').
            payload (Optional[Dict[str, Any]]): 요청 JSON 바디.
            token (Optional[str]): 명시적 Bearer 토큰 (미지정 시 자동 발급/캐시 사용).
            account_name (Optional[str]): 토큰 발급 대상 계좌명.
            extra_headers (Optional[Dict[str, str]]): 추가 HTTP 헤더.
            timeout (float): 요청 타임아웃(초).
            max_attempts (int): 최대 시도 횟수.

        Returns:
            Tuple[Dict[str, Any], Dict[str, str]]: (파싱된 JSON 응답, 소문자 키 응답 헤더 딕셔너리).
        """
        auth_token = token
        if auth_token is None:
            auth_token = await self.get_valid_token(account_name)

        url = path if path.startswith(("http://", "https://")) else f"{self.base_url}{path}"
        headers = {
            "Content-Type": "application/json;charset=UTF-8",
            "api-id": api_id,
            "authorization": f"Bearer {auth_token}",
        }
        if extra_headers:
            headers.update(extra_headers)

        client = self._get_http_client()
        body = payload if payload is not None else {}

        async def _send() -> Tuple[Dict[str, Any], Dict[str, str]]:
            response = await client.post(url, headers=headers, json=body, timeout=timeout)
            response.raise_for_status()
            return response.json(), self._normalize_headers(getattr(response, "headers", None))

        return await self._run_with_backoff(_send, max_attempts=max_attempts)

    async def post(
        self,
        path: str,
        api_id: str,
        payload: Optional[Dict[str, Any]] = None,
        token: Optional[str] = None,
        account_name: Optional[str] = None,
        extra_headers: Optional[Dict[str, str]] = None,
        timeout: float = 10.0,
        max_attempts: int = 3,
    ) -> Dict[str, Any]:
        """키움 REST API POST 요청을 지수 백오프 재시도와 함께 수행합니다.

        Args:
            path (str): API 경로 (예: '/api/dostk/stkinfo') 또는 전체 URL.
            api_id (str): 키움 TR ID (예: 'ka10001').
            payload (Optional[Dict[str, Any]]): 요청 JSON 바디.
            token (Optional[str]): 명시적 Bearer 토큰 (미지정 시 자동 발급/캐시 사용).
            account_name (Optional[str]): 토큰 발급 대상 계좌명.
            extra_headers (Optional[Dict[str, str]]): 추가 HTTP 헤더.
            timeout (float): 요청 타임아웃(초).
            max_attempts (int): 최대 시도 횟수.

        Returns:
            Dict[str, Any]: 파싱된 JSON 응답 딕셔너리.
        """
        data, _ = await self.post_with_headers(
            path,
            api_id=api_id,
            payload=payload,
            token=token,
            account_name=account_name,
            extra_headers=extra_headers,
            timeout=timeout,
            max_attempts=max_attempts,
        )
        return data

    async def get_account_list(
        self,
        token: Optional[str] = None,
        account_name: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """연결된 계좌 번호 목록을 조회합니다 (ka00001)."""
        return await self.post(
            "/api/dostk/acnt",
            api_id="ka00001",
            payload={},
            token=token,
            account_name=account_name,
        )

    @staticmethod
    def _is_success_response(data: Dict[str, Any]) -> bool:
        """키움 REST 응답 본문의 return_code가 성공(0 또는 '0')인지 판정합니다."""
        return str(data.get("return_code", "")) == "0"

    async def get_domestic_executions(
        self,
        token: Optional[str] = None,
        account_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """국내 주식 당일 체결 내역을 조회합니다 (ka10076).

        Args:
            token (Optional[str]): 명시적 Bearer 토큰 (미지정 시 자동 발급/갱신).
            account_name (Optional[str]): 토큰 발급 대상 계좌명.

        Returns:
            List[Dict[str, Any]]: 체결 내역 리스트 (실패 시 빈 리스트).
        """
        data = await self.post(
            "/api/dostk/acnt",
            api_id="ka10076",
            payload={
                "qry_tp": "0",
                "sell_tp": "0",
                "stex_tp": "0",
            },
            token=token,
            account_name=account_name,
            timeout=15.0,
            max_attempts=3,
        )
        if self._is_success_response(data):
            return data.get("cntr") or []
        return []

    async def get_overseas_executions(
        self,
        target_date: Optional[str] = None,
        token: Optional[str] = None,
        account_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """미국 주식 체결 내역을 조회합니다 (ust21510).

        Args:
            target_date (Optional[str]): 조회일자 (YYYYMMDD). 생략 시 당일 체결을 조회합니다.
            token (Optional[str]): 명시적 Bearer 토큰 (미지정 시 자동 발급/갱신).
            account_name (Optional[str]): 토큰 발급 대상 계좌명.

        Returns:
            List[Dict[str, Any]]: 해외 체결 내역 리스트 (실패 시 빈 리스트).
        """
        payload: Dict[str, Any] = {
            "qry_tp": "0",
            "sell_tp": "0",
        }
        if target_date:
            payload["ord_dt"] = target_date

        data = await self.post(
            "/api/us/acnt",
            api_id="ust21510",
            payload=payload,
            token=token,
            account_name=account_name,
            timeout=15.0,
            max_attempts=3,
        )
        if self._is_success_response(data):
            return data.get("result_list") or []
        return []

    async def get_comprehensive_ledger(
        self,
        start_dt: str,
        end_dt: str,
        token: Optional[str] = None,
        account_name: Optional[str] = None,
        max_pages: int = 20,
    ) -> List[Dict[str, Any]]:
        """종합거래내역을 연속조회(cont-yn/next-key)로 모두 수집합니다 (kt00015).

        Args:
            start_dt (str): 조회 시작일자 (YYYYMMDD).
            end_dt (str): 조회 종료일자 (YYYYMMDD).
            token (Optional[str]): 명시적 Bearer 토큰 (미지정 시 1회 발급/갱신 후 페이지 간 재사용).
            account_name (Optional[str]): 토큰 발급 대상 계좌명.
            max_pages (int): 무한 루프 방지용 최대 페이지 상한. 기본값 20.

        Returns:
            List[Dict[str, Any]]: 모든 페이지에서 순서대로 병합된 trst_ovrl_trde_prps_array 항목 리스트.
        """
        auth_token = token
        if auth_token is None:
            auth_token = await self.get_valid_token(account_name)

        payload: Dict[str, Any] = {
            "strt_dt": start_dt,
            "end_dt": end_dt,
            "tp": "0",
            "gds_tp": "0",
            "dmst_stex_tp": "%",
            "qry_sort_tp": "2",
        }

        entries: List[Dict[str, Any]] = []
        cont_yn = "N"
        next_key = ""

        for page in range(max_pages):
            if page > 0:
                await self.throttle()

            data, res_headers = await self.post_with_headers(
                "/api/dostk/acnt",
                api_id="kt00015",
                payload=payload,
                token=auth_token,
                extra_headers={
                    "cont-yn": cont_yn,
                    "next-key": next_key,
                },
                timeout=15.0,
                max_attempts=3,
            )
            if not self._is_success_response(data):
                break

            entries.extend(data.get("trst_ovrl_trde_prps_array") or [])

            res_cont_yn = res_headers.get("cont-yn", "")
            res_next_key = res_headers.get("next-key", "")
            if res_cont_yn != "Y" or not res_next_key.strip():
                break

            cont_yn = "Y"
            next_key = res_next_key

        return entries

    async def get_stock_info(
        self,
        stock_code: str,
        token: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """주식 기본 정보를 조회합니다 (ka10001)."""
        return await self.post(
            "/api/dostk/stkinfo",
            api_id="ka10001",
            payload={"stk_cd": stock_code},
            token=token,
        )

    async def get_bulk_stock_info(
        self,
        stock_codes: Union[List[str], str],
        token: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """여러 종목의 정보를 일괄 조회합니다 (ka10095)."""
        codes_str = "|".join(stock_codes) if isinstance(stock_codes, list) else stock_codes
        return await self.post(
            "/api/dostk/stkinfo",
            api_id="ka10095",
            payload={"stk_cd": codes_str},
            token=token,
            extra_headers={"cont-yn": "N", "next-key": ""},
            timeout=15.0,
        )

    async def get_historical_stock_price(
        self,
        stock_code: str,
        qry_dt: str,
        token: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """특정 일자 기준 일별 주가 시세를 조회합니다 (ka10086)."""
        return await self.post(
            "/api/dostk/mrkcond",
            api_id="ka10086",
            payload={
                "stk_cd": stock_code,
                "qry_dt": qry_dt,
                "indc_tp": "0",
            },
            token=token,
        )

    async def get_exchange_rate(
        self,
        sell_crnc: str = "USD",
        buy_crnc: str = "KRW",
        exch_tp: str = "2",
        token: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """외화 환율 정보를 조회합니다 (ust31301)."""
        return await self.post(
            "/api/us/exchange",
            api_id="ust31301",
            payload={
                "sell_crnc_code": sell_crnc,
                "buy_crnc_code": buy_crnc,
                "exch_tp": exch_tp,
            },
            token=token,
        )

    async def get_stock_list(
        self,
        market_type: str,
        token: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """특정 시장의 종목 리스트를 조회합니다 (ka10099).

        Args:
            market_type (str): '0' (코스피) 또는 '10' (코스닥).
            token (Optional[str]): 명시적 Bearer 토큰.

        Returns:
            List[Dict[str, Any]]: 종목 정보 리스트.
        """
        try:
            data = await self.post(
                "/api/dostk/stkinfo",
                api_id="ka10099",
                payload={"mrkt_tp": market_type},
                token=token,
            )
            if str(data.get("return_code", "")) == "0":
                return data.get("list", [])
            logger.error("종목 리스트 조회 실패 (%s): %s", market_type, data.get("return_msg"))
            return []
        except Exception as exc:
            logger.error("종목 리스트 API 호출 중 오류 (%s): %s", market_type, format_exception(exc))
            return []

    @staticmethod
    def _build_holiday_request(
        country: str,
        target_date: datetime.date,
    ) -> tuple[str, str, Dict[str, Any], str]:
        """휴장일 판정용 키움 차트 API 요청 파라미터를 구성합니다."""
        country_upper = country.upper()
        date_str = target_date.strftime("%Y%m%d")
        if country_upper == "KR":
            return (
                "/api/dostk/chart",
                "ka10081",
                {"stk_cd": "069500", "base_dt": date_str, "upd_stkpc_tp": "1"},
                "stk_dt_pole_chart_qry",
            )
        if country_upper == "US":
            return (
                "/api/us/chart",
                "usa06012",
                {
                    "stex_tp": "NY",
                    "stk_cd": "SPY",
                    "strt_dt": date_str,
                    "upd_stkpc_tp": "1",
                    "exrt_appl_tp": "0",
                },
                "result_list",
            )
        raise ValueError(f"지원하지 않는 국가 코드입니다: {country}. KR 또는 US를 입력해 주세요.")

    async def check_holiday(
        self,
        target_date: datetime.date,
        country: str = "KR",
        token: Optional[str] = None,
    ) -> bool:
        """키움 일봉 차트 API를 호출하여 해당 날짜가 휴장일인지 판정합니다.

        Args:
            target_date (datetime.date): 판정 대상 일자.
            country (str): 국가 코드 ('KR' 또는 'US').
            token (Optional[str]): 명시적 Bearer 토큰.

        Returns:
            bool: 휴장일이면 True, 영업일이면 False.

        Raises:
            ValueError: 지원하지 않는 국가 코드인 경우.
            RuntimeError: 토큰 발급 실패 또는 API 재시도 초과 실패 시.
        """
        country_upper = country.upper()
        path, api_id, payload, chart_key = self._build_holiday_request(country_upper, target_date)

        auth_token = token
        if auth_token is None:
            try:
                auth_token = await self._get_auth_manager().get_valid_token()
            except Exception as exc:
                raise RuntimeError(f"키움 토큰 발급에 실패했습니다: {format_exception(exc)}") from exc

        date_str = target_date.strftime("%Y%m%d")
        timeout_seconds = 10.0
        last_error_detail = "알 수 없는 오류"

        def _record_error(exc: Exception) -> None:
            nonlocal last_error_detail
            if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
                last_error_detail = f"요청 타임아웃 ({timeout_seconds}s 초과): {exc.__class__.__name__}"
            elif isinstance(exc, httpx.HTTPStatusError):
                last_error_detail = f"HTTP 상태 오류 ({exc.response.status_code}): {exc}"
            elif isinstance(exc, RuntimeError) and str(exc).startswith("키움 API 에러"):
                last_error_detail = str(exc)
            else:
                last_error_detail = f"통신/처리 오류: {str(exc)}"

        async def _query_holiday() -> bool:
            data = await self.post(
                path,
                api_id=api_id,
                payload=payload,
                token=auth_token,
                timeout=timeout_seconds,
                max_attempts=1,
            )
            ret_code = str(data.get("return_code", ""))
            if ret_code != "0":
                ret_msg = data.get("return_msg", "응답 코드 오류")
                raise RuntimeError(f"키움 API 에러 (코드: {ret_code}, 메시지: {ret_msg})")
            chart_list = data.get(chart_key, [])
            if not chart_list:
                return True
            latest_date = chart_list[0].get("dt")
            return latest_date != date_str

        try:
            return await self._run_with_backoff(
                _query_holiday,
                max_attempts=3,
                should_retry=lambda _: True,
                on_retry_error=_record_error,
            )
        except Exception as exc:
            raise RuntimeError(
                f"키움 API를 통한 휴장일 판단에 실패했습니다. "
                f"(국가: {country_upper}, 일자: {target_date}, 원인: {last_error_detail})"
            ) from exc

    async def check_all_connections(self) -> List[Dict[str, Any]]:
        """등록된 모든 계정의 토큰 발급 및 API 연결 상태를 비동기로 확인합니다."""
        auth = self._get_auth_manager()
        accounts_config = getattr(auth, "accounts_config", {}) or {}
        results: List[Dict[str, Any]] = []

        for acc_name in accounts_config:
            result: Dict[str, Any] = {
                "broker": "키움증권",
                "account": acc_name,
                "token_success": False,
                "api_success": False,
                "message": "",
                "acct_no": "",
            }
            try:
                token = await auth.get_valid_token(acc_name)
                result["token_success"] = True
                api_res = await self.get_account_list(token=token)
                if api_res and str(api_res.get("return_code", "")) == "0":
                    result["api_success"] = True
                    result["acct_no"] = api_res.get("acctNo", "")
                    result["message"] = "연결 성공"
                else:
                    msg = api_res.get("return_msg") if api_res else "응답 없음"
                    result["message"] = f"API 호출 실패: {msg}"
            except Exception as exc:
                result["message"] = f"연결 실패: {format_exception(exc)}"

            results.append(result)

        return results
