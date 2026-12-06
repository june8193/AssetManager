# -*- coding: utf-8 -*-
"""네이버 뉴스 검색 API를 사용하여 특정 쿼리의 뉴스와 원문 본문을 수집해 마크다운으로 출력하는 CLI 스크립트입니다."""

import argparse
import asyncio
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
import io
from pathlib import Path
import sys
from typing import Any
import httpx

# 프로젝트 루트 디렉터리를 sys.path에 추가하여 src/scripts 모듈 임포트 보장
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.article_extractor import (
    clean_text,
    fetch_articles_bodies,
    format_markdown_news_item,
)
from src.asset_query import AssetQueryError as AssetClientError
from src.backend.config import get_settings


def _extract_pub_date(pub_date_str: str) -> str:
    """RFC 822 발행일 문자열에서 YYYY-MM-DD 날짜를 추출합니다.

    Args:
        pub_date_str: RFC 822 형식의 뉴스 발행 일시

    Returns:
        'YYYY-MM-DD' 문자열. 파싱 실패 시 빈 문자열 반환.
    """
    if not pub_date_str:
        return ""
    try:
        dt = parsedate_to_datetime(pub_date_str)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return ""


def _compare_pub_date(pub_date_str: str, target_date_str: str) -> int:
    """뉴스 발행일(RFC 822)과 지정한 특정 날짜(YYYY-MM-DD)의 선후 관계를 비교합니다.

    Args:
        pub_date_str: RFC 822 형식의 뉴스 발행 일시 (예: 'Fri, 19 Jun 2026 15:30:00 +0900')
        target_date_str: 비교 대상 날짜 문자열 (YYYY-MM-DD)

    Returns:
        1: 뉴스 발행일이 대상 날짜보다 미래인 경우 (pub_date > target_date)
        0: 날짜가 일치하거나 파싱할 수 없는 경우 (pub_date == target_date)
        -1: 뉴스 발행일이 대상 날짜보다 과거인 경우 (pub_date < target_date)
    """
    if not pub_date_str or not target_date_str:
        return 0
    extracted_date = _extract_pub_date(pub_date_str)
    if not extracted_date:
        return 0
    if extracted_date > target_date_str:
        return 1
    if extracted_date < target_date_str:
        return -1
    return 0


def _match_pub_date(pub_date_str: str, target_date_str: str) -> bool:
    """뉴스 발행일(RFC 822)이 지정한 특정 날짜(YYYY-MM-DD)와 일치하는지 비교합니다.

    Args:
        pub_date_str: RFC 822 형식의 뉴스 발행 일시 (예: 'Fri, 19 Jun 2026 15:30:00 +0900')
        target_date_str: 비교 대상 날짜 문자열 (YYYY-MM-DD)

    Returns:
        날짜가 일치하면 True, 그렇지 않거나 에러 발생 시 False
    """
    return _compare_pub_date(pub_date_str, target_date_str) == 0


async def _fetch_naver_news_page(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    params: dict[str, Any],
    max_retries: int = 3,
) -> dict[str, Any]:
    """네이버 뉴스 검색 API를 호출하며, 429 Too Many Requests 발생 시 백오프 재시도합니다.

    Args:
        client: httpx 비동기 클라이언트
        url: 요청 대상 API URL
        headers: 요청 헤더 (클라이언트 ID 및 시크릿)
        params: 쿼리 파라미터 (query, display, start, sort)
        max_retries: 최대 재시도 횟수 (기본값: 3)

    Returns:
        네이버 검색 API 응답 딕셔너리

    Raises:
        httpx.HTTPStatusError: 재시도 후에도 비정상 응답이 지속되는 경우
    """
    for attempt in range(max_retries):
        response = await client.get(url, headers=headers, params=params)
        if response.status_code == 429 and attempt < max_retries - 1:
            await asyncio.sleep(0.5 * (2**attempt))
            continue
        response.raise_for_status()
        return response.json()
    response.raise_for_status()
    return {}


def _resolve_date_range(
    target_date: str | None,
    days: int | None,
    reference_date: str | None,
) -> tuple[str | None, str | None]:
    """단일 일자 또는 최근 N일 필터를 (start_date, end_date) 범위로 해석합니다.

    Args:
        target_date: 특정 날짜 필터 (YYYY-MM-DD)
        days: 기준일 포함 최근 N일 필터
        reference_date: 기준일 (YYYY-MM-DD, 미지정 시 target_date 또는 오늘)

    Returns:
        (start_date, end_date) 튜플. 필터 미지정 시 (None, None).

    Raises:
        AssetClientError: days가 1 미만이거나 날짜 형식이 잘못된 경우
    """
    if days is not None:
        if days < 1:
            raise AssetClientError("--days 인자는 1 이상의 정수여야 합니다.")
        end_date = reference_date or target_date or datetime.now().strftime("%Y-%m-%d")
        try:
            end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError as exc:
            raise AssetClientError(f"유효하지 않은 기준일 형식입니다 (YYYY-MM-DD 필요): {end_date}") from exc
        start_date = (end_dt - timedelta(days=days - 1)).strftime("%Y-%m-%d")
        return start_date, end_date

    if target_date:
        return target_date, target_date

    return None, None


