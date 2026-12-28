# -*- coding: utf-8 -*-
"""단일 비동기 키움 클라이언트(AsyncKiwoomClient) 단위 테스트."""

import datetime
import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.kiwoom.client import AsyncKiwoomClient


def _make_mock_auth(token: str = "mock-token", base_url: str = "https://api.kiwoom.com"):
    """테스트용 Mock KiwoomAuthManager를 생성합니다."""
    auth = MagicMock()
    auth.base_url = base_url
    auth.accounts_config = {
        "acct1": {"app_key": "k1", "secret_key": "s1"},
    }
    auth.get_valid_token = AsyncMock(return_value=token)
    return auth


@pytest.mark.asyncio
async def test_async_kiwoom_client_post_success_with_mock_transport():
    """토큰 자동 주입과 MockTransport 기반 비동기 POST 호출이 정상 동작하는지 검증합니다."""
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"return_code": 0, "stk_nm": "삼성전자", "cur_prc": "75000"},
        )

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth(token="bearer-123")

    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
        res = await client.get_stock_info("005930")

    assert res["return_code"] == 0
    assert res["stk_nm"] == "삼성전자"
    assert captured["url"] == "https://api.kiwoom.com/api/dostk/stkinfo"
    assert captured["headers"]["api-id"] == "ka10001"
    assert captured["headers"]["authorization"] == "Bearer bearer-123"
    assert captured["body"] == {"stk_cd": "005930"}
    auth.get_valid_token.assert_awaited_once()


@pytest.mark.asyncio
async def test_async_kiwoom_client_retries_on_transient_error_and_5xx():
    """일시적 타임아웃 또는 5xx 오류 발생 시 지수 백오프로 재시도 후 성공하는지 검증합니다."""
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise httpx.ReadTimeout("timeout", request=request)
        if attempts["count"] == 2:
            return httpx.Response(503, json={"error": "unavailable"}, request=request)
        return httpx.Response(200, json={"return_code": 0, "atn_stk_infr": []}, request=request)

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth()

    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
            res = await client.get_bulk_stock_info(["005930", "000660"])

    assert res["return_code"] == 0
    assert attempts["count"] == 3
    assert mock_sleep.await_count == 2
    assert mock_sleep.await_args_list[0].args == (1.0,)
    assert mock_sleep.await_args_list[1].args == (2.0,)


@pytest.mark.asyncio
async def test_async_kiwoom_client_no_retry_on_4xx_error():
    """4xx 클라이언트 오류는 재시도하지 않고 즉시 예외를 발생시키는지 검증합니다."""
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(400, json={"error": "bad request"}, request=request)

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth()

    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
            with pytest.raises(httpx.HTTPStatusError):
                await client.get_stock_info("005930")

    assert attempts["count"] == 1
    mock_sleep.assert_not_awaited()


@pytest.mark.asyncio
async def test_async_kiwoom_client_retries_on_429_rate_limit():
    """429 Rate Limit 응답 시 지수 백오프로 재시도한 뒤 정상 응답을 반환하는지 검증합니다."""
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] <= 2:
            return httpx.Response(429, json={"error": "too many requests"}, request=request)
        return httpx.Response(200, json={"return_code": 0, "stk_nm": "삼성전자"}, request=request)

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth()

    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
            res = await client.get_stock_info("005930")

    assert res["return_code"] == 0
    assert res["stk_nm"] == "삼성전자"
    assert attempts["count"] == 3
    assert mock_sleep.await_count == 2
    assert mock_sleep.await_args_list[0].args == (1.0,)
    assert mock_sleep.await_args_list[1].args == (2.0,)


@pytest.mark.asyncio
async def test_async_kiwoom_client_429_exhausted_raises():
    """429 응답이 최대 시도 횟수(3회)까지 지속되면 HTTPStatusError를 발생시키는지 검증합니다."""
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        return httpx.Response(429, json={"error": "too many requests"}, request=request)

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth()

    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
            with pytest.raises(httpx.HTTPStatusError) as exc_info:
                await client.get_stock_info("005930")

    assert exc_info.value.response.status_code == 429
    assert attempts["count"] == 3
    assert mock_sleep.await_count == 2
    assert mock_sleep.await_args_list[0].args == (1.0,)
    assert mock_sleep.await_args_list[1].args == (2.0,)


