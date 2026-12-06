# -*- coding: utf-8 -*-
"""scripts/query_news.py 단위 테스트 모듈입니다."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scripts import query_news


def _fake_naver_response() -> dict:
    return {
        "items": [
            {
                "title": "<b>코스피</b> 5200선 마감",
                "link": "https://n.news.naver.com/mnews/article/001/0001",
                "originallink": "https://example.com/1",
                "description": "코스피가 하락 마감했다.",
                "pubDate": "Fri, 04 Dec 2026 15:40:00 +0900",
            }
        ]
    }


@pytest.mark.asyncio
async def test_search_naver_news_fetches_article_body_and_formats(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """기본 동작 시 원문 본문을 수집하여 마크다운에 출력함을 검증합니다."""
    fake_settings = SimpleNamespace(
        naver=SimpleNamespace(client_id="test_id", client_secret="test_secret")
    )

    with (
        patch("scripts.query_news.get_settings", return_value=fake_settings),
        patch(
            "scripts.query_news._fetch_naver_news_page",
            new_callable=AsyncMock,
            return_value=_fake_naver_response(),
        ),
        patch(
            "scripts.query_news.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=["전체 기사 원문 본문 내용입니다. 외국인 매도세가 이어졌습니다."],
        ) as mock_bodies,
    ):
        results = await query_news.search_naver_news(query="코스피 마감", display=5)

    mock_bodies.assert_awaited_once()
    assert len(results) == 1
    assert results[0]["pub_date"] == "2026-12-04"
    assert results[0]["body"] == "전체 기사 원문 본문 내용입니다. 외국인 매도세가 이어졌습니다."

    formatted = query_news.format_news_item(results[0])
    assert formatted == (
        "- [코스피 5200선 마감](https://n.news.naver.com/mnews/article/001/0001) (2026-12-04)\n"
        "  - 원문: 전체 기사 원문 본문 내용입니다. 외국인 매도세가 이어졌습니다."
    )


@pytest.mark.asyncio
async def test_search_naver_news_fallback_to_description_when_body_empty() -> None:
    """원문 본문 추출 실패 시 네이버 API description 스니펫으로 폴백됨을 검증합니다."""
    fake_settings = SimpleNamespace(
        naver=SimpleNamespace(client_id="test_id", client_secret="test_secret")
    )

    with (
        patch("scripts.query_news.get_settings", return_value=fake_settings),
        patch(
            "scripts.query_news._fetch_naver_news_page",
            new_callable=AsyncMock,
            return_value=_fake_naver_response(),
        ),
        patch(
            "scripts.query_news.fetch_articles_bodies",
            new_callable=AsyncMock,
            return_value=[""],
        ),
    ):
        results = await query_news.search_naver_news(query="코스피 마감", display=5)

    formatted = query_news.format_news_item(results[0])
    assert formatted == (
        "- [코스피 5200선 마감](https://n.news.naver.com/mnews/article/001/0001) (2026-12-04)\n"
        "  - 요약: 코스피가 하락 마감했다."
    )


@pytest.mark.asyncio
async def test_search_naver_news_no_body_flag_skips_fetch() -> None:
    """fetch_body=False(--no-body) 시 원문 HTTP 조회를 건너뜀을 검증합니다."""
    fake_settings = SimpleNamespace(
        naver=SimpleNamespace(client_id="test_id", client_secret="test_secret")
    )

    with (
        patch("scripts.query_news.get_settings", return_value=fake_settings),
        patch(
            "scripts.query_news._fetch_naver_news_page",
            new_callable=AsyncMock,
            return_value=_fake_naver_response(),
        ),
        patch(
            "scripts.query_news.fetch_articles_bodies",
            new_callable=AsyncMock,
        ) as mock_bodies,
    ):
        results = await query_news.search_naver_news(
            query="코스피 마감", display=5, fetch_body=False
        )

    mock_bodies.assert_not_called()
    assert results[0]["body"] == ""
    assert "  - 요약: 코스피가 하락 마감했다." in query_news.format_news_item(results[0])


@pytest.mark.asyncio
async def test_search_naver_news_days_range_filter_and_early_exit() -> None:
    """days와 reference_date 지정 시 기준일 포함 최근 N일 기사만 수집하고 이전 날짜 도달 시 조기 종료함을 검증합니다."""
    fake_settings = SimpleNamespace(
        naver=SimpleNamespace(client_id="test_id", client_secret="test_secret")
    )

    # 기준일: 2026-12-06, days=7 -> 허용 범위: 2026-11-30 ~ 2026-12-06
    page1 = {
        "items": [
            {
                "title": "기준일 이후 기사",
                "link": "https://n.news.naver.com/future",
                "description": "미래 날짜",
                "pubDate": "Mon, 07 Dec 2026 09:00:00 +0900",
            },
            {
                "title": "기준일 당일 기사",
                "link": "https://n.news.naver.com/today",
                "description": "오늘 기사",
                "pubDate": "Sun, 06 Dec 2026 10:00:00 +0900",
            },
        ]
    }
    page2 = {
        "items": [
            {
                "title": "7일 경계 기사",
                "link": "https://n.news.naver.com/boundary",
                "description": "경계 포함",
                "pubDate": "Mon, 30 Nov 2026 08:00:00 +0900",
            },
            {
                "title": "범위 밖 과거 기사",
                "link": "https://n.news.naver.com/old",
                "description": "조기 종료 트리거",
                "pubDate": "Sun, 29 Nov 2026 23:00:00 +0900",
            },
        ]
    }

    with (
        patch("scripts.query_news.get_settings", return_value=fake_settings),
        patch(
            "scripts.query_news._fetch_naver_news_page",
            new_callable=AsyncMock,
            side_effect=[page1, page2],
        ) as mock_page,
    ):
        results = await query_news.search_naver_news(
            query="삼성전자",
            display=10,
            sort="date",
            days=7,
            reference_date="2026-12-06",
            fetch_body=False,
        )

    assert mock_page.await_count == 2
    assert [r["title"] for r in results] == ["기준일 당일 기사", "7일 경계 기사"]


@pytest.mark.asyncio
async def test_search_naver_news_days_invalid_raises() -> None:
    """days가 1 미만이거나 reference_date 형식이 잘못되면 AssetClientError를 발생시킴을 검증합니다."""
    fake_settings = SimpleNamespace(
        naver=SimpleNamespace(client_id="test_id", client_secret="test_secret")
    )
    with patch("scripts.query_news.get_settings", return_value=fake_settings):
        with pytest.raises(query_news.AssetClientError):
            await query_news.search_naver_news(query="삼성전자", days=0, fetch_body=False)
        with pytest.raises(query_news.AssetClientError):
            await query_news.search_naver_news(
                query="삼성전자", days=7, reference_date="2026/12/06", fetch_body=False
            )