async def search_naver_news(
    query: str,
    display: int = 10,
    sort: str = "date",
    target_date: str | None = None,
    fetch_body: bool = True,
    max_chars: int = 1500,
    days: int | None = None,
    reference_date: str | None = None,
) -> list[dict[str, Any]]:
    """네이버 뉴스 검색 API를 호출하고 필요 시 기사 원문 본문을 수집해 반환합니다.

    날짜 필터(target_date 또는 days)가 지정된 경우, 해당 기간의 기사만 수집하기 위해
    페이지네이션(start 파라미터)을 수행하며, sort='date'인 경우 기간 이전 날짜 도달 시 조기 종료합니다.

    Args:
        query: 검색 키워드
        display: 가져올 최대 기사 개수
        sort: 정렬 방식 (date, sim)
        target_date: 특정 날짜 필터 (YYYY-MM-DD, 생략 시 필터 없음)
        fetch_body: 기사 원문 본문 수집 여부 (기본값: True)
        max_chars: 원문 본문 최대 문자 수 (기본값: 1500)
        days: 기준일 포함 최근 N일 이내 기사 필터 (생략 시 필터 없음)
        reference_date: days 필터의 기준일 (YYYY-MM-DD, 생략 시 target_date 또는 오늘)

    Returns:
        정제된 뉴스 항목 리스트. 각 항목은 title, link, description, pubDate, pub_date, body 키를 포함합니다.

    Raises:
        AssetClientError: 설정 누락, 잘못된 날짜 인자, HTTP 호출 실패 또는 네트워크 오류 발생 시
    """
    settings = get_settings()
    client_id = settings.naver.client_id
    client_secret = settings.naver.client_secret

    if not client_id or not client_secret:
        raise AssetClientError("네이버 API client_id 또는 client_secret 설정이 누락되었습니다.")

    start_date, end_date = _resolve_date_range(target_date, days, reference_date)
    has_date_filter = start_date is not None and end_date is not None

    url = "https://openapi.naver.com/v1/search/news.json"
    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }

    results: list[dict[str, Any]] = []
    max_start = 1000  # 네이버 뉴스 검색 API start 파라미터 최대치
    page_size = 100 if has_date_filter else display
    current_start = 1

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            while current_start <= max_start and len(results) < display:
                params = {
                    "query": query,
                    "display": page_size,
                    "start": current_start,
                    "sort": sort,
                }

                data = await _fetch_naver_news_page(client, url, headers, params)
                items = data.get("items", [])
                if not items:
                    break

                stop_early = False
                for item in items:
                    pub_date_str = item.get("pubDate", "")

                    if has_date_filter and start_date and end_date:
                        if _compare_pub_date(pub_date_str, end_date) > 0:
                            continue
                        if _compare_pub_date(pub_date_str, start_date) < 0:
                            if sort == "date":
                                stop_early = True
                                break
                            continue

                    results.append(
                        {
                            "title": clean_text(item.get("title", "")),
                            "link": item.get("link", ""),
                            "originallink": item.get("originallink", ""),
                            "description": clean_text(item.get("description", "")),
                            "pubDate": pub_date_str,
                            "pub_date": _extract_pub_date(pub_date_str),
                            "body": "",
                        }
                    )

                    if len(results) >= display:
                        break

                if stop_early or not has_date_filter or len(results) >= display:
                    break

                current_start += page_size

        if fetch_body and results:
            bodies = await fetch_articles_bodies(
                [item.get("link", "") for item in results],
                max_chars=max_chars,
            )
            for item, body in zip(results, bodies):
                item["body"] = body

        return results

    except httpx.HTTPStatusError as exc:
        raise AssetClientError(
            f"네이버 뉴스 API 호출 실패 (HTTP 오류 코드: {exc.response.status_code})"
        ) from exc
    except httpx.RequestError as exc:
        raise AssetClientError(f"네이버 뉴스 API 서버 연결 네트워크 오류: {exc}") from exc
    except Exception as exc:
        raise AssetClientError(f"네이버 뉴스 조회 중 오류 발생: {exc}") from exc


def format_news_item(item: dict[str, Any]) -> str:
    """뉴스 항목을 마크다운 형식으로 포맷팅합니다.

    Args:
        item: 정제된 뉴스 항목 딕셔너리

    Returns:
        마크다운 형식의 단일 뉴스 문자열
    """
    pub_date = item.get("pub_date", "")
    meta = f"({pub_date})" if pub_date else ""
    return format_markdown_news_item(
        title=item.get("title", ""),
        link=item.get("link", ""),
        meta=meta,
        body=item.get("body", ""),
        fallback_summary=item.get("description", ""),
    )


async def main_async() -> None:
    """CLI 메인 비동기 실행 함수입니다."""
    parser = argparse.ArgumentParser(
        description="Query Naver News API and output formatted Markdown with article body."
    )
    parser.add_argument("--query", "-q", required=True, help="Search keyword query")
    parser.add_argument(
        "--display", "-d", type=int, default=10, help="Maximum number of items to display"
    )
    parser.add_argument(
        "--sort", "-s", choices=["date", "sim"], default="date", help="Sorting method"
    )
    parser.add_argument(
        "--date", "-t", default="", help="Specific date filter (YYYY-MM-DD), default is empty"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="Filter news published within the last N days (inclusive of reference date)",
    )
    parser.add_argument(
        "--no-body",
        action="store_true",
        help="Skip fetching full article body and use API snippet only",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=1500,
        help="Maximum character length for extracted article body (0 for unlimited)",
    )

    args = parser.parse_args()

    try:
        results = await search_naver_news(
            query=args.query,
            display=args.display,
            sort=args.sort,
            target_date=args.date if args.date else None,
            fetch_body=not args.no_body,
            max_chars=args.max_chars,
            days=args.days,
        )

        for item in results:
            print(format_news_item(item))

    except AssetClientError as err:
        print(f"Error querying news: {err}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    """CLI 메인 진입점 함수입니다."""
    if sys.platform == "win32" and "pytest" not in sys.modules:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