@pytest.mark.asyncio
async def test_async_kiwoom_client_domain_methods_and_holiday():
    """환율, 일별 시세, 종목 리스트, 휴장일 판정 메서드가 올바른 TR을 호출하는지 검증합니다."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        api_id = request.headers.get("api-id")
        body = json.loads(request.content.decode("utf-8"))
        calls.append((str(request.url), api_id, body))

        if api_id == "ust31301":
            return httpx.Response(200, json={"return_code": 0, "sell_aplc_exrt": "1,415.50"})
        if api_id == "ka10086":
            return httpx.Response(200, json={"return_code": 0, "daly_stkpc": []})
        if api_id == "ka10099":
            return httpx.Response(200, json={"return_code": 0, "list": [{"code": "005930"}]})
        if api_id == "ka10081":
            return httpx.Response(
                200,
                json={"return_code": 0, "stk_dt_pole_chart_qry": [{"dt": "20260827"}]},
            )
        if api_id == "usa06012":
            return httpx.Response(
                200,
                json={"return_code": 0, "result_list": [{"dt": "20260826"}]},
            )
        return httpx.Response(404, json={})

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth()

    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)

        fx = await client.get_exchange_rate("USD", "KRW", "2")
        assert fx["sell_aplc_exrt"] == "1,415.50"

        hist = await client.get_historical_stock_price("005930", "20260827")
        assert hist["return_code"] == 0

        stk_list = await client.get_stock_list("0")
        assert stk_list == [{"code": "005930"}]

        kr_holiday = await client.check_holiday(datetime.date(2026, 8, 27), country="KR")
        assert kr_holiday is False

        us_holiday = await client.check_holiday(datetime.date(2026, 8, 27), country="US")
        assert us_holiday is True

    assert [c[1] for c in calls] == ["ust31301", "ka10086", "ka10099", "ka10081", "usa06012"]
    assert calls[0][0] == "https://api.kiwoom.com/api/us/exchange"
    assert calls[0][2] == {
        "sell_crnc_code": "USD",
        "buy_crnc_code": "KRW",
        "exch_tp": "2",
    }


@pytest.mark.asyncio
async def test_async_kiwoom_client_check_holiday_errors():
    """휴장일 조회 시 잘못된 국가 코드 및 토큰/API 오류 처리가 일관된 예외를 발생시키는지 검증합니다."""
    auth = _make_mock_auth()
    client = AsyncKiwoomClient(auth_manager=auth)

    with pytest.raises(ValueError, match="지원하지 않는 국가 코드"):
        await client.check_holiday(datetime.date(2026, 8, 27), country="JP")

    auth.get_valid_token = AsyncMock(side_effect=httpx.ReadTimeout(""))
    with pytest.raises(RuntimeError) as exc_info:
        await client.check_holiday(datetime.date(2026, 8, 27), country="KR")
    assert "키움 토큰 발급에 실패했습니다" in str(exc_info.value)
    assert "ReadTimeout" in str(exc_info.value)


@pytest.mark.asyncio
async def test_async_kiwoom_client_post_with_headers_normalizes_keys():
    """post_with_headers가 응답 JSON과 소문자 키로 정규화된 헤더 딕셔너리를 함께 반환하는지 검증합니다."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Cont-Yn": "Y", "Next-Key": "PAGE_TOKEN_2", "X-Custom": "value"},
            json={"return_code": 0, "items": [1, 2]},
        )

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth(token="tok-headers")

    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
        data, headers = await client.post_with_headers(
            "/api/dostk/acnt",
            api_id="kt00015",
            payload={"strt_dt": "20261201"},
            extra_headers={"cont-yn": "N", "next-key": ""},
        )

    assert data == {"return_code": 0, "items": [1, 2]}
    assert headers["cont-yn"] == "Y"
    assert headers["next-key"] == "PAGE_TOKEN_2"
    assert headers["x-custom"] == "value"
    assert "Cont-Yn" not in headers
    assert "Next-Key" not in headers


