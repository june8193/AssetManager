# -*- coding: utf-8 -*-
"""국내(네이버 Open API)·미국(Yahoo Finance) 뉴스 검색 공용 서비스 모듈입니다."""

import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import time
from typing import Any, Literal, Optional

import httpx
import yfinance as yf

from src.backend.config import get_settings
from src.backend.services.article_extractor_service import (
    clean_text,
    fetch_articles_bodies,
)

NAVER_NEWS_API_URL = "https://openapi.naver.com/v1/search/news.json"
DEFAULT_US_TICKER = "^GSPC"
MAX_KR_DISPLAY = 50
MAX_US_LIMIT = 30
MAX_BODY_CHARS = 5000


class NewsServiceError(Exception):
    """뉴스 검색 서비스 입력 검증 또는 외부 API 호출 실패 시 발생하는 예외입니다."""


def _clamp_max_chars(max_chars: int) -> int:
    """원문 본문 최대 문자 수를 규격에 맞게 보정합니다 (0 이하 무제한, 양수 시 최대 5000)."""
    if max_chars <= 0:
        return max_chars
    return min(max_chars, MAX_BODY_CHARS)


def _extract_pub_date(pub_date_str: str) -> str:
    """RFC 822 발행일 문자열에서 YYYY-MM-DD 날짜를 추출합니다."""
    if not pub_date_str:
        return ""
    try:
        dt = parsedate_to_datetime(pub_date_str)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return ""


def _compare_pub_date(pub_date_str: str, target_date_str: str) -> int:
    """뉴스 발행일(RFC 822)과 대상 날짜(YYYY-MM-DD)의 선후 관계를 비교합니다."""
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


