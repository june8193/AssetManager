# -*- coding: utf-8 -*-
"""키움 API 휴장일 조회(AsyncKiwoomClient.check_holiday) 재시도 및 순수 MarketCalendar 분리 검증 테스트."""

import datetime
from unittest.mock import AsyncMock, patch
import httpx
import pytest
from src.backend.market.calendar import MarketCalendar
from src.kiwoom.client import AsyncKiwoomClient


def test_market_calendar_has_no_network_api_dependency():
    """순수 MarketCalendar 모듈에서 외부 네트워크 호출 메서드가 제거되었는지 검증합니다."""
    assert not hasattr(MarketCalendar, "query_kiwoom_holiday_api")
    assert not hasattr(MarketCalendar, "get_market_holiday_info_with_api")


@pytest.mark.asyncio
async def test_check_holiday_success_first_try(monkeypatch):
    """1차 시도에서 정상 응답 시 즉시 결과를 반환하는지 검증합니다."""
    monkeypatch.setattr(
        "src.kiwoom.auth.KiwoomAuthManager.get_valid_token",
        AsyncMock(return_value="mock_token"),
    )

    mock_response = httpx.Response(
        status_code=200,
        json={
            "return_code": 0,
            "return_msg": "정상",
            "stk_dt_pole_chart_qry": [{"dt": "20260827", "open_prc": "30000"}],
        },
        request=httpx.Request("POST", "https://api.kiwoom.com/api/dostk/chart"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        async with AsyncKiwoomClient() as client:
            result = await client.check_holiday(datetime.date(2026, 8, 27), country="KR")
        assert result is False
        assert mock_post.call_count == 1
        _, kwargs = mock_post.call_args
        assert kwargs.get("timeout") == 10.0


@pytest.mark.asyncio
async def test_check_holiday_retry_on_timeout_success(monkeypatch):
    """1차 시도에서 타임아웃 발생 후 2차 시도에서 성공하는 경우 정상 처리되는지 검증합니다."""
    monkeypatch.setattr(
        "src.kiwoom.auth.KiwoomAuthManager.get_valid_token",
        AsyncMock(return_value="mock_token"),
    )

    success_response = httpx.Response(
        status_code=200,
        json={
            "return_code": 0,
            "return_msg": "정상",
            "stk_dt_pole_chart_qry": [{"dt": "20260827", "open_prc": "30000"}],
        },
        request=httpx.Request("POST", "https://api.kiwoom.com/api/dostk/chart"),
    )

    timeout_err = httpx.ReadTimeout("Request timed out (10.0s)")
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post, \
         patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        mock_post.side_effect = [timeout_err, success_response]

        async with AsyncKiwoomClient() as client:
            result = await client.check_holiday(datetime.date(2026, 8, 27), country="KR")
        assert result is False
        assert mock_post.call_count == 2
        mock_sleep.assert_called_once_with(1.0)


@pytest.mark.asyncio
async def test_check_holiday_retry_exhausted_raises_with_detail(monkeypatch):
    """최대 2회 재시도(총 3회 시도) 후에도 모두 실패할 경우, 상세 원인을 포함한 RuntimeError가 발생하는지 검증합니다."""
    monkeypatch.setattr(
        "src.kiwoom.auth.KiwoomAuthManager.get_valid_token",
        AsyncMock(return_value="mock_token"),
    )

    timeout_err = httpx.ReadTimeout("Request timed out")
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post, \
         patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        mock_post.side_effect = [timeout_err, timeout_err, timeout_err]

        async with AsyncKiwoomClient() as client:
            with pytest.raises(RuntimeError) as exc_info:
                await client.check_holiday(datetime.date(2026, 8, 27), country="KR")

        assert "키움 API를 통한 휴장일 판단에 실패했습니다" in str(exc_info.value)
        assert "ReadTimeout" in str(exc_info.value) or "타임아웃" in str(exc_info.value)
        assert mock_post.call_count == 3
        assert mock_sleep.call_count == 2


@pytest.mark.asyncio
async def test_check_holiday_return_code_error_detail(monkeypatch):
    """키움 API에서 return_code 에러 반환 시 상세 메시지가 예외에 포함되는지 검증합니다."""
    monkeypatch.setattr(
        "src.kiwoom.auth.KiwoomAuthManager.get_valid_token",
        AsyncMock(return_value="mock_token"),
    )

    error_response = httpx.Response(
        status_code=200,
        json={
            "return_code": "E10001",
            "return_msg": "서비스 점검 중입니다.",
        },
        request=httpx.Request("POST", "https://api.kiwoom.com/api/dostk/chart"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post, \
         patch("asyncio.sleep", new_callable=AsyncMock):
        mock_post.return_value = error_response

        async with AsyncKiwoomClient() as client:
            with pytest.raises(RuntimeError) as exc_info:
                await client.check_holiday(datetime.date(2026, 8, 27), country="KR")

        assert "서비스 점검 중입니다" in str(exc_info.value) or "E10001" in str(exc_info.value)
        assert mock_post.call_count == 3


@pytest.mark.asyncio
async def test_check_holiday_us_success(monkeypatch):
    """미국(US) 시장에 대해 AsyncKiwoomClient.check_holiday 정상 동작 검증."""
    monkeypatch.setattr(
        "src.kiwoom.auth.KiwoomAuthManager.get_valid_token",
        AsyncMock(return_value="mock_token"),
    )

    mock_response = httpx.Response(
        status_code=200,
        json={
            "return_code": 0,
            "return_msg": "정상",
            "result_list": [{"dt": "20260827", "close_prc": "550"}],
        },
        request=httpx.Request("POST", "https://api.kiwoom.com/api/us/chart"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        async with AsyncKiwoomClient() as client:
            is_holiday = await client.check_holiday(datetime.date(2026, 8, 27), country="US")
        assert is_holiday is False
        assert mock_post.call_count == 1
        _, kwargs = mock_post.call_args
        assert kwargs.get("timeout") == 10.0


@pytest.mark.asyncio
async def test_check_holiday_invalid_country(monkeypatch):
    """지원하지 않는 국가 코드 전달 시 ValueError가 발생하는지 검증합니다."""
    monkeypatch.setattr(
        "src.kiwoom.auth.KiwoomAuthManager.get_valid_token",
        AsyncMock(return_value="mock_token"),
    )

    async with AsyncKiwoomClient() as client:
        with pytest.raises(ValueError, match="지원하지 않는 국가 코드"):
            await client.check_holiday(datetime.date(2026, 8, 27), country="JP")


@pytest.mark.asyncio
async def test_check_holiday_token_failure(monkeypatch):
    """토큰 발급 실패 시 RuntimeError가 발생하는지 검증합니다."""
    monkeypatch.setattr(
        "src.kiwoom.auth.KiwoomAuthManager.get_valid_token",
        AsyncMock(side_effect=Exception("인증 서버 응답 없음")),
    )

    async with AsyncKiwoomClient() as client:
        with pytest.raises(RuntimeError, match="키움 토큰 발급에 실패했습니다"):
            await client.check_holiday(datetime.date(2026, 8, 27), country="KR")


@pytest.mark.asyncio
async def test_check_holiday_token_error_includes_exception_type(monkeypatch):
    """토큰 발급 중 빈 메시지의 ReadTimeout 발생 시 예외 클래스명이 에러 메시지에 포함되는지 검증합니다."""
    monkeypatch.setattr(
        "src.kiwoom.auth.KiwoomAuthManager.get_valid_token",
        AsyncMock(side_effect=httpx.ReadTimeout("")),
    )

    async with AsyncKiwoomClient() as client:
        with pytest.raises(RuntimeError) as exc_info:
            await client.check_holiday(datetime.date(2026, 8, 27), country="KR")

    msg = str(exc_info.value)
    assert "키움 토큰 발급에 실패했습니다" in msg
    assert "ReadTimeout" in msg
