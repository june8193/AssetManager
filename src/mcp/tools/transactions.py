# -*- coding: utf-8 -*-
"""거래 내역 조회를 위한 MCP 도구 함수 모음입니다.
백엔드 거래 도메인 모듈(TransactionService)을 직접 호출합니다.
"""

from typing import Optional

from src.backend.services.transaction_service import TransactionService, serialize_transaction
from src.mcp.client import open_db_session, parse_optional_iso_date


async def get_transactions(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """전체 거래 및 리밸런싱 관련 매수/매도 거래 내역 목록을 조회합니다.

    Args:
        start_date (str, optional): 조회 시작일 (YYYY-MM-DD)
        end_date (str, optional): 조회 종료일 (YYYY-MM-DD)

    Returns:
        dict: 일자 정렬된 상세 거래 내역 목록
    """
    try:
        start_dt = parse_optional_iso_date(start_date)
        end_dt = parse_optional_iso_date(end_date)
        with open_db_session() as db:
            rows = TransactionService(db).get_transactions(
                start_date=start_dt,
                end_date=end_dt,
            )
            return {"transactions": [serialize_transaction(tx) for tx in rows]}
    except Exception as e:
        return {"error": f"거래 내역 조회 중 오류 발생: {str(e)}"}
