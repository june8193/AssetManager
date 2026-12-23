# -*- coding: utf-8 -*-
"""뉴스 검색 공용 서비스(news_service) 단위 테스트 모듈입니다."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.backend.services import news_service
from src.backend.services.news_service import (
    NewsServiceError,
    search_kr_news,
    search_us_news,
)


def _fake_naver_settings(client_id: str = "test_id", client_secret: str = "test_secret") -> SimpleNamespace:
    return SimpleNamespace(naver=SimpleNamespace(client_id=client_id, client_secret=client_secret))


@pytest.mark.asyncio
async def test_search_kr_news_returns_spec_json_and_fetches_bodies() -> None:
    """국내 뉴스 검색 시 스펙에 맞는 JSON 구조와 원문 본문을 반환합니다."""
    api_payload = {
        "items": [
            {
                "title": "<b>코스피</b>, 외국인 매수세에 상승 마감",
                "link": "https://n.news.naver.com/mnews/article/001/0001",
                "originallink": "https://example.com/1",
                "description": "코스피가 상승 마감했다.",
                "pubDate": "Wed, 23 Dec 2026 15:40:00 +0900",
            }
        ]
    }
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = api_payload
    mock_resp.raise_for_status.return_value = None
    empty_resp = MagicMock(status_code=200)
    empty_resp.json.return_value = {"items": []}
    empty_resp.raise_for_status.return_value = None

    mock_client = AsyncMock()
    mock_client.get.side_effect = [mock_resp, empty_resp]
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with (
        patch("src.backend.services.news_service.get_settings", return_value=_fake_naver_settings()),
        patch("src.backend.services.news_service.httpx.AsyncClient", return_value=mock_client),
        patch(
            "src.backend.services.news_service.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["추출된 기사 원문 본문"],
        ) as mock_bodies,
    ):
        result = await search_kr_news(query="코스피 마감", display=100, max_chars=7000, date="2026-12-23")

    # display=100 -> 50 클램핑, max_chars=7000 -> 5000 클램핑 검증
    mock_bodies.assert_awaited_once_with(
        ["https://n.news.naver.com/mnews/article/001/0001"],
        max_chars=5000,
    )
    assert result == {
        "query": "코스피 마감",
        "date_range": {"start_date": "2026-12-23", "end_date": "2026-12-23"},
        "count": 1,
        "items": [
            {
                "title": "코스피, 외국인 매수세에 상승 마감",
                "link": "https://n.news.naver.com/mnews/article/001/0001",
                "originallink": "https://example.com/1",
                "pub_date": "2026-12-23",
                "description": "코스피가 상승 마감했다.",
                "body": "추출된 기사 원문 본문",
            }
        ],
    }


@pytest.mark.asyncio
async def test_search_kr_news_validates_inputs_and_missing_credentials() -> None:
    """빈 쿼리, 잘못된 sort/date/days, 네이버 API 키 미설정 시 NewsServiceError를 발생시킵니다."""
    with pytest.raises(NewsServiceError):
        await search_kr_news(query="   ")

    with pytest.raises(NewsServiceError):
        await search_kr_news(query="코스피", sort="invalid")  # type: ignore[arg-type]

    with pytest.raises(NewsServiceError):
        await search_kr_news(query="코스피", days=0)

    with pytest.raises(NewsServiceError):
        await search_kr_news(query="코스피", date="2026/12/23")

    with patch("src.backend.services.news_service.get_settings", return_value=_fake_naver_settings("", "")):
        with pytest.raises(NewsServiceError):
            await search_kr_news(query="코스피")


@pytest.mark.asyncio
async def test_search_kr_news_retries_on_429_with_exponential_backoff() -> None:
    """네이버 API 429 응답 시 지수 백오프 재시도 후 정상 결과를 반환합니다."""
    resp_429 = MagicMock(status_code=429)
    resp_200 = MagicMock(status_code=200)
    resp_200.json.return_value = {
        "items": [
            {
                "title": "재시도 성공 기사",
                "link": "https://n.news.naver.com/1",
                "originallink": "https://example.com/1",
                "description": "요약",
                "pubDate": "Wed, 23 Dec 2026 10:00:00 +0900",
            }
        ]
    }
    resp_200.raise_for_status.return_value = None

    mock_client = AsyncMock()
    mock_client.get.side_effect = [resp_429, resp_429, resp_200]
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with (
        patch("src.backend.services.news_service.get_settings", return_value=_fake_naver_settings()),
        patch("src.backend.services.news_service.httpx.AsyncClient", return_value=mock_client),
        patch("src.backend.services.news_service.asyncio.sleep", new_callable=AsyncMock) as mock_sleep,
    ):
        result = await search_kr_news(query="코스피", fetch_body=False)

    assert mock_client.get.call_count == 3
    assert [c.args[0] for c in mock_sleep.call_args_list] == [0.5, 1.0]
    assert result["count"] == 1
    assert result["items"][0]["body"] == ""


@pytest.mark.asyncio
async def test_search_kr_news_date_range_pagination_and_early_exit() -> None:
    """days/date 필터 시 페이지네이션을 수행하고 sort='date'에서 범위 이전 날짜 도달 시 조기 종료합니다."""
    page1 = {
        "items": [
            {
                "title": "미래 기사(제외)",
                "link": "https://n.news.naver.com/future",
                "originallink": "",
                "description": "제외",
                "pubDate": "Thu, 24 Dec 2026 09:00:00 +0900",
            },
            {
                "title": "기준일 기사",
                "link": "https://n.news.naver.com/in1",
                "originallink": "",
                "description": "포함1",
                "pubDate": "Wed, 23 Dec 2026 15:00:00 +0900",
            },
        ]
    }
    page2 = {
        "items": [
            {
                "title": "기간 내 과거 기사",
                "link": "https://n.news.naver.com/in2",
                "originallink": "",
                "description": "포함2",
                "pubDate": "Tue, 22 Dec 2026 12:00:00 +0900",
            },
            {
                "title": "범위 이전 기사(조기종료)",
                "link": "https://n.news.naver.com/old",
                "originallink": "",
                "description": "종료",
                "pubDate": "Mon, 21 Dec 2026 12:00:00 +0900",
            },
        ]
    }
    resp1 = MagicMock(status_code=200)
    resp1.json.return_value = page1
    resp2 = MagicMock(status_code=200)
    resp2.json.return_value = page2

    mock_client = AsyncMock()
    mock_client.get.side_effect = [resp1, resp2]
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with (
        patch("src.backend.services.news_service.get_settings", return_value=_fake_naver_settings()),
        patch("src.backend.services.news_service.httpx.AsyncClient", return_value=mock_client),
    ):
        result = await search_kr_news(
            query="코스피",
            display=10,
            sort="date",
            date="2026-12-23",
            days=2,
            fetch_body=False,
        )

    assert mock_client.get.call_count == 2
    assert result["date_range"] == {"start_date": "2026-12-22", "end_date": "2026-12-23"}
    assert [item["title"] for item in result["items"]] == ["기준일 기사", "기간 내 과거 기사"]


@pytest.mark.asyncio
async def test_search_us_news_uses_to_thread_and_returns_spec_json() -> None:
    """미국 뉴스 검색 시 yfinance를 asyncio.to_thread로 격리하고 스펙 JSON과 원문 본문을 반환합니다."""
    ticker_mock = MagicMock()
    ticker_mock.news = [
        {
            "content": {
                "title": "S&P 500 closes higher on tech rally",
                "summary": "<p>Tech stocks rallied &amp; lifted indices.</p>",
                "pubDate": "2026-12-22T21:00:00Z",
                "clickThroughUrl": {"url": "https://finance.yahoo.com/news/sp500"},
                "provider": {"displayName": "Reuters"},
            }
        }
    ]

    with (
        patch("src.backend.services.news_service.asyncio.to_thread", wraps=news_service.asyncio.to_thread) as mock_to_thread,
        patch("src.backend.services.news_service.yf.Ticker", return_value=ticker_mock),
        patch(
            "src.backend.services.news_service.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["Full English article body."],
        ) as mock_bodies,
    ):
        result = await search_us_news(ticker="  ", limit=50, max_chars=8000)

    mock_to_thread.assert_awaited_once()
    mock_bodies.assert_awaited_once_with(["https://finance.yahoo.com/news/sp500"], max_chars=5000)
    assert result == {
        "ticker": "^GSPC",
        "count": 1,
        "items": [
            {
                "title": "S&P 500 closes higher on tech rally",
                "link": "https://finance.yahoo.com/news/sp500",
                "publisher": "Reuters",
                "pub_date": "2026-12-22",
                "summary": "Tech stocks rallied & lifted indices.",
                "body": "Full English article body.",
            }
        ],
    }


@pytest.mark.asyncio
async def test_search_us_news_search_fallback_dedup_sort_and_days_filter() -> None:
    """Ticker.news 실패 시 yf.Search 폴백, 중복 제거, 최신순 정렬 및 days 필터링을 수행합니다."""
    ticker_mock = MagicMock()
    type(ticker_mock).news = property(
        lambda self: (_ for _ in ()).throw(RuntimeError("Yahoo down"))
    )

    # 기준 시각: 2026-12-23T00:00:00Z = 1798070400 (단순 epoch 비교용)
    now_ts = 1798070400.0
    search_mock = SimpleNamespace(
        news=[
            {
                "title": "Old article (filtered out)",
                "link": "https://finance.yahoo.com/news/old",
                "publisher": "AP",
                "providerPublishTime": now_ts - (5 * 86400),
            },
            {
                "title": "Older within range",
                "link": "https://finance.yahoo.com/news/older",
                "publisher": "Bloomberg",
                "providerPublishTime": now_ts - 7200,
            },
            {
                "title": "Duplicate link ignored",
                "link": "https://finance.yahoo.com/news/older",
                "publisher": "Bloomberg",
                "providerPublishTime": now_ts - 3600,
            },
            {
                "title": "Newest article",
                "link": "https://finance.yahoo.com/news/newest",
                "publisher": "CNBC",
                "providerPublishTime": now_ts - 1800,
            },
        ]
    )

    with (
        patch("src.backend.services.news_service.yf.Ticker", return_value=ticker_mock),
        patch("src.backend.services.news_service.yf.Search", return_value=search_mock) as mock_search,
        patch("src.backend.services.news_service.time.time", return_value=now_ts),
    ):
        result = await search_us_news(ticker="NVDA", limit=5, days=2, fetch_body=False)

    mock_search.assert_called_once_with("NVDA")
    assert result["ticker"] == "NVDA"
    assert result["count"] == 2
    assert [item["title"] for item in result["items"]] == [
        "Newest article",
        "Older within range",
    ]
    assert all(item["body"] == "" for item in result["items"])


@pytest.mark.asyncio
async def test_search_us_news_validates_invalid_days() -> None:
    """days가 1 미만이면 NewsServiceError를 발생시킵니다."""
    with pytest.raises(NewsServiceError):
        await search_us_news(ticker="AAPL", days=0)
