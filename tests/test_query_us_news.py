# -*- coding: utf-8 -*-
"""scripts/query_us_news.py 단위 테스트 모듈입니다."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scripts import query_us_news


def test_parse_publish_timestamp() -> None:
    """content.pubDate(ISO 8601)와 providerPublishTime(epoch) 파싱을 검증합니다."""
    item_iso = {"content": {"pubDate": "2026-12-04T21:30:00Z"}}
    ts_iso, date_iso = query_us_news.parse_publish_timestamp(item_iso)
    assert ts_iso > 0
    assert date_iso == "2026-12-04"

    item_epoch = {"providerPublishTime": 1796202381}
    ts_epoch, date_epoch = query_us_news.parse_publish_timestamp(item_epoch)
    assert ts_epoch == 1796202381.0
    assert date_epoch == "2026-12-02"

    assert query_us_news.parse_publish_timestamp({}) == (0.0, "")
    assert query_us_news.parse_publish_timestamp({"content": {"pubDate": "invalid"}}) == (0.0, "")


def test_normalize_news_item_ticker_and_search_schemas() -> None:
    """Ticker.news 신형 스키마와 Search.news 폴백 스키마 정규화를 검증합니다."""
    ticker_item = {
        "content": {
            "title": "S&P 500 climbs on tech rally",
            "summary": "<p>Tech stocks led gains &amp; lifted indices.</p>",
            "pubDate": "2026-12-05T14:00:00Z",
            "clickThroughUrl": {"url": "https://finance.yahoo.com/news/sp500-rally"},
            "provider": {"displayName": "Reuters"},
        }
    }
    norm_ticker = query_us_news.normalize_news_item(ticker_item)
    assert norm_ticker["title"] == "S&P 500 climbs on tech rally"
    assert norm_ticker["link"] == "https://finance.yahoo.com/news/sp500-rally"
    assert norm_ticker["publisher"] == "Reuters"
    assert norm_ticker["summary"] == "Tech stocks led gains & lifted indices."
    assert norm_ticker["body"] == ""
    assert norm_ticker["pub_date"] == "2026-12-05"
    assert norm_ticker["pub_ts"] > 0

    search_item = {
        "title": "Fed signals patience on rate cuts",
        "link": "https://finance.yahoo.com/news/fed-signals",
        "publisher": "Bloomberg",
        "providerPublishTime": 1796202381,
    }
    norm_search = query_us_news.normalize_news_item(search_item)
    assert norm_search["title"] == "Fed signals patience on rate cuts"
    assert norm_search["link"] == "https://finance.yahoo.com/news/fed-signals"
    assert norm_search["publisher"] == "Bloomberg"
    assert norm_search["summary"] == ""
    assert norm_search["body"] == ""
    assert norm_search["pub_date"] == "2026-12-02"
    assert norm_search["pub_ts"] == 1796202381.0


def test_run_query_us_news_fetches_full_body_for_ticker_news(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ticker.news도 기본적으로 fetch_articles_bodies로 원문 본문을 수집해 출력함을 검증합니다."""
    ticker_mock = MagicMock()
    ticker_mock.news = [
        {
            "content": {
                "title": "Wall Street closes higher",
                "summary": "Major indices ended in green.",
                "pubDate": "2026-12-05T21:00:00Z",
                "clickThroughUrl": {"url": "https://finance.yahoo.com/news/wall-street"},
                "provider": {"displayName": "CNBC"},
            }
        }
    ]

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=ticker_mock),
        patch(
            "scripts.query_us_news.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["Full article body paragraph from CNBC about the rally."],
        ) as mock_bodies,
    ):
        query_us_news.run_query_us_news(limit=5)

    mock_bodies.assert_awaited_once()
    captured = capsys.readouterr()
    assert captured.out.strip() == (
        "- [Wall Street closes higher](https://finance.yahoo.com/news/wall-street) (CNBC, 2026-12-05)\n"
        "  - 원문: Full article body paragraph from CNBC about the rally."
    )


