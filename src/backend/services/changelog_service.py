# -*- coding: utf-8 -*-
"""루트 CHANGELOG.md 파싱 및 캐싱 서비스 모듈입니다."""

from pathlib import Path
import re
import threading

from ..schemas.changelog import (
    ChangelogItem,
    ChangelogRelease,
    ChangelogResponse,
    ChangelogSection,
)

DEFAULT_CHANGELOG_PATH = Path(__file__).resolve().parents[3] / "CHANGELOG.md"

_RELEASE_HEADER_RE = re.compile(r"^##\s+\[([^\]]+)\]\s*-\s*(\S+)\s*$")
_SECTION_HEADER_RE = re.compile(r"^###\s+(Added|Changed|Fixed|Improved|Removed)\s*$")
_TOP_ITEM_RE = re.compile(r"^[-*]\s+(.+)$")
_DETAIL_ITEM_RE = re.compile(r"^\s+[-*]\s+(.+)$")
_PAREN_INTERNAL_LINK_RE = re.compile(r"\s*\(\[[^\]]+\]\((?!https?://)[^)]+\)\)")
_INLINE_INTERNAL_LINK_RE = re.compile(r"\[([^\]]+)\]\((?!https?://)[^)]+\)")

_cached_lock = threading.Lock()
_cached_mtime_ns: int | None = None
_cached_path: Path | None = None
_cached_response: ChangelogResponse | None = None


def clear_changelog_cache() -> None:
    """인메모리 Changelog 캐시를 초기화합니다."""
    global _cached_mtime_ns, _cached_path, _cached_response
    with _cached_lock:
        _cached_mtime_ns = None
        _cached_path = None
        _cached_response = None


def _sanitize_internal_links(text: str) -> str:
    """저장소 내부 상대 경로 마크다운 링크를 제거하고 외부 https 링크는 유지합니다."""
    cleaned = _PAREN_INTERNAL_LINK_RE.sub("", text)
    cleaned = _INLINE_INTERNAL_LINK_RE.sub(r"\1", cleaned)
    return cleaned.strip()


def _parse_changelog_markdown(content: str) -> ChangelogResponse:
    """Keep a Changelog 마크다운 문자열을 ChangelogResponse로 파싱합니다."""
    releases: list[ChangelogRelease] = []
    current_release: ChangelogRelease | None = None
    current_section: ChangelogSection | None = None
    current_item: ChangelogItem | None = None

    for raw_line in content.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped == "---":
            continue

        release_match = _RELEASE_HEADER_RE.match(stripped)
        if release_match:
            current_release = ChangelogRelease(
                version=release_match.group(1).strip(),
                date=release_match.group(2).strip(),
                is_latest=len(releases) == 0,
                sections=[],
            )
            releases.append(current_release)
            current_section = None
            current_item = None
            continue

        if current_release is None:
            continue

        section_match = _SECTION_HEADER_RE.match(stripped)
        if section_match:
            current_section = ChangelogSection(
                type=section_match.group(1),  # type: ignore[arg-type]
                items=[],
            )
            current_release.sections.append(current_section)
            current_item = None
            continue

        if current_section is None:
            continue

        detail_match = _DETAIL_ITEM_RE.match(raw_line)
        if detail_match and current_item is not None:
            current_item.details.append(_sanitize_internal_links(detail_match.group(1)))
            continue

        top_match = _TOP_ITEM_RE.match(raw_line)
        if top_match:
            current_item = ChangelogItem(
                title=_sanitize_internal_links(top_match.group(1)),
                details=[],
            )
            current_section.items.append(current_item)

    current_version = releases[0].version if releases else ""
    return ChangelogResponse(current_version=current_version, releases=releases)


def get_changelog() -> ChangelogResponse:
    """CHANGELOG.md를 읽어 구조화된 ChangelogResponse를 반환합니다.

    파일의 mtime을 기준으로 인메모리 캐싱을 수행하며, 파일이 없거나 비어 있으면
    500 오류 없이 빈 releases 목록을 반환합니다.

    Returns:
        파싱된 ChangelogResponse 객체
    """
    global _cached_mtime_ns, _cached_path, _cached_response
    target_path = DEFAULT_CHANGELOG_PATH.resolve()

    try:
        stat_result = target_path.stat()
    except OSError:
        clear_changelog_cache()
        return ChangelogResponse(current_version="", releases=[])

    mtime_ns = stat_result.st_mtime_ns
    with _cached_lock:
        if (
            _cached_response is not None
            and _cached_path == target_path
            and _cached_mtime_ns == mtime_ns
        ):
            return _cached_response

    try:
        content = target_path.read_text(encoding="utf-8")
    except OSError:
        return ChangelogResponse(current_version="", releases=[])

    parsed = _parse_changelog_markdown(content)
    with _cached_lock:
        _cached_path = target_path
        _cached_mtime_ns = mtime_ns
        _cached_response = parsed
    return parsed
