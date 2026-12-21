# -*- coding: utf-8 -*-
"""거래 내역 조회를 위한 MCP 도구 함수 모음입니다.
백엔드 API 서버를 호출하여 데이터를 가져옵니다.
"""

from typing import Optional
from src.mcp.client import get_query_adapter


async def get_transactions(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
) -> dict:
    """전체 거래 및 리밸런싱 관련 매수/매도 거래 내역 목록을 조회합니다.

    Args:
        start_date (str, optional): 조회 시작일 (YYYY-MM-DD)
        end_date (str, optional): 조회 종료일 (YYYY-MM-DD)

    Returns:
        dict: 일자 정렬된 상세 거래 내역 목록
    """
    try:
        resp = await get_query_adapter().get_transactions(start_date=start_date, end_date=end_date)
        return resp.model_dump()
    except Exception as e:
        return {"error": f"거래 내역 조회 중 오류 발생: {str(e)}"}
