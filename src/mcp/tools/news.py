# -*- coding: utf-8 -*-
"""국내(네이버)·미국(Yahoo Finance) 뉴스 검색을 위한 MCP 도구 함수 모음입니다."""

from typing import Literal, Optional

from src.backend.services.news_service import (
    search_kr_news as svc_search_kr_news,
    search_us_news as svc_search_us_news,
)


async def search_kr_news(
    query: str,
    display: int = 10,
    sort: Literal["date", "sim"] = "date",
    date: Optional[str] = None,
    days: Optional[int] = None,
    fetch_body: bool = True,
    max_chars: int = 1500,
) -> dict:
    """국내 시장·종목 네이버 뉴스와 기사 원문 본문을 검색합니다.

    Args:
        query (str): 검색 키워드 (필수, 공백 불가)
        display (int): 가져올 최대 기사 개수 (1~50, 기본값: 10)
        sort (Literal["date", "sim"]): 정렬 방식 ('date' 또는 'sim', 기본값: 'date')
        date (str, optional): 특정 날짜 또는 기준일 필터 (YYYY-MM-DD)
        days (int, optional): 기준일 포함 최근 N일 이내 기사 필터 (1 이상)
        fetch_body (bool): 기사 원문 본문 수집 여부 (기본값: True)
        max_chars (int): 원문 본문 최대 문자 수 (0 이하 무제한, 양수 시 최대 5000)

    Returns:
        dict: query, date_range, count, items 키를 포함한 검색 결과 또는 error 딕셔너리
    """
    try:
        return await svc_search_kr_news(
            query=query,
            display=display,
            sort=sort,
            date=date,
            days=days,
            fetch_body=fetch_body,
            max_chars=max_chars,
        )
    except Exception as e:
        return {"error": f"국내 뉴스 검색 중 오류 발생: {str(e)}"}


async def search_us_news(
    ticker: str = "^GSPC",
    limit: int = 5,
    days: Optional[int] = None,
    fetch_body: bool = True,
    max_chars: int = 1500,
) -> dict:
    """미국 시장 지수 또는 개별 종목 뉴스와 영문 기사 원문 본문을 검색합니다.

    Args:
        ticker (str): 조회할 티커 심볼 (기본값: '^GSPC')
        limit (int): 반환할 최대 뉴스 건수 (1~30, 기본값: 5)
        days (int, optional): 최근 N일 이내 기사만 유지하는 필터 (1 이상)
        fetch_body (bool): 기사 원문 본문 수집 여부 (기본값: True)
        max_chars (int): 원문 본문 최대 문자 수 (0 이하 무제한, 양수 시 최대 5000)

    Returns:
        dict: ticker, count, items 키를 포함한 검색 결과 또는 error 딕셔너리
    """
    try:
        return await svc_search_us_news(
            ticker=ticker,
            limit=limit,
            days=days,
            fetch_body=fetch_body,
            max_chars=max_chars,
        )
    except Exception as e:
        return {"error": f"미국 뉴스 검색 중 오류 발생: {str(e)}"}