def test_run_query_us_news_search_fallback_sorts_and_fetches_body(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ticker.news 실패 시 yf.Search 폴백으로 최신순 정렬 및 원문 본문 수집을 검증합니다."""
    ticker_mock = MagicMock()
    type(ticker_mock).news = property(
        lambda self: (_ for _ in ()).throw(RuntimeError("Yahoo down"))
    )

    search_mock = SimpleNamespace(
        news=[
            {
                "title": "Older article",
                "link": "https://finance.yahoo.com/news/older",
                "publisher": "AP",
                "providerPublishTime": 1796000000,
            },
            {
                "title": "Newer article",
                "link": "https://finance.yahoo.com/news/newer",
                "publisher": "Reuters",
                "providerPublishTime": 1796400000,
            },
        ]
    )

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=ticker_mock),
        patch("scripts.query_us_news.yf.Search", return_value=search_mock),
        patch(
            "scripts.query_us_news.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["Newer full body text.", "Older full body text."],
        ) as mock_bodies,
    ):
        query_us_news.run_query_us_news(limit=5)

    mock_bodies.assert_awaited_once_with(
        [
            "https://finance.yahoo.com/news/newer",
            "https://finance.yahoo.com/news/older",
        ],
        max_chars=1500,
    )
    out = capsys.readouterr().out.strip()
    assert out.index("Newer article") < out.index("Older article")
    assert "  - 원문: Newer full body text." in out
    assert "  - 원문: Older full body text." in out


def test_run_query_us_news_fallback_to_summary_or_meta_on_body_failure(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """원문 본문 추출 실패 시 Ticker summary 폴백, 둘 다 없으면 메타만 출력함을 검증합니다."""
    ticker_mock = MagicMock()
    ticker_mock.news = [
        {
            "content": {
                "title": "With summary",
                "summary": "Short summary fallback.",
                "pubDate": "2026-12-05T10:00:00Z",
                "clickThroughUrl": {"url": "https://finance.yahoo.com/news/1"},
                "provider": {"displayName": "WSJ"},
            }
        },
        {
            "title": "No summary",
            "link": "https://finance.yahoo.com/news/2",
            "publisher": "AP",
            "providerPublishTime": 1796400000,
        },
    ]

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=ticker_mock),
        patch(
            "scripts.query_us_news.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["", ""],
        ),
    ):
        query_us_news.run_query_us_news(limit=5)

    out = capsys.readouterr().out.strip()
    assert "- [With summary](https://finance.yahoo.com/news/1) (WSJ, 2026-12-05)\n  - 요약: Short summary fallback." in out
    assert "- [No summary](https://finance.yahoo.com/news/2) (AP, 2026-12-04)" in out


def test_run_query_us_news_no_body_skips_fetch(capsys: pytest.CaptureFixture[str]) -> None:
    """fetch_body=False(--no-body) 시 원문 HTTP 조회를 건너뜀을 검증합니다."""
    ticker_mock = MagicMock()
    ticker_mock.news = [
        {
            "content": {
                "title": "Wall Street closes higher",
                "summary": "Major indices ended in green.",
                "pubDate": "2026-12-05T21:00:00Z",
                "clickThroughUrl": {"url": "https://finance.yahoo.com/news/wall-street"},
                "provider": {"displayName": "CNBC"},
            }
        }
    ]

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=ticker_mock),
        patch(
            "scripts.query_us_news.fetch_articles_bodies",
            new_callable=AsyncMock,
        ) as mock_bodies,
    ):
        query_us_news.run_query_us_news(limit=5, fetch_body=False)

    mock_bodies.assert_not_called()
    assert "  - 요약: Major indices ended in green." in capsys.readouterr().out


def test_fetch_us_news_max_days_filter() -> None:
    """max_days 인자 지정 시 기준 시각 대비 오래된 기사가 필터링됨을 검증합니다."""
    now_ts = 1796500000.0
    ticker_mock = MagicMock()
    ticker_mock.news = [
        {
            "content": {
                "title": "Recent news",
                "summary": "Fresh",
                "pubDate": "2026-12-05T12:00:00Z",
                "clickThroughUrl": {"url": "https://finance.yahoo.com/news/recent"},
                "provider": {"displayName": "Reuters"},
            }
        },
        {
            "content": {
                "title": "Old news",
                "summary": "Stale",
                "pubDate": "2026-11-20T12:00:00Z",
                "clickThroughUrl": {"url": "https://finance.yahoo.com/news/old"},
                "provider": {"displayName": "Reuters"},
            }
        },
    ]

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=ticker_mock),
        patch(
            "scripts.query_us_news.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["Recent full body."],
        ),
    ):
        results = query_us_news.fetch_us_news(limit=5, max_days=3, now_ts=now_ts)

    assert len(results) == 1
    assert results[0]["title"] == "Recent news"
    assert results[0]["body"] == "Recent full body."


def test_run_query_us_news_empty(capsys: pytest.CaptureFixture[str]) -> None:
    """뉴스 결과가 비어 있을 때 안내 문구를 출력함을 검증합니다."""
    ticker_mock = MagicMock()
    ticker_mock.news = []
    search_mock = SimpleNamespace(news=[])

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=ticker_mock),
        patch("scripts.query_us_news.yf.Search", return_value=search_mock),
    ):
        query_us_news.run_query_us_news(limit=5)

    captured = capsys.readouterr()
    assert captured.out.strip() == "No news found for US market (^GSPC)."


def test_run_query_us_news_with_custom_ticker_and_search_fallback(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """개별 ticker 지정 시 해당 티커로 조회하고, 실패 시 해당 티커 기반 Search로 폴백함을 검증합니다."""
    ticker_mock = MagicMock()
    ticker_mock.news = [
        {
            "content": {
                "title": "Alphabet posts strong cloud growth",
                "summary": "Cloud revenue beat expectations.",
                "pubDate": "2026-12-05T15:00:00Z",
                "clickThroughUrl": {"url": "https://finance.yahoo.com/news/googl-cloud"},
                "provider": {"displayName": "Reuters"},
            }
        }
    ]

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=ticker_mock) as mock_ticker_cls,
        patch(
            "scripts.query_us_news.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["Alphabet full body."],
        ),
    ):
        query_us_news.run_query_us_news(limit=5, ticker="GOOGL")

    mock_ticker_cls.assert_called_once_with("GOOGL")
    assert "Alphabet posts strong cloud growth" in capsys.readouterr().out

    # 티커 뉴스 실패 시 yf.Search("SOXQ") 폴백 검증
    failing_ticker = MagicMock()
    type(failing_ticker).news = property(
        lambda self: (_ for _ in ()).throw(RuntimeError("Ticker news error"))
    )
    search_mock = SimpleNamespace(
        news=[
            {
                "title": "SOXQ semiconductor ETF update",
                "link": "https://finance.yahoo.com/news/soxq-update",
                "publisher": "Yahoo Finance",
                "providerPublishTime": 1796400000,
            }
        ]
    )

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=failing_ticker),
        patch("scripts.query_us_news.yf.Search", return_value=search_mock) as mock_search_cls,
        patch(
            "scripts.query_us_news.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["SOXQ full body."],
        ),
    ):
        query_us_news.run_query_us_news(limit=5, ticker="SOXQ")

    mock_search_cls.assert_called_once_with("SOXQ")
    assert "SOXQ semiconductor ETF update" in capsys.readouterr().out


def test_run_query_us_news_custom_ticker_empty(capsys: pytest.CaptureFixture[str]) -> None:
    """개별 ticker 지정 시 뉴스가 비어 있으면 해당 티커가 포함된 안내 문구를 출력함을 검증합니다."""
    ticker_mock = MagicMock()
    ticker_mock.news = []
    search_mock = SimpleNamespace(news=[])

    with (
        patch("scripts.query_us_news.yf.Ticker", return_value=ticker_mock),
        patch("scripts.query_us_news.yf.Search", return_value=search_mock),
    ):
        query_us_news.run_query_us_news(limit=5, ticker="KO")

    captured = capsys.readouterr()
    assert captured.out.strip() == "No news found for ticker (KO)."