@pytest.mark.asyncio
async def test_async_kiwoom_client_post_with_headers_handles_non_mapping_and_non_str_headers():
    """테스트 목 응답의 headers가 매핑이 아니거나 문자열이 아닌 경우 예외 없이 빈 헤더로 처리하는지 검증합니다."""
    auth = _make_mock_auth(token="tok-mock")

    for bad_headers in (MagicMock(), None, {"Cont-Yn": MagicMock(), 123: "bad"}):
        mock_response = MagicMock()
        mock_response.headers = bad_headers
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value={"return_code": 0})

        fake_http = MagicMock()
        fake_http.is_closed = False
        fake_http.post = AsyncMock(return_value=mock_response)
        client = AsyncKiwoomClient(auth_manager=auth, http_client=fake_http)

        data, headers = await client.post_with_headers(
            "/api/dostk/acnt",
            api_id="kt00015",
            payload={},
        )
        assert data == {"return_code": 0}
        assert headers == {}


@pytest.mark.asyncio
async def test_async_kiwoom_client_post_with_headers_retries_on_429_and_5xx():
    """post_with_headers가 429/5xx 일시적 오류를 지수 백오프로 재시도한 뒤 성공 응답의 본문과 헤더를 반환하는지 검증합니다."""
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, json={"error": "rate limit"}, request=request)
        if attempts["count"] == 2:
            return httpx.Response(503, json={"error": "unavailable"}, request=request)
        return httpx.Response(
            200,
            headers={"Cont-Yn": "N", "Next-Key": ""},
            json={"return_code": 0, "ok": True},
            request=request,
        )

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth()

    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
            data, headers = await client.post_with_headers(
                "/api/dostk/acnt",
                api_id="kt00015",
                payload={},
            )

    assert data == {"return_code": 0, "ok": True}
    assert headers["cont-yn"] == "N"
    assert headers["next-key"] == ""
    assert attempts["count"] == 3
    assert mock_sleep.await_args_list[0].args == (1.0,)
    assert mock_sleep.await_args_list[1].args == (2.0,)


@pytest.mark.asyncio
async def test_async_kiwoom_client_get_valid_token_delegates_to_auth_manager():
    """공개 get_valid_token 메서드가 인증 관리자에 계좌명을 전달해 토큰을 반환하는지 검증합니다."""
    auth = _make_mock_auth(token="delegated-token")
    client = AsyncKiwoomClient(auth_manager=auth)

    token = await client.get_valid_token("acct1")

    assert token == "delegated-token"
    auth.get_valid_token.assert_awaited_once_with("acct1")


def _record_request(captured: list, request: httpx.Request) -> None:
    """테스트용 MockTransport 요청 정보를 캡처 리스트에 추가합니다."""
    captured.append(
        {
            "url": str(request.url),
            "headers": dict(request.headers),
            "body": json.loads(request.content.decode("utf-8")),
        }
    )


