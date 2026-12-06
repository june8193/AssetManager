# -*- coding: utf-8 -*-
"""scripts/article_extractor.py 단위 테스트 모듈입니다."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scripts import article_extractor


def test_extract_article_body_naver_and_external_selectors() -> None:
    """네이버 뉴스(#dic_area)와 외부 언론사(#article-view-content-div) 본문 추출을 검증합니다."""
    long_kr = "코스피가 외국인 순매도 영향으로 하락 마감했습니다. " * 6
    naver_html = f"""
    <html><body>
      <nav>메뉴</nav>
      <div id="dic_area">
        <script>console.log("ad")</script>
        {long_kr}
        <aside>관련기사</aside>
      </div>
    </body></html>
    """
    extracted_naver = article_extractor.extract_article_body(naver_html)
    assert "코스피가 외국인 순매도" in extracted_naver
    assert "메뉴" not in extracted_naver
    assert "console.log" not in extracted_naver
    assert "관련기사" not in extracted_naver

    ext_html = f"""
    <html><body>
      <div id="article-view-content-div">{long_kr}</div>
    </body></html>
    """
    extracted_ext = article_extractor.extract_article_body(ext_html)
    assert "코스피가 외국인 순매도" in extracted_ext


def test_extract_article_body_yahoo_finance_selector() -> None:
    """Yahoo Finance(article .body) 본문 추출을 검증합니다."""
    long_en = "The S&P 500 closed lower as technology shares retreated amid Fed concerns. " * 4
    yahoo_html = f"""
    <html><body>
      <header>Yahoo Header</header>
      <article>
        <div class="body yf-123">{long_en}<figure>Chart caption</figure></div>
      </article>
      <footer>Footer</footer>
    </body></html>
    """
    extracted = article_extractor.extract_article_body(yahoo_html)
    assert "S&P 500 closed lower" in extracted
    assert "Yahoo Header" not in extracted
    assert "Chart caption" not in extracted
    assert "Footer" not in extracted


def test_extract_article_body_paragraph_and_meta_fallbacks() -> None:
    """특정 셀렉터가 없을 때 <p> 문단 폴백과 meta description 최종 폴백을 검증합니다."""
    p_html = """
    <html><body>
      <p>짧은 문구</p>
      <p>이 문단은 서른 글자가 충분히 넘는 첫 번째 본문 문단입니다. 시황 설명을 담고 있습니다.</p>
      <p>이 문단 역시 서른 글자가 넘는 두 번째 본문 문단으로 반도체 업종 동향을 다룹니다.</p>
    </body></html>
    """
    extracted_p = article_extractor.extract_article_body(p_html)
    assert "짧은 문구" not in extracted_p
    assert "첫 번째 본문 문단" in extracted_p
    assert "두 번째 본문 문단" in extracted_p

    meta_only_html = """
    <html><head>
      <meta property="og:description" content="Fallback og description for blocked body.">
    </head><body><div>짧음</div></body></html>
    """
    extracted_meta = article_extractor.extract_article_body(meta_only_html)
    assert extracted_meta == "Fallback og description for blocked body."


def test_extract_article_body_max_chars_truncation() -> None:
    """max_chars 제한 및 max_chars=0 무제한 동작을 검증합니다."""
    long_text = "Market rally continues across major indices. " * 10
    html_doc = f'<div id="dic_area">{long_text}</div>'

    truncated = article_extractor.extract_article_body(html_doc, max_chars=130)
    assert len(truncated) <= 130
    assert truncated.endswith("...")

    unlimited = article_extractor.extract_article_body(html_doc, max_chars=0)
    assert not unlimited.endswith("...")
    assert len(unlimited) > 200


@pytest.mark.asyncio
async def test_fetch_articles_bodies_parallel_and_graceful_fallback() -> None:
    """병렬 본문 조회와 HTTP 403/예외 발생 시 빈 문자열 반환을 검증합니다."""
    long_body = "코스피 마감 시황 본문 테스트 내용입니다. " * 8

    async def fake_get(self, url: str, **kwargs):  # type: ignore[no-untyped-def]
        if "ok" in url:
            resp = MagicMock()
            resp.status_code = 200
            resp.text = f'<div id="dic_area">{long_body}</div>'
            return resp
        if "forbidden" in url:
            resp = MagicMock()
            resp.status_code = 403
            resp.text = "Forbidden"
            return resp
        raise RuntimeError("network timeout")

    with patch("scripts.article_extractor.httpx.AsyncClient.get", new=fake_get):
        results = await article_extractor.fetch_articles_bodies(
            [
                "https://example.com/ok",
                "https://example.com/forbidden",
                "https://example.com/error",
                "",
            ],
            max_chars=500,
        )

    assert len(results) == 4
    assert "코스피 마감 시황 본문" in results[0]
    assert results[1] == ""
    assert results[2] == ""
    assert results[3] == ""
