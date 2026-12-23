# -*- coding: utf-8 -*-
"""한·미 종목 실적발표 예정일·분기 재무·ETF 메타 조회를 위한 MCP 도구 모듈입니다."""

from src.backend.services.fundamentals_service import (
    get_stock_fundamentals as svc_get_stock_fundamentals,
)


async def get_stock_fundamentals(ticker: str) -> dict:
    """한·미 개별 주식의 차기 실적발표 예정일·최근 분기 재무 지표 또는 ETF 메타 정보를 조회합니다.

    국내 6자리 종목코드 입력 시 코스피(.KS)를 우선 조회한 뒤 데이터 부재 시 코스닥(.KQ)으로 자동 폴백합니다.

    Args:
        ticker (str): 조회할 미국 티커 심볼(예: 'GOOGL', 'SOXQ') 또는 국내 6자리 종목코드(예: '005930')

    Returns:
        dict: 일반 주식 4대 재무 지표 또는 ETF 메타 정보, 실패 시 error 딕셔너리
    """
    try:
        return await svc_get_stock_fundamentals(ticker=ticker)
    except Exception as e:
        return {"error": f"종목 펀더멘털 조회 중 오류 발생: {str(e)}"}
