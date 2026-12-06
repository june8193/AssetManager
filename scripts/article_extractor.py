# -*- coding: utf-8 -*-
"""국내외 뉴스 기사 URL에서 실제 본문 텍스트를 비동기 추출하는 공용 유틸리티 모듈입니다."""

import asyncio
import html
import re
from bs4 import BeautifulSoup
import httpx

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

ARTICLE_BODY_SELECTORS: tuple[str, ...] = (
    "#dic_area",
    "#articeBody",
    "#newsct_article",
    "#article-view-content-div",
    "div.caas-body",
    "article .body",
    "div[class*='atoms-wrapper']",
    "article",
    "main",
)

_NOISE_TAGS: tuple[str, ...] = (
    "script",
    "style",
    "noscript",
    "iframe",
    "header",
    "footer",
    "nav",
    "aside",
    "figure",
    "figcaption",
    "button",
    "form",
)

_OG_DESC_PATTERNS = (
    re.compile(
        r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\'](.*?)["\']',
        re.I | re.S,
    ),
    re.compile(
        r'<meta[^>]+content=["\'](.*?)["\'][^>]+property=["\']og:description["\']',
        re.I | re.S,
    ),
)

_META_DESC_PATTERNS = (
    re.compile(
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
        re.I | re.S,
    ),
    re.compile(
        r'<meta[^>]+content=["\'](.*?)["\'][^>]+name=["\']description["\']',
        re.I | re.S,
    ),
)


def clean_text(text: str, max_length: int | None = None) -> str:
    """HTML 태그 제거, 엔티티 복원 및 공백 정제를 수행합니다.

    Args:
        text: 원본 텍스트 문자열
        max_length: 최대 길이 제한 (양수일 때 초과 시 말줄임표 추가, None 또는 0 이하면 무제한)

    Returns:
        정제된 순수 텍스트 문자열
    """
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]*>", "", text)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if max_length is not None and max_length > 0 and len(cleaned) > max_length:
        if max_length <= 3:
            return cleaned[:max_length]
        return cleaned[: max_length - 3].rstrip() + "..."
    return cleaned


def extract_meta_description(html_text: str, max_length: int = 400) -> str:
    """HTML 본문에서 og:description 또는 meta description 요약문을 추출합니다.

    Args:
        html_text: HTML 문서 문자열
        max_length: 반환할 요약문 최대 길이 (기본값: 400)

    Returns:
        정제된 요약문 문자열. 추출 실패 시 빈 문자열 반환.
    """
    if not html_text:
        return ""

    for pattern in (*_OG_DESC_PATTERNS, *_META_DESC_PATTERNS):
        match = pattern.search(html_text)
        if match:
            cleaned = clean_text(match.group(1), max_length=max_length)
            if cleaned:
                return cleaned
    return ""


def extract_article_body(html_text: str, max_chars: int = 1500) -> str:
    """HTML 문서에서 기사 원문 본문을 추출합니다.

    주요 언론사/포털 본문 셀렉터 -> <p> 문단 결합 -> meta description 순으로 폴백합니다.

    Args:
        html_text: 기사 HTML 문서 문자열
        max_chars: 반환할 본문 최대 문자 수 (0 이하면 무제한, 기본값: 1500)

    Returns:
        정제된 기사 본문 텍스트. 추출 실패 시 빈 문자열 반환.
    """
    if not html_text:
        return ""

    limit = max_chars if max_chars > 0 else None
    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(list(_NOISE_TAGS)):
        tag.decompose()

    for selector in ARTICLE_BODY_SELECTORS:
        node = soup.select_one(selector)
        if node is None:
            continue
        text = clean_text(node.get_text(" ", strip=True))
        if len(text) >= 120:
            return clean_text(text, max_length=limit)

    paragraphs = [
        clean_text(p.get_text(" ", strip=True))
        for p in soup.find_all("p")
    ]
    valid_paragraphs = [p for p in paragraphs if len(p) >= 30]
    joined = " ".join(valid_paragraphs).strip()
    if len(joined) >= 60:
        return clean_text(joined, max_length=limit)

    return extract_meta_description(html_text, max_length=limit or 400)


async def fetch_article_body(
    client: httpx.AsyncClient,
    url: str,
    max_chars: int = 1500,
) -> str:
    """단일 기사 URL을 비동기 조회하여 원문 본문을 추출합니다.

    Args:
        client: httpx 비동기 클라이언트
        url: 기사 원본 URL
        max_chars: 추출할 본문 최대 문자 수 (기본값: 1500)

    Returns:
        추출된 기사 본문. 비정상 응답 또는 네트워크 오류 시 빈 문자열 반환.
    """
    if not url:
        return ""
    try:
        response = await client.get(url)
        if response.status_code != 200:
            return ""
        return extract_article_body(response.text, max_chars=max_chars)
    except Exception:
        return ""


async def fetch_articles_bodies(
    urls: list[str],
    max_chars: int = 1500,
    concurrency: int = 5,
) -> list[str]:
    """여러 기사 URL의 원문 본문을 동시성 제한 하에 병렬 추출합니다.

    Args:
        urls: 기사 URL 리스트
        max_chars: 추출할 본문 최대 문자 수 (기본값: 1500)
        concurrency: 최대 동시 HTTP 요청 수 (기본값: 5)

    Returns:
        입력 urls 순서에 대응하는 본문 텍스트 리스트
    """
    if not urls:
        return []

    semaphore = asyncio.Semaphore(max(1, concurrency))

    async def _worker(client: httpx.AsyncClient, target_url: str) -> str:
        if not target_url:
            return ""
        async with semaphore:
            return await fetch_article_body(client, target_url, max_chars=max_chars)

    async with httpx.AsyncClient(
        timeout=10.0,
        headers=DEFAULT_HEADERS,
        follow_redirects=True,
    ) as client:
        return list(await asyncio.gather(*(_worker(client, u) for u in urls)))


def format_markdown_news_item(
    title: str,
    link: str,
    meta: str = "",
    body: str = "",
    fallback_summary: str = "",
) -> str:
    """뉴스 항목을 마크다운 형식으로 포맷팅하는 공용 헬퍼입니다.

    Args:
        title: 기사 제목
        link: 기사 URL
        meta: 괄호 등으로 감싼 부가 메타 정보 문자열 (예: '(2026-12-04)' 또는 '(Reuters, 2026-12-04)')
        body: 추출된 기사 원문 본문
        fallback_summary: 원문 추출 실패 시 출력할 대체 요약문

    Returns:
        마크다운 형식의 단일 뉴스 문자열
    """
    header = f"- [{title}]({link}) {meta}" if meta else f"- [{title}]({link})"
    if body:
        return f"{header}\n  - 원문: {body}"
    if fallback_summary:
        return f"{header}\n  - 요약: {fallback_summary}"
    return header