@pytest.mark.asyncio
async def test_async_kiwoom_client_get_domestic_executions_protocol():
    """국내 당일 체결(ka10076) 요청 헤더·바디와 정상/오류/null 응답 처리를 검증합니다."""
    captured = []
    responses = [
        {"return_code": 0, "cntr": [{"ord_no": "1001", "stk_cd": "005930"}]},
        {"return_code": "0", "cntr": [{"ord_no": "1002", "stk_cd": "000660"}]},
        {"return_code": 0, "cntr": None},
        {"return_code": -1, "return_msg": "조회 실패", "cntr": [{"ord_no": "9999"}]},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        _record_request(captured, request)
        return httpx.Response(200, json=responses.pop(0))

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth(token="kr-exec-token")

    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
        first = await client.get_domestic_executions(account_name="acct1")
        second = await client.get_domestic_executions(token="explicit-token")
        null_rows = await client.get_domestic_executions(token="explicit-token")
        failed = await client.get_domestic_executions(token="explicit-token")

    assert first == [{"ord_no": "1001", "stk_cd": "005930"}]
    assert second == [{"ord_no": "1002", "stk_cd": "000660"}]
    assert null_rows == []
    assert failed == []
    assert captured[0]["url"] == "https://api.kiwoom.com/api/dostk/acnt"
    assert captured[0]["headers"]["api-id"] == "ka10076"
    assert captured[0]["headers"]["authorization"] == "Bearer kr-exec-token"
    assert captured[0]["body"] == {"qry_tp": "0", "sell_tp": "0", "stex_tp": "0"}
    assert captured[1]["headers"]["authorization"] == "Bearer explicit-token"
    auth.get_valid_token.assert_awaited_once_with("acct1")


@pytest.mark.asyncio
async def test_async_kiwoom_client_get_overseas_executions_protocol():
    """해외 체결(ust21510) 당일/일자지정 요청 헤더·바디와 오류/null 응답 처리를 검증합니다."""
    captured = []
    responses = [
        {"return_code": 0, "result_list": [{"ord_no": "US1", "stk_cd": "AAPL"}]},
        {"return_code": "0", "result_list": [{"ord_no": "US2", "stk_cd": "MSFT"}]},
        {"return_code": 0, "result_list": None},
        {"return_code": 9, "return_msg": "error", "result_list": [{"ord_no": "BAD"}]},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        _record_request(captured, request)
        return httpx.Response(200, json=responses.pop(0))

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth(token="us-exec-token")

    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
        today_rows = await client.get_overseas_executions(account_name="acct1")
        dated_rows = await client.get_overseas_executions(
            target_date="20261224",
            token="explicit-us-token",
        )
        null_rows = await client.get_overseas_executions(
            target_date="20261222",
            token="explicit-us-token",
        )
        failed_rows = await client.get_overseas_executions(
            target_date="20261223",
            token="explicit-us-token",
        )

    assert today_rows == [{"ord_no": "US1", "stk_cd": "AAPL"}]
    assert dated_rows == [{"ord_no": "US2", "stk_cd": "MSFT"}]
    assert null_rows == []
    assert failed_rows == []
    assert captured[0]["url"] == "https://api.kiwoom.com/api/us/acnt"
    assert captured[0]["headers"]["api-id"] == "ust21510"
    assert captured[0]["headers"]["authorization"] == "Bearer us-exec-token"
    assert captured[0]["body"] == {"qry_tp": "0", "sell_tp": "0"}
    assert captured[1]["headers"]["authorization"] == "Bearer explicit-us-token"
    assert captured[1]["body"] == {"qry_tp": "0", "sell_tp": "0", "ord_dt": "20261224"}
    auth.get_valid_token.assert_awaited_once_with("acct1")


@pytest.mark.asyncio
async def test_async_kiwoom_client_get_comprehensive_ledger_pagination_and_throttle():
    """종합거래내역(kt00015) 연속조회 루프, 헤더, 스로틀링, 토큰 재사용을 검증합니다."""
    captured = []
    pages = [
        (
            {"Cont-Yn": "Y", "Next-Key": "KEY_2"},
            {"return_code": 0, "trst_ovrl_trde_prps_array": [{"seq": "1"}]},
        ),
        (
            {"cont-yn": "Y", "next-key": "KEY_3"},
            {"return_code": "0", "trst_ovrl_trde_prps_array": [{"seq": "2"}]},
        ),
        (
            {"Cont-Yn": "N", "Next-Key": ""},
            {"return_code": 0, "trst_ovrl_trde_prps_array": [{"seq": "3"}]},
        ),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        _record_request(captured, request)
        res_headers, body = pages.pop(0)
        return httpx.Response(200, headers=res_headers, json=body)

    transport = httpx.MockTransport(handler)
    auth = _make_mock_auth(token="ledger-token")

    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = AsyncKiwoomClient(
                auth_manager=auth,
                http_client=http_client,
                request_delay=0.25,
            )
            entries = await client.get_comprehensive_ledger(
                start_dt="20261201",
                end_dt="20261224",
                account_name="acct1",
            )

    assert entries == [{"seq": "1"}, {"seq": "2"}, {"seq": "3"}]
    assert len(captured) == 3
    assert [c["headers"]["cont-yn"] for c in captured] == ["N", "Y", "Y"]
    assert [c["headers"]["next-key"] for c in captured] == ["", "KEY_2", "KEY_3"]
    for call in captured:
        assert call["url"] == "https://api.kiwoom.com/api/dostk/acnt"
        assert call["headers"]["api-id"] == "kt00015"
        assert call["headers"]["authorization"] == "Bearer ledger-token"
        assert call["body"] == {
            "strt_dt": "20261201",
            "end_dt": "20261224",
            "tp": "0",
            "gds_tp": "0",
            "dmst_stex_tp": "%",
            "qry_sort_tp": "2",
        }
    auth.get_valid_token.assert_awaited_once_with("acct1")
    assert mock_sleep.await_count == 2
    assert mock_sleep.await_args_list[0].args == (0.25,)
    assert mock_sleep.await_args_list[1].args == (0.25,)


@pytest.mark.asyncio
async def test_async_kiwoom_client_get_comprehensive_ledger_stops_on_limit_error_and_blank_next_key():
    """종합거래내역(kt00015)가 기본 max_pages(20) 상한, 공백 next-key, 중간 페이지 오류에서 중단되는지 검증합니다."""
    calls = {"count": 0}

    def always_continue_handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(
            200,
            headers={"Cont-Yn": "Y", "Next-Key": f"K{calls['count']}"},
            json={"return_code": 0, "trst_ovrl_trde_prps_array": [{"p": calls["count"]}]},
        )

    auth = _make_mock_auth(token="tok")
    async with httpx.AsyncClient(transport=httpx.MockTransport(always_continue_handler)) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client, request_delay=0.25)
        with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
            entries = await client.get_comprehensive_ledger("20261201", "20261224")
    assert len(entries) == 20
    assert entries[0] == {"p": 1}
    assert entries[-1] == {"p": 20}
    assert calls["count"] == 20
    assert mock_sleep.await_count == 19

    blank_calls = {"count": 0}

    def blank_key_handler(request: httpx.Request) -> httpx.Response:
        blank_calls["count"] += 1
        return httpx.Response(
            200,
            headers={"Cont-Yn": "Y", "Next-Key": "   "},
            json={"return_code": 0, "trst_ovrl_trde_prps_array": [{"p": 1}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(blank_key_handler)) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client, request_delay=0.0)
        entries = await client.get_comprehensive_ledger("20261201", "20261224")
    assert entries == [{"p": 1}]
    assert blank_calls["count"] == 1

    mid_error_calls = {"count": 0}

    def mid_error_handler(request: httpx.Request) -> httpx.Response:
        mid_error_calls["count"] += 1
        if mid_error_calls["count"] == 1:
            return httpx.Response(
                200,
                headers={"Cont-Yn": "Y", "Next-Key": "KEY_2"},
                json={"return_code": 0, "trst_ovrl_trde_prps_array": [{"p": 1}]},
            )
        return httpx.Response(
            200,
            headers={"Cont-Yn": "Y", "Next-Key": "SHOULD_STOP"},
            json={"return_code": -1, "trst_ovrl_trde_prps_array": [{"p": 99}]},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(mid_error_handler)) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client, request_delay=0.0)
        entries = await client.get_comprehensive_ledger("20261201", "20261224")
    assert entries == [{"p": 1}]
    assert mid_error_calls["count"] == 2


@pytest.mark.asyncio
async def test_async_kiwoom_client_uses_refreshed_token_on_subsequent_calls():
    """인증 관리자가 토큰을 갱신하면 이후 게이트웨이 요청 헤더에 새 토큰이 반영되는지 검증합니다."""
    auth_headers = []

    def handler(request: httpx.Request) -> httpx.Response:
        auth_headers.append(request.headers["authorization"])
        return httpx.Response(200, json={"return_code": 0, "cntr": []})

    auth = _make_mock_auth()
    auth.get_valid_token = AsyncMock(side_effect=["old-token", "refreshed-token"])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = AsyncKiwoomClient(auth_manager=auth, http_client=http_client)
        await client.get_domestic_executions(account_name="acct1")
        await client.get_domestic_executions(account_name="acct1")

    assert auth_headers == ["Bearer old-token", "Bearer refreshed-token"]
    assert auth.get_valid_token.await_count == 2
