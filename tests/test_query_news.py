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