def _resolve_kr_date_range(
    target_date: Optional[str],
    days: Optional[int],
) -> tuple[Optional[str], Optional[str]]:
    """단일 일자 또는 최근 N일 필터를 (start_date, end_date) 범위로 해석합니다."""
    if target_date is not None:
        cleaned_date = target_date.strip()
        if not cleaned_date:
            target_date = None
        else:
            try:
                datetime.strptime(cleaned_date, "%Y-%m-%d")
            except ValueError as exc:
                raise NewsServiceError(
                    f"유효하지 않은 날짜 형식입니다 (YYYY-MM-DD 필요): {target_date}"
                ) from exc
            target_date = cleaned_date

    if days is not None:
        if days < 1:
            raise NewsServiceError("days 인자는 1 이상의 정수여야 합니다.")
        end_date = target_date or datetime.now().strftime("%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()
        start_date = (end_dt - timedelta(days=days - 1)).strftime("%Y-%m-%d")
        return start_date, end_date

    if target_date is not None:
        return target_date, target_date

    return None, None


async def _fetch_naver_news_page(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    params: dict[str, Any],
    max_retries: int = 3,
) -> dict[str, Any]:
    """네이버 뉴스 검색 API를 호출하며 429 응답 시 지수 백오프 재시도합니다."""
    for attempt in range(max_retries):
        response = await client.get(NAVER_NEWS_API_URL, headers=headers, params=params)
        if response.status_code == 429 and attempt < max_retries - 1:
            await asyncio.sleep(0.5 * (2**attempt))
            continue
        response.raise_for_status()
        return response.json()
    response.raise_for_status()
    return {}


async def search_kr_news(
    query: str,
    display: int = 10,
    sort: Literal["date", "sim"] = "date",
    date: Optional[str] = None,
    days: Optional[int] = None,
    fetch_body: bool = True,
    max_chars: int = 1500,
) -> dict[str, Any]:
    """네이버 뉴스 검색 API를 호출하고 필요 시 기사 원문 본문을 수집해 반환합니다.

    Args:
        query: 검색 키워드 (필수, 공백 불가)
        display: 가져올 최대 기사 개수 (1~50 클램핑, 기본값: 10)
        sort: 정렬 방식 ('date' 또는 'sim', 기본값: 'date')
        date: 특정 날짜 또는 기준일 필터 (YYYY-MM-DD, 선택)
        days: 기준일 포함 최근 N일 이내 기사 필터 (1 이상, 선택)
        fetch_body: 기사 원문 본문 수집 여부 (기본값: True)
        max_chars: 원문 본문 최대 문자 수 (0 이하 무제한, 양수 시 최대 5000 클램핑)

    Returns:
        query, date_range, count, items 키를 포함한 검색 결과 딕셔너리

    Raises:
        NewsServiceError: 입력 검증 실패, API 설정 누락, HTTP 또는 네트워크 오류 시
    """
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        raise NewsServiceError("검색어(query)는 비어 있을 수 없습니다.")
    if sort not in ("date", "sim"):
        raise NewsServiceError(f"지원하지 않는 정렬 방식입니다: {sort}")

    clamped_display = max(1, min(MAX_KR_DISPLAY, display))
    clamped_max_chars = _clamp_max_chars(max_chars)
    start_date, end_date = _resolve_kr_date_range(date, days)

    settings = get_settings()
    client_id = settings.naver.client_id
    client_secret = settings.naver.client_secret
    if not client_id or not client_secret:
        raise NewsServiceError("네이버 API client_id 또는 client_secret 설정이 누락되었습니다.")

    headers = {
        "X-Naver-Client-Id": client_id,
        "X-Naver-Client-Secret": client_secret,
    }
    has_date_filter = start_date is not None and end_date is not None
    page_size = 100 if has_date_filter else clamped_display
    max_start = 1000
    current_start = 1
    items_out: list[dict[str, Any]] = []

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            while current_start <= max_start and len(items_out) < clamped_display:
                params = {
                    "query": cleaned_query,
                    "display": page_size,
                    "start": current_start,
                    "sort": sort,
                }
                data = await _fetch_naver_news_page(client, headers, params)
                raw_items = data.get("items", [])
                if not raw_items:
                    break

                stop_early = False
                for raw in raw_items:
                    pub_date_str = raw.get("pubDate", "")
                    if has_date_filter and start_date and end_date:
                        if _compare_pub_date(pub_date_str, end_date) > 0:
                            continue
                        if _compare_pub_date(pub_date_str, start_date) < 0:
                            if sort == "date":
                                stop_early = True
                                break
                            continue

                    items_out.append(
                        {
                            "title": clean_text(raw.get("title", "")),
                            "link": raw.get("link", ""),
                            "originallink": raw.get("originallink", ""),
                            "pub_date": _extract_pub_date(pub_date_str),
                            "description": clean_text(raw.get("description", "")),
                            "body": "",
                        }
                    )
                    if len(items_out) >= clamped_display:
                        break

                if stop_early or not has_date_filter or len(items_out) >= clamped_display:
                    break
                current_start += page_size

        if fetch_body and items_out:
            bodies = await fetch_articles_bodies(
                [item.get("link", "") for item in items_out],
                max_chars=clamped_max_chars,
            )
            for item, body in zip(items_out, bodies):
                item["body"] = body

        return {
            "query": cleaned_query,
            "date_range": {
                "start_date": start_date,
                "end_date": end_date,
            },
            "count": len(items_out),
            "items": items_out,
        }

    except NewsServiceError:
        raise
    except httpx.HTTPStatusError as exc:
        raise NewsServiceError(
            f"네이버 뉴스 API 호출 실패 (HTTP 오류 코드: {exc.response.status_code})"
        ) from exc
    except httpx.RequestError as exc:
        raise NewsServiceError(f"네이버 뉴스 API 서버 연결 네트워크 오류: {exc}") from exc
    except Exception as exc:
        raise NewsServiceError(f"네이버 뉴스 조회 중 오류 발생: {exc}") from exc


def _parse_us_publish_timestamp(item: dict[str, Any]) -> tuple[float, str]:
    """yfinance 뉴스 항목에서 발행 타임스탬프와 UTC 기준 날짜 문자열을 추출합니다."""
    content: dict[str, Any] = item.get("content") or {}
    iso_str = content.get("pubDate") or content.get("displayTime") or ""
    if isinstance(iso_str, str) and iso_str.strip():
        try:
            normalized_iso = iso_str.strip().replace("Z", "+00:00")
            dt = datetime.fromisoformat(normalized_iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt_utc = dt.astimezone(timezone.utc)
            return dt_utc.timestamp(), dt_utc.strftime("%Y-%m-%d")
        except Exception:
            pass

    epoch_val = item.get("providerPublishTime")
    if isinstance(epoch_val, (int, float)) and epoch_val > 0:
        try:
            dt_utc = datetime.fromtimestamp(float(epoch_val), tz=timezone.utc)
            return float(epoch_val), dt_utc.strftime("%Y-%m-%d")
        except Exception:
            pass

    return 0.0, ""


def _normalize_us_news_item(item: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    """Ticker.news와 Search.news 스키마를 단일 뉴스 딕셔너리 형식으로 정규화합니다."""
    content: dict[str, Any] = item.get("content") or {}
    title = clean_text(content.get("title") or item.get("title") or "")

    link = ""
    click_through = content.get("clickThroughUrl")
    if isinstance(click_through, dict):
        link = click_through.get("url", "") or ""
    if not link:
        canonical = content.get("canonicalUrl")
        if isinstance(canonical, dict):
            link = canonical.get("url", "") or ""
    if not link:
        link = item.get("link", "") or ""

    provider = content.get("provider")
    publisher = ""
    if isinstance(provider, dict):
        publisher = provider.get("displayName", "") or ""
    if not publisher:
        publisher = item.get("publisher") or "Yahoo Finance"

    raw_summary = content.get("summary") or content.get("description") or ""
    summary = clean_text(raw_summary, max_length=400) if raw_summary else ""
    pub_ts, pub_date = _parse_us_publish_timestamp(item)

    return pub_ts, {
        "title": title,
        "link": link.strip(),
        "publisher": publisher.strip(),
        "pub_date": pub_date,
        "summary": summary,
        "body": "",
    }


def _fetch_yfinance_raw_news(symbol: str) -> list[dict[str, Any]]:
    """동기 yfinance Ticker.news 우선 조회 및 실패/빈 결과 시 Search 폴백을 수행합니다."""
    raw_news: list[dict[str, Any]] | None = None
    try:
        yf_ticker = yf.Ticker(symbol)
        raw_news = yf_ticker.news
    except Exception:
        raw_news = None

    if not raw_news:
        search_query = "US stock market" if symbol == DEFAULT_US_TICKER else symbol
        search = yf.Search(search_query)
        raw_news = getattr(search, "news", []) or []

    return list(raw_news or [])


async def search_us_news(
    ticker: str = DEFAULT_US_TICKER,
    limit: int = 5,
    days: Optional[int] = None,
    fetch_body: bool = True,
    max_chars: int = 1500,
) -> dict[str, Any]:
    """Yahoo Finance에서 미국 시장 또는 종목 뉴스를 조회하고 원문 본문을 수집해 반환합니다.

    Args:
        ticker: 조회할 티커 심볼 (미입력/공백 시 기본값 '^GSPC')
        limit: 반환할 최대 뉴스 건수 (1~30 클램핑, 기본값: 5)
        days: 최근 N일 이내 기사만 유지하는 필터 (1 이상, 선택)
        fetch_body: 기사 원문 본문 수집 여부 (기본값: True)
        max_chars: 원문 본문 최대 문자 수 (0 이하 무제한, 양수 시 최대 5000 클램핑)

    Returns:
        ticker, count, items 키를 포함한 검색 결과 딕셔너리

    Raises:
        NewsServiceError: 입력 검증 실패 또는 yfinance 조회 중 오류 발생 시
    """
    if days is not None and days < 1:
        raise NewsServiceError("days 인자는 1 이상의 정수여야 합니다.")

    symbol = (ticker or DEFAULT_US_TICKER).strip() or DEFAULT_US_TICKER
    clamped_limit = max(1, min(MAX_US_LIMIT, limit))
    clamped_max_chars = _clamp_max_chars(max_chars)

    try:
        raw_news = await asyncio.to_thread(_fetch_yfinance_raw_news, symbol)
    except Exception as exc:
        raise NewsServiceError(f"미국 뉴스 조회 중 오류 발생: {exc}") from exc

    seen_keys: set[str] = set()
    candidates: list[tuple[float, dict[str, Any]]] = []
    for raw_item in raw_news:
        pub_ts, norm = _normalize_us_news_item(raw_item)
        if not norm["title"]:
            continue
        dedup_key = norm["link"] or norm["title"]
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        candidates.append((pub_ts, norm))

    candidates.sort(key=lambda pair: pair[0], reverse=True)

    if days is not None:
        cutoff = time.time() - (days * 86400)
        candidates = [(ts, item) for ts, item in candidates if ts >= cutoff]

    selected = [item for _, item in candidates[:clamped_limit]]
    if fetch_body and selected and any(item["link"] for item in selected):
        bodies = await fetch_articles_bodies(
            [item["link"] for item in selected],
            max_chars=clamped_max_chars,
        )
        for item, body in zip(selected, bodies):
            item["body"] = body

    return {
        "ticker": symbol,
        "count": len(selected),
        "items": selected,
    }
