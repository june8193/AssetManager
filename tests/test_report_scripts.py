# -*- coding: utf-8 -*-
"""리포트 스킬 보조 CLI 스크립트 단위 테스트 모듈입니다.

scripts/send_telegram.py, scripts/get_storage_dir.py,
scripts/query_news.py, scripts/query_us_news.py 의 동작을
Mocking을 활용하여 독립적으로 검증합니다.
"""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch
import pytest
import httpx


@pytest.fixture
def mock_settings(monkeypatch, tmp_path):
    """임시 설정을 주입하는 fixture입니다."""
    from src.backend.config import Settings, TelegramConfig, NaverConfig, resolve_settings_path

    storage_path = tmp_path / "test_storage"
    storage_path.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        telegram=TelegramConfig(
            bot_token="test_token_12345",
            allowed_user_ids=[12345678, 87654321],
            enabled=True,
            storage_dir=str(storage_path),
        ),
        naver=NaverConfig(
            client_id="test_naver_client_id",
            client_secret="test_naver_client_secret",
        ),
    )
    monkeypatch.setattr("src.backend.config._settings_instance", settings)
    monkeypatch.setattr("src.backend.config._settings_filepath", resolve_settings_path(None))
    return settings


# ==============================================================================
# 1. get_storage_dir.py 테스트
# ==============================================================================
def test_get_storage_dir_output(mock_settings):
    """get_storage_dir.py 스크립트가 설정된 storage_dir의 절대 경로를 올바르게 반환하는지 검증합니다."""
    from scripts.get_storage_dir import get_resolved_storage_dir

    resolved = get_resolved_storage_dir()
    assert Path(resolved).is_absolute()
    assert Path(resolved) == Path(mock_settings.telegram.storage_dir).resolve()


