# -*- coding: utf-8 -*-
"""공용 기사 원문 추출 서비스(article_extractor_service) 단위 테스트 모듈입니다."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from src.backend.services.article_extractor_service import (
    clean_text,
    extract_article_body,
    fetch_articles_bodies,
)


def test_extract_article_body_uses_selector_and_strips_noise() -> None:
    """주요 본문 셀렉터에서 노이즈 태그를 제거하고 max_chars 기준으로 정제된 본문을 추출합니다."""
    long_body = "코스피가 외국인 매수세에 힘입어 상승 마감했습니다. " * 6
    html_doc = f"""
    <html>
      <body>
        <nav>메뉴 내비게이션</nav>
        <div id="dic_area">
          <script>alert('ad');</script>
          <p>{long_body}</p>
          <aside>관련 기사 광고</aside>
        </div>
      </body>
    </html>
    """
    extracted = extract_article_body(html_doc, max_chars=80)
    assert "alert" not in extracted
    assert "메뉴 내비게이션" not in extracted
    assert "관련 기사 광고" not in extracted
    assert extracted.startswith("코스피가 외국인 매수세에")
    assert len(extracted) <= 80
    assert extracted.endswith("...")

    unlimited = extract_article_body(html_doc, max_chars=0)
    assert len(unlimited) > 80
    assert not unlimited.endswith("...")


def test_extract_article_body_fallbacks_to_paragraphs_then_meta_description() -> None:
    """셀렉터 미매칭 시 <p> 문단 폴백을, 문단도 부족하면 메타 디스크립션 폴백을 사용합니다."""
    para_html = """
    <html><body>
      <div>
        <p>첫 번째 유효한 기사 문단입니다. 길이가 30자 이상이어야 본문으로 인정됩니다.</p>
        <p>짧은 문단</p>
        <p>두 번째 유효한 기사 문단입니다. 이 문단도 길이가 30자 이상입니다.</p>
      </div>
    </body></html>
    """
    para_result = extract_article_body(para_html, max_chars=500)
    assert "첫 번째 유효한 기사 문단입니다." in para_result
    assert "두 번째 유효한 기사 문단입니다." in para_result
    assert "짧은 문단" not in para_result

    meta_html = """
    <html>
      <head>
        <meta property="og:description" content="메타 디스크립션 요약문입니다 &amp; 테스트." />
      </head>
      <body><p>너무 짧은 본문</p></body>
    </html>
    """
    meta_result = extract_article_body(meta_html, max_chars=500)
    assert meta_result == "메타 디스크립션 요약문입니다 & 테스트."
    assert clean_text("<b>제목</b> &amp; 내용") == "제목 & 내용"


@pytest.mark.asyncio
async def test_fetch_articles_bodies_preserves_order_and_handles_failures() -> None:
    """여러 기사 URL을 병렬 추출할 때 입력 순서를 유지하고 실패 URL은 빈 문자열을 반환합니다."""
    assert await fetch_articles_bodies([]) == []

    long_text = "본문 추출 성공 테스트 문장입니다. " * 10
    ok_resp = MagicMock(status_code=200, text=f"<html><body><article>{long_text}</article></body></html>")
    err_resp = MagicMock(status_code=404, text="Not Found")

    async def fake_get(url: str, **kwargs):
        if "ok" in url:
            return ok_resp
        if "err" in url:
            return err_resp
        raise httpx.ConnectError("connection failed")

    mock_client = AsyncMock()
    mock_client.get.side_effect = fake_get
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("src.backend.services.article_extractor_service.httpx.AsyncClient", return_value=mock_client):
        bodies = await fetch_articles_bodies(
            ["https://example.com/ok", "https://example.com/err", "", "https://example.com/exc"],
            max_chars=200,
        )

    assert len(bodies) == 4
    assert "본문 추출 성공 테스트 문장입니다." in bodies[0]
    assert bodies[1] == ""
    assert bodies[2] == ""
    assert bodies[3] == ""


def test_extract_article_body_yahoo_finance_and_external_kr_selectors() -> None:
    """Yahoo Finance(article .body) 및 외부 언론사(#article-view-content-div) 셀렉터 본문 추출을 검증합니다."""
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
    extracted_yahoo = extract_article_body(yahoo_html)
    assert "S&P 500 closed lower" in extracted_yahoo
    assert "Yahoo Header" not in extracted_yahoo
    assert "Chart caption" not in extracted_yahoo
    assert "Footer" not in extracted_yahoo

    long_kr = "코스피가 외국인 순매도 영향으로 하락 마감했습니다. " * 6
    ext_html = f'<html><body><div id="article-view-content-div">{long_kr}</div></body></html>'
    extracted_ext = extract_article_body(ext_html)
    assert "코스피가 외국인 순매도" in extracted_ext
