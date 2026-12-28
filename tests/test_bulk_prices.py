# -*- coding: utf-8 -*-
"""비동기 키움 게이트웨이(AsyncKiwoomClient)의 Bulk 종목 시세 조회 테스트."""

import json

import httpx
import pytest

from src.kiwoom.client import AsyncKiwoomClient


@pytest.mark.asyncio
async def test_get_bulk_stock_info_success():
    """여러 종목의 정보를 비동기 게이트웨이로 성공적으로 조회하는지 테스트합니다."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "return_code": 0,
                "return_msg": "정상처리",
                "atn_stk_infr": [
                    {"stk_cd": "005930", "stk_nm": "삼성전자", "cur_prc": "-214500"},
                    {"stk_cd": "000660", "stk_nm": "SK하이닉스", "cur_prc": "+1166000"},
                ],
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AsyncKiwoomClient(base_url="https://api.kiwoom.com", http_client=http_client)
        result = await client.get_bulk_stock_info(["005930", "000660"], token="test_token")

    assert result is not None
    assert result["return_code"] == 0
    assert "atn_stk_infr" in result
    assert len(result["atn_stk_infr"]) == 2
    assert result["atn_stk_infr"][0]["stk_cd"] == "005930"
    assert result["atn_stk_infr"][1]["cur_prc"] == "+1166000"


@pytest.mark.asyncio
async def test_get_bulk_stock_info_format_conversion():
    """리스트 입력 시 파이프(|) 구분자 문자열로 변환하여 요청하는지 확인합니다."""
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"return_code": 0})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = AsyncKiwoomClient(base_url="https://api.kiwoom.com", http_client=http_client)
        await client.get_bulk_stock_info(["005930", "000660", "035420"], token="test_token")

    assert captured["headers"]["api-id"] == "ka10095"
    assert captured["headers"]["cont-yn"] == "N"
    assert captured["headers"]["next-key"] == ""
    assert captured["body"]["stk_cd"] == "005930|000660|035420"
