# -*- coding: utf-8 -*-
"""yfinance를 사용하여 미국 시장 뉴스와 기사 원문 본문을 수집해 마크다운 형태로 출력하는 CLI 스크립트입니다."""

import argparse
import asyncio
from datetime import datetime, timezone
import io
from pathlib import Path
import sys
import time
from typing import Any
import yfinance as yf

# 프로젝트 루트 디렉터리를 sys.path에 추가하여 src/scripts 모듈 임포트 보장
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.article_extractor import (
    clean_text,
    fetch_articles_bodies,
    format_markdown_news_item,
)


def parse_publish_timestamp(item: dict[str, Any]) -> tuple[float, str]:
    """yfinance 뉴스 항목에서 발행 타임스탬프와 UTC 기준 날짜 문자열을 추출합니다.

    Args:
        item: yfinance 뉴스 원본 딕셔너리

    Returns:
        (Unix 타임스탬프, 'YYYY-MM-DD' 형식 날짜) 튜플. 파싱 실패 시 (0.0, "").
    """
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


def normalize_news_item(item: dict[str, Any]) -> dict[str, Any]:
    """Ticker.news와 Search.news 스키마를 단일 뉴스 딕셔너리 형식으로 정규화합니다.

    Args:
        item: yfinance 뉴스 원본 항목

    Returns:
        title, link, publisher, summary, body, pub_ts, pub_date 키를 포함한 딕셔너리
    """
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

    pub_ts, pub_date = parse_publish_timestamp(item)

    return {
        "title": title,
        "link": link.strip(),
        "publisher": publisher.strip(),
        "summary": summary,
        "body": "",
        "pub_ts": pub_ts,
        "pub_date": pub_date,
    }


DEFAULT_TICKER = "^GSPC"


def _normalize_ticker(ticker: str | None) -> str:
    """티커 문자열을 정규화하고 공백/None인 경우 기본 지수 심볼을 반환합니다."""
    return (ticker or DEFAULT_TICKER).strip() or DEFAULT_TICKER


def fetch_us_news(
    limit: int = 5,
    max_days: int | None = None,
    fetch_body: bool = True,
    max_chars: int = 1500,
    now_ts: float | None = None,
    ticker: str = DEFAULT_TICKER,
) -> list[dict[str, Any]]:
    """미국 시장 또는 지정 티커 뉴스를 수집·정렬·필터링하고 기사 원문 본문을 추출해 반환합니다.

    Args:
        limit: 반환할 최대 뉴스 건수 (기본값: 5)
        max_days: 최근 N일 이내 기사만 유지하는 필터 (None이면 필터 없음)
        fetch_body: 기사 원문 본문 수집 여부 (기본값: True)
        max_chars: 추출할 원문 본문 최대 문자 수 (기본값: 1500)
        now_ts: 날짜 필터 기준 Unix 타임스탬프 (테스트 주입용, 기본값: 현재 시각)
        ticker: 조회할 티커 심볼 (기본값: '^GSPC')

    Returns:
        정규화 및 본문 추출이 완료된 뉴스 항목 리스트
    """
    symbol = _normalize_ticker(ticker)
    raw_news: list[dict[str, Any]] | None = None
    try:
        yf_ticker = yf.Ticker(symbol)
        raw_news = yf_ticker.news
    except Exception:
        raw_news = None

    if not raw_news:
        search_query = "US stock market" if symbol == DEFAULT_TICKER else symbol
        search = yf.Search(search_query)
        raw_news = getattr(search, "news", []) or []

    if not raw_news:
        return []

    seen_keys: set[str] = set()
    normalized: list[dict[str, Any]] = []
    for raw_item in raw_news:
        norm = normalize_news_item(raw_item)
        if not norm["title"]:
            continue
        dedup_key = norm["link"] or norm["title"]
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        normalized.append(norm)

    normalized.sort(key=lambda x: x["pub_ts"], reverse=True)

    if max_days is not None:
        ref_ts = now_ts if now_ts is not None else time.time()
        cutoff = ref_ts - (max_days * 86400)
        normalized = [item for item in normalized if item["pub_ts"] >= cutoff]

    selected = normalized[:limit]
    if not selected:
        return []

    if fetch_body and any(item["link"] for item in selected):
        bodies = asyncio.run(
            fetch_articles_bodies(
                [item["link"] for item in selected],
                max_chars=max_chars,
            )
        )
        for item, body in zip(selected, bodies):
            item["body"] = body

    return selected


def format_news_item(item: dict[str, Any]) -> str:
    """정규화된 뉴스 항목을 마크다운 형식으로 포맷팅합니다.

    Args:
        item: 정규화된 뉴스 항목 딕셔너리

    Returns:
        마크다운 형식의 단일 뉴스 문자열
    """
    publisher = item.get("publisher", "Yahoo Finance")
    pub_date = item.get("pub_date", "")
    meta = f"({publisher}, {pub_date})" if pub_date else f"({publisher})"
    return format_markdown_news_item(
        title=item.get("title", ""),
        link=item.get("link", ""),
        meta=meta,
        body=item.get("body", ""),
        fallback_summary=item.get("summary", ""),
    )


def run_query_us_news(
    limit: int = 5,
    max_days: int | None = None,
    fetch_body: bool = True,
    max_chars: int = 1500,
    ticker: str = DEFAULT_TICKER,
) -> None:
    """yfinance로부터 미국 시장(^GSPC) 또는 지정 티커 뉴스와 원문 본문을 조회하여 마크다운 목록 형식으로 출력합니다.

    Args:
        limit: 출력할 최대 뉴스 건수 (기본값: 5)
        max_days: 최근 N일 이내 기사만 필터링 (기본값: None)
        fetch_body: 기사 원문 본문 수집 여부 (기본값: True)
        max_chars: 추출할 원문 본문 최대 문자 수 (기본값: 1500)
        ticker: 조회할 티커 심볼 (기본값: '^GSPC')
    """
    symbol = _normalize_ticker(ticker)
    try:
        items = fetch_us_news(
            limit=limit,
            max_days=max_days,
            fetch_body=fetch_body,
            max_chars=max_chars,
            ticker=symbol,
        )
        if not items:
            if symbol == DEFAULT_TICKER:
                print("No news found for US market (^GSPC).")
            else:
                print(f"No news found for ticker ({symbol}).")
            return

        for item in items:
            print(format_news_item(item))

    except Exception as err:
        print(f"Error querying US news from yfinance: {err}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    """CLI 메인 진입점 함수입니다."""
    if sys.platform == "win32" and "pytest" not in sys.modules:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Query Yahoo Finance news for US market and output formatted Markdown with article body."
    )
    parser.add_argument(
        "--ticker",
        "-t",
        default=DEFAULT_TICKER,
        help=f"Target ticker symbol (default: {DEFAULT_TICKER})",
    )
    parser.add_argument(
        "--limit", "-l", type=int, default=5, help="Maximum number of news items to return"
    )
    parser.add_argument(
        "--days",
        "-d",
        type=int,
        default=None,
        help="Filter news published within the last N days",
    )
    parser.add_argument(
        "--no-body",
        action="store_true",
        help="Skip fetching full article body and use summary/metadata only",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=1500,
        help="Maximum character length for extracted article body (0 for unlimited)",
    )

    args = parser.parse_args()
    run_query_us_news(
        limit=args.limit,
        max_days=args.days,
        fetch_body=not args.no_body,
        max_chars=args.max_chars,
        ticker=args.ticker,
    )


if __name__ == "__main__":
    main()