def test_get_storage_dir_cli(mock_settings):
    """get_storage_dir.py CLI 실행 시 stdout으로 절대 경로를 출력하는지 검증합니다."""
    env = os.environ.copy()
    env["TELEGRAM_STORAGE_DIR"] = mock_settings.telegram.storage_dir

    result = subprocess.run(
        [sys.executable, "scripts/get_storage_dir.py"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=True,
    )
    output = result.stdout.strip()
    assert Path(output).is_absolute()
    assert Path(output) == Path(mock_settings.telegram.storage_dir).resolve()


def test_get_storage_dir_with_quotes_and_spaces(monkeypatch):
    """get_storage_dir가 따옴표 및 공백이 포함된 경로를 안정적으로 해석하여 반환하는지 검증합니다."""
    from scripts.get_storage_dir import get_resolved_storage_dir
    from src.backend.config import Settings, TelegramConfig, resolve_settings_path

    # 따옴표와 공백이 포함된 Google Drive 경로
    test_dir = '  "G:/내 드라이브/투자/Asset_jun_bot_storage"  '
    settings = Settings(
        telegram=TelegramConfig(storage_dir=test_dir),
    )
    monkeypatch.setattr("src.backend.config._settings_instance", settings)
    monkeypatch.setattr("src.backend.config._settings_filepath", resolve_settings_path(None))

    resolved = get_resolved_storage_dir()
    assert Path(resolved).is_absolute()
    # 양쪽 공백 및 따옴표가 제거된 경로와 일치해야 함
    expected = Path("G:/내 드라이브/투자/Asset_jun_bot_storage").resolve()
    assert resolved == expected


# ==============================================================================

# 2. send_telegram.py 테스트
# ==============================================================================
@pytest.mark.asyncio
async def test_send_telegram_message_function(mock_settings):
    """send_telegram_message 함수가 텔레그램 Bot API로 정상 메시지를 발송하는지 검증합니다."""
    from scripts.send_telegram import send_telegram_message

    mock_resp = httpx.Response(
        status_code=200,
        json={"ok": True, "result": {"message_id": 999}},
        request=httpx.Request("POST", "https://api.telegram.org/bottest_token_12345/sendMessage"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp

        # 1) 기본 대상자 전체 발송
        result = await send_telegram_message("안녕하세요 테스트입니다.")
        assert "12345678" in result
        assert "87654321" in result
        assert mock_post.call_count == 2

        # 2) 특정 chat_id 지정 발송
        mock_post.reset_mock()
        result_single = await send_telegram_message("단일 전송", chat_id=12345678)
        assert "12345678" in result_single
        assert mock_post.call_count == 1


def test_send_telegram_cli_with_text_and_file(mock_settings, tmp_path):
    """send_telegram.py CLI 실행 시 텍스트 인자 및 파일 내용 발송이 정상 동작하는지 검증합니다."""
    msg_file = tmp_path / "test_report.md"
    msg_file.write_text("📊 일일 보고서 내용 파일입니다.", encoding="utf-8")

    with patch("scripts.send_telegram.send_telegram_message", new_callable=AsyncMock) as mock_send:
        from scripts.send_telegram import main_cli

        mock_send.return_value = "Telegram message sent successfully to 12345678."

        # 1) 텍스트 직접 전달
        with patch.object(sys, "argv", ["scripts/send_telegram.py", "직접 텍스트 메시지", "12345678"]):
            main_cli()
            mock_send.assert_called_with("직접 텍스트 메시지", chat_id=12345678)

        # 2) 파일 경로 전달
        mock_send.reset_mock()
        with patch.object(sys, "argv", ["scripts/send_telegram.py", str(msg_file)]):
            main_cli()
            mock_send.assert_called_with("📊 일일 보고서 내용 파일입니다.", chat_id=None)


def test_send_telegram_cli_long_markdown_file_chunks_to_all_users(mock_settings, tmp_path):
    """4,096자를 초과하는 마크다운 리포트 파일을 CLI로 전달 시 전체 허용 사용자에게 분할 발송되는지 검증합니다."""
    from scripts.send_telegram import main_cli

    part1 = "## 보유 알파 종목 주간 리포트\n" + ("A" * 2600)
    part2 = "## 실적 및 가설 점검\n" + ("B" * 2600)
    long_report = f"{part1}\n\n{part2}"

    report_file = tmp_path / "long_alpha_report.md"
    report_file.write_text(long_report, encoding="utf-8")

    ok_resp = httpx.Response(
        status_code=200,
        json={"ok": True, "result": {"message_id": 901}},
        request=httpx.Request("POST", "https://api.telegram.org/bottest_token_12345/sendMessage"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=ok_resp) as mock_post:
        with patch.object(sys, "argv", ["scripts/send_telegram.py", str(report_file)]):
            main_cli()

    # 허용 사용자 2명 * 2개 청크 = 4회 호출
    assert mock_post.await_count == 4
    sent_by_chat: dict[int, list[str]] = {12345678: [], 87654321: []}
    for call in mock_post.await_args_list:
        payload = call.kwargs["json"]
        assert len(payload["text"]) <= 4096
        sent_by_chat[payload["chat_id"]].append(payload["text"])

    for uid in (12345678, 87654321):
        assert len(sent_by_chat[uid]) == 2
        assert "보유 알파 종목 주간 리포트" in sent_by_chat[uid][0]
        assert "실적 및 가설 점검" in sent_by_chat[uid][1]
        assert "A" * 2600 in sent_by_chat[uid][0]
        assert "B" * 2600 in sent_by_chat[uid][1]


# ==============================================================================
# 3. query_news.py 테스트
# ==============================================================================
@pytest.mark.asyncio
async def test_query_news_search_and_html_cleaning(mock_settings):
    """query_news.py가 네이버 뉴스 API를 호출하여 HTML 태그를 정제하고 날짜 필터를 적용하는지 검증합니다."""
    from scripts.query_news import search_naver_news

    sample_response = {
        "lastBuildDate": "Sat, 12 Sep 2026 12:00:00 +0900",
        "total": 100,
        "start": 1,
        "display": 10,
        "items": [
            {
                "title": "&quot;코스피 <b>반등</b> 성공&quot;... 외국인 순매수",
                "originallink": "https://news.example.com/1",
                "link": "https://n.news.naver.com/1",
                "description": "한국 증시가 <b>상승세</b>로 마감했다.",
                "pubDate": "Sat, 12 Sep 2026 10:30:00 +0900",
            },
            {
                "title": "지난주 뉴스 제목",
                "originallink": "https://news.example.com/2",
                "link": "https://n.news.naver.com/2",
                "description": "지난주 시황 내용입니다.",
                "pubDate": "Mon, 07 Sep 2026 09:00:00 +0900",
            },
        ],
    }

    mock_resp = httpx.Response(
        status_code=200,
        json=sample_response,
        request=httpx.Request("GET", "https://openapi.naver.com/v1/search/news.json"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp

        items = await search_naver_news(query="코스피", display=10)
        assert len(items) == 2
        assert items[0]["title"] == '"코스피 반등 성공"... 외국인 순매수'
        assert items[0]["description"] == "한국 증시가 상승세로 마감했다."

        filtered_items = await search_naver_news(query="코스피", display=10, target_date="2026-09-12")
        assert len(filtered_items) == 1
        assert filtered_items[0]["title"] == '"코스피 반등 성공"... 외국인 순매수'


@pytest.mark.asyncio
async def test_query_news_date_pagination_and_early_exit(mock_settings):
    """query_news.py가 날짜순(sort=date) 검색 시 페이지네이션을 통해 타겟 날짜 기사를 찾고, 과거 날짜 도달 시 즉시 탐색을 종료하는지 검증합니다."""
    from scripts.query_news import search_naver_news

    # 1페이지 (start=1): 2026-09-25 기사들 (타겟 날짜 2026-09-24보다 미래)
    page1_response = {
        "total": 500,
        "start": 1,
        "display": 100,
        "items": [
            {
                "title": "오늘(25일) 최신 속보 1",
                "link": "https://n.news.naver.com/25-1",
                "description": "오늘 장 개장 전 뉴스",
                "pubDate": "Fri, 25 Sep 2026 08:00:00 +0900",
            },
            {
                "title": "오늘(25일) 최신 속보 2",
                "link": "https://n.news.naver.com/25-2",
                "description": "오늘 장 개장 전 뉴스 2",
                "pubDate": "Fri, 25 Sep 2026 07:00:00 +0900",
            },
        ],
    }

    # 2페이지 (start=101): 2026-09-24 타겟 기사 2개 + 2026-09-23 과거 기사 1개
    page2_response = {
        "total": 500,
        "start": 101,
        "display": 100,
        "items": [
            {
                "title": "어제(24일) 코스피 마감 시황",
                "link": "https://n.news.naver.com/24-1",
                "description": "코스피 마감 기사 내용",
                "pubDate": "Thu, 24 Sep 2026 16:00:00 +0900",
            },
            {
                "title": "어제(24일) 증시 마감 요약",
                "link": "https://n.news.naver.com/24-2",
                "description": "외국인 매수 마감",
                "pubDate": "Thu, 24 Sep 2026 15:30:00 +0900",
            },
            {
                "title": "그제(23일) 지난 기사",
                "link": "https://n.news.naver.com/23-1",
                "description": "그제 지난 뉴스",
                "pubDate": "Wed, 23 Sep 2026 18:00:00 +0900",
            },
        ],
    }

    resp1 = httpx.Response(status_code=200, json=page1_response, request=httpx.Request("GET", "https://openapi.naver.com/v1/search/news.json"))
    resp2 = httpx.Response(status_code=200, json=page2_response, request=httpx.Request("GET", "https://openapi.naver.com/v1/search/news.json"))

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.side_effect = [resp1, resp2]

        items = await search_naver_news(
            query="코스피 마감", display=10, sort="date", target_date="2026-09-24", fetch_body=False
        )

        # 1) 타겟 날짜인 2026-09-24 기사 2개만 수집되었는지 확인
        assert len(items) == 2
        assert items[0]["title"] == "어제(24일) 코스피 마감 시황"
        assert items[1]["title"] == "어제(24일) 증시 마감 요약"

        # 2) 2페이지에서 2026-09-23을 만나 조기 종료(Early Exit)되었으므로 총 2회만 호출되었는지 검증 (3페이지 호출 안 함)
        assert mock_get.call_count == 2


@pytest.mark.asyncio
async def test_query_news_rate_limit_retry(mock_settings):
    """query_news.py가 429 Too Many Requests 발생 시 백오프 대기 후 재시도하여 성공하는지 검증합니다."""
    from scripts.query_news import search_naver_news

    resp_429 = httpx.Response(
        status_code=429,
        request=httpx.Request("GET", "https://openapi.naver.com/v1/search/news.json"),
    )
    resp_200 = httpx.Response(
        status_code=200,
        json={
            "total": 1,
            "start": 1,
            "display": 1,
            "items": [
                {
                    "title": "재시도 성공 기사",
                    "link": "https://n.news.naver.com/success",
                    "description": "성공 내용",
                    "pubDate": "Fri, 25 Sep 2026 08:00:00 +0900",
                }
            ],
        },
        request=httpx.Request("GET", "https://openapi.naver.com/v1/search/news.json"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get, \
         patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        mock_get.side_effect = [resp_429, resp_200]

        items = await search_naver_news(query="코스피", display=1, fetch_body=False)
        assert len(items) == 1
        assert items[0]["title"] == "재시도 성공 기사"
        assert mock_get.call_count == 2
        assert mock_sleep.call_count == 1



# ==============================================================================
# 4. query_us_news.py 테스트
# ==============================================================================
def test_query_us_news_yfinance(capsys):
    """query_us_news.py가 yfinance로부터 뉴스를 수집하여 마크다운 리스트로 출력하는지 검증합니다."""
    from scripts.query_us_news import run_query_us_news

    mock_news = [
        {
            "content": {
                "title": "Wall Street closes higher as tech rallies",
                "clickThroughUrl": {"url": "https://finance.yahoo.com/news/tech-rally"},
                "provider": {"displayName": "Reuters"},
            }
        },
        {
            "content": {
                "title": "Fed hints at upcoming rate decisions",
                "canonicalUrl": {"url": "https://finance.yahoo.com/news/fed-rates"},
                "provider": {"displayName": "Bloomberg"},
            }
        },
    ]

    with patch("yfinance.Ticker") as mock_ticker_class:
        mock_instance = MagicMock()
        mock_instance.news = mock_news
        mock_ticker_class.return_value = mock_instance

        run_query_us_news(limit=2)
        captured = capsys.readouterr().out
        assert "- [Wall Street closes higher as tech rallies](https://finance.yahoo.com/news/tech-rally) (Reuters)" in captured
        assert "- [Fed hints at upcoming rate decisions](https://finance.yahoo.com/news/fed-rates) (Bloomberg)" in captured


def test_query_us_news_yfinance_legacy_fallback(capsys):
    """query_us_news.py가 구버전 yfinance의 최상위 title/link/publisher 키를 fallback으로 지원하는지 검증합니다."""
    from scripts.query_us_news import run_query_us_news

    mock_news_legacy = [
        {
            "title": "Legacy format news title",
            "link": "https://finance.yahoo.com/news/legacy",
            "publisher": "CNBC",
        }
    ]

    with patch("yfinance.Ticker") as mock_ticker_class:
        mock_instance = MagicMock()
        mock_instance.news = mock_news_legacy
        mock_ticker_class.return_value = mock_instance

        run_query_us_news(limit=1)
        captured = capsys.readouterr().out
        assert "- [Legacy format news title](https://finance.yahoo.com/news/legacy) (CNBC)" in captured


def test_query_us_news_search_fallback_on_error(capsys):
    """query_us_news.py가 ticker.news 에러 시 yf.Search로 fallback하여 뉴스를 수집하는지 검증합니다."""
    from scripts.query_us_news import run_query_us_news

    mock_search_news = [
        {
            "title": "Search Fallback News",
            "link": "https://finance.yahoo.com/news/search-fallback",
            "publisher": "Simply Wall St.",
        }
    ]

    with patch("yfinance.Ticker") as mock_ticker_class, \
         patch("yfinance.Search") as mock_search_class:
        mock_ticker = MagicMock()
        type(mock_ticker).news = PropertyMock(side_effect=Exception("*** YAHOO! FINANCE IS CURRENTLY DOWN! ***"))
        mock_ticker_class.return_value = mock_ticker

        mock_search = MagicMock()
        mock_search.news = mock_search_news
        mock_search_class.return_value = mock_search

        run_query_us_news(limit=1)
        captured = capsys.readouterr().out
        assert "- [Search Fallback News](https://finance.yahoo.com/news/search-fallback) (Simply Wall St.)" in captured

