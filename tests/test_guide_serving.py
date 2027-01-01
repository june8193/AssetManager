# -*- coding: utf-8 -*-
"""공개 사용 매뉴얼(/guide) 비인증 정적 서빙, 헤더 및 에셋 유효성 테스트 모듈입니다."""

from html.parser import HTMLParser
from pathlib import Path
import re
import struct
from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.services.auth_service import get_auth_settings
from tests.http_assertions import assert_security_headers


def _create_mock_dist_with_guide(tmp_path: Path, include_guide: bool = True) -> Path:
    """테스트용 SPA 및 /guide 멀티 엔트리 dist 디렉토리를 생성합니다."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text(
        "<!doctype html><html><body>AssetManager SPA</body></html>",
        encoding="utf-8",
    )
    (dist_dir / "robots.txt").write_text(
        "User-agent: *\nDisallow: /\n",
        encoding="utf-8",
    )
    if include_guide:
        guide_dir = dist_dir / "guide"
        guide_dir.mkdir(parents=True)
        (guide_dir / "index.html").write_text(
            "<!doctype html><html><head>"
            '<meta name="robots" content="noindex, nofollow" />'
            '<meta property="og:title" content="AssetManager 공식 사용 매뉴얼" />'
            "</head><body>Guide Manual Entry</body></html>",
            encoding="utf-8",
        )
    return dist_dir


def test_guide_served_unauthenticated_in_production_with_required_headers(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """운영 fail-closed 환경에서 인증 쿠키 없이 /guide, /guide/, /guide/index.html 요청이 전용 HTML과 필수 헤더로 HTTP 200 응답해야 합니다."""
    dist_dir = _create_mock_dist_with_guide(tmp_path)
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))
    monkeypatch.setenv("APP_ENV", "production")

    prod_auth = AuthConfig(
        google_client_id="gid",
        google_client_secret="gsec",
        google_redirect_uri="https://app.example.com/api/auth/google/callback",
        oauth_state_secret="state-secret",
        admin_emails=["admin@example.com"],
        dev_auth_bypass=False,
    )
    app.dependency_overrides[get_auth_settings] = lambda: prod_auth

    try:
        client = TestClient(app, follow_redirects=False)

        # 보호 API는 여전히 401 차단되어야 함
        assert client.get("/api/db/users").status_code == 401

        for path in ("/guide", "/guide/", "/guide/index.html"):
            resp = client.get(path)
            assert resp.status_code == 200, f"{path} 응답 코드 오류: {resp.status_code}"
            assert "Guide Manual Entry" in resp.text
            assert "AssetManager SPA" not in resp.text
            assert resp.headers.get("x-robots-tag") == "noindex, nofollow"
            assert resp.headers.get("cache-control") == "no-cache"
            assert_security_headers(resp)

        # HEAD 요청도 동일 헤더로 200 응답
        head_resp = client.head("/guide")
        assert head_resp.status_code == 200
        assert head_resp.headers.get("x-robots-tag") == "noindex, nofollow"
        assert head_resp.headers.get("cache-control") == "no-cache"
        assert_security_headers(head_resp)

        # 비허용 메서드는 405 반환
        post_resp = client.post("/guide")
        assert post_resp.status_code == 405

        # /robots.txt도 비인증으로 정상 서빙
        robots_resp = client.get("/robots.txt")
        assert robots_resp.status_code == 200
        assert "Disallow: /" in robots_resp.text
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def test_guide_returns_404_when_guide_entry_missing(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """dist/guide/index.html이 없으면 메인 SPA index.html로 폴백하지 않고 404를 반환해야 합니다."""
    dist_dir = _create_mock_dist_with_guide(tmp_path, include_guide=False)
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

    for path in ("/guide", "/guide/", "/guide/index.html"):
        resp = client.get(path)
        assert resp.status_code == 404
        assert "AssetManager SPA" not in resp.text


def test_guide_serving_does_not_regress_excluded_prefixes_or_spa_fallback(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """/guide 서빙 추가 후에도 /api/*, /mcp*, /oauth*, /.well-known* 404 JSON 및 SPA 폴백이 유지되어야 합니다."""
    dist_dir = _create_mock_dist_with_guide(tmp_path)
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

    for excluded_path in (
        "/api/does-not-exist",
        "/mcp/nonexistent",
        "/oauth/nonexistent",
        "/.well-known/unknown-resource",
    ):
        resp = client.get(excluded_path)
        assert resp.status_code == 404, f"{excluded_path} 상태 코드 불일치"
        assert resp.headers.get("content-type", "").startswith("application/json")
        assert resp.json()["detail"] == "Not Found"

    for spa_path in ("/", "/dashboard", "/m/settings"):
        resp = client.get(spa_path)
        assert resp.status_code == 200
        assert "AssetManager SPA" in resp.text
        assert resp.headers.get("x-robots-tag") is None


class _MetaTagParser(HTMLParser):
    """HTML <head> 내 <meta> 태그 속성을 수집하는 간단한 파서입니다."""

    def __init__(self) -> None:
        super().__init__()
        self.metas: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "meta":
            self.metas.append({k.lower(): (v or "") for k, v in attrs})


def _read_png_dimensions(data: bytes) -> tuple[int, int]:
    """PNG 바이너리 시그니처와 IHDR 청크를 검증하고 (width, height)를 반환합니다."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "유효한 PNG 시그니처가 아닙니다."
    assert data[12:16] == b"IHDR", "PNG IHDR 청크가 누락되었습니다."
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def _read_webp_dimensions(data: bytes) -> tuple[int, int]:
    """WebP 바이너리 시그니처와 VP8/VP8L/VP8X 헤더를 검증하고 (width, height)를 반환합니다."""
    assert len(data) >= 30, "WebP 파일 길이가 너무 짧습니다."
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP", "유효한 WebP 시그니처가 아닙니다."
    chunk_type = data[12:16]
    if chunk_type == b"VP8X":
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return width, height
    if chunk_type == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        return width, height
    if chunk_type == b"VP8 ":
        assert data[23:26] == b"\x9d\x01\x2a", "VP8 프레임 시작 코드가 유효하지 않습니다."
        width = int.from_bytes(data[26:28], "little") & 0x3FFF
        height = int.from_bytes(data[28:30], "little") & 0x3FFF
        return width, height
    raise AssertionError(f"지원하지 않는 WebP 청크 타입입니다: {chunk_type!r}")


EXPECTED_GUIDE_SHOTS: tuple[tuple[str, tuple[int, int]], ...] = (
    ("dashboard-mobile.webp", (780, 1688)),
    ("expenses-desktop.webp", (1280, 786)),
    ("portfolio-desktop.webp", (1280, 786)),
    ("market-desktop.webp", (1280, 818)),
    ("snapshots-desktop.webp", (1280, 786)),
)


def test_guide_screenshot_webp_assets_and_serving(client: TestClient, monkeypatch) -> None:
    """/guide 쇼케이스 WebP 스크린샷 에셋의 유효성, 용량, 해상도, 프라이버시 및 정적 서빙 계약을 검증합니다."""
    frontend_dir = Path(__file__).resolve().parents[1] / "src" / "frontend"
    shots_dir = frontend_dir / "public" / "guide-shots"
    dist_dir = frontend_dir / "dist"
    built_guide_html = dist_dir / "guide" / "index.html"
    built_shots_dir = dist_dir / "guide-shots"
    guide_data_path = frontend_dir / "src" / "guide" / "guideData.js"

    guide_data_text = guide_data_path.read_text(encoding="utf-8")
    # /guide 정적 데이터·HTML 내 일반 이메일 및 계좌번호 패턴이 없어야 함
    email_pattern = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-z]{2,}", re.IGNORECASE)
    account_pattern = re.compile(r"\b\d{3,4}-\d{2,4}-\d{4,6}\b")
    for text_path in (guide_data_path, frontend_dir / "guide" / "index.html"):
        content = text_path.read_text(encoding="utf-8")
        assert not email_pattern.search(content), f"{text_path}에 이메일 패턴이 포함되어 있습니다."
        assert not account_pattern.search(content), f"{text_path}에 계좌번호 패턴이 포함되어 있습니다."

    has_built_guide = built_guide_html.is_file()
    if has_built_guide:
        assert built_shots_dir.is_dir(), "빌드된 dist/guide가 있으나 dist/guide-shots/ 디렉토리가 없습니다."

    for filename, expected_size in EXPECTED_GUIDE_SHOTS:
        shot_path = shots_dir / filename
        assert shot_path.is_file(), f"WebP 스크린샷 파일이 없습니다: {shot_path}"
        raw = shot_path.read_bytes()
        # 경량 최적화 확인: 최소 5KB 이상(빈 파일 방지), 최대 200KB 미만
        assert 5 * 1024 <= len(raw) <= 200 * 1024, f"{filename} 용량 범위 초과: {len(raw)} bytes"
        assert _read_webp_dimensions(raw) == expected_size, f"{filename} 해상도 불일치"
        assert f"/guide-shots/{filename}" in guide_data_text, f"{filename}이 guideData.js에 연결되지 않았습니다."

        if has_built_guide:
            built_shot = built_shots_dir / filename
            assert built_shot.is_file(), f"빌드 산출물에 {filename}이 누락되었습니다."
            assert _read_webp_dimensions(built_shot.read_bytes()) == expected_size

    if has_built_guide:
        monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))
        for filename, expected_size in EXPECTED_GUIDE_SHOTS:
            resp = client.get(f"/guide-shots/{filename}")
            assert resp.status_code == 200, f"/guide-shots/{filename} 서빙 실패"
            assert resp.headers.get("content-type", "").startswith("image/webp")
            assert _read_webp_dimensions(resp.content) == expected_size


def test_real_guide_public_assets_and_meta_tags(client: TestClient, monkeypatch) -> None:
    """실제 프론트엔드 /guide 엔트리 HTML, /og-guide.png(1200x630), /robots.txt 계약을 검증합니다."""
    frontend_dir = Path(__file__).resolve().parents[1] / "src" / "frontend"
    public_dir = frontend_dir / "public"
    dist_dir = frontend_dir / "dist"

    # 1. /og-guide.png 원본 파일 유효성 및 크기(1200x630)
    og_path = public_dir / "og-guide.png"
    assert og_path.is_file()
    width, height = _read_png_dimensions(og_path.read_bytes())
    assert (width, height) == (1200, 630)

    # 2. /robots.txt 원본 파일 크롤링 차단
    robots_path = public_dir / "robots.txt"
    assert robots_path.is_file()
    assert "Disallow: /" in robots_path.read_text(encoding="utf-8")

    # 3. 정적 /guide HTML <head> 필수 메타태그 (원본 및 빌드 산출물)
    html_targets = [frontend_dir / "guide" / "index.html"]
    built_guide_html = dist_dir / "guide" / "index.html"
    if built_guide_html.is_file():
        html_targets.append(built_guide_html)

    for html_path in html_targets:
        parser = _MetaTagParser()
        parser.feed(html_path.read_text(encoding="utf-8"))

        meta_by_name = {m["name"].lower(): m.get("content", "") for m in parser.metas if "name" in m}
        meta_by_prop = {
            m["property"].lower(): m.get("content", "") for m in parser.metas if "property" in m
        }

        assert meta_by_name.get("robots") == "noindex, nofollow", f"{html_path} robots 메타 불일치"
        assert meta_by_prop.get("og:title"), f"{html_path} og:title 누락"
        assert meta_by_prop.get("og:description"), f"{html_path} og:description 누락"
        assert meta_by_prop.get("og:image") == "/og-guide.png", f"{html_path} og:image 불일치"
        assert meta_by_name.get("twitter:card") == "summary_large_image", (
            f"{html_path} twitter:card 불일치"
        )

    # 4. 빌드된 dist가 존재하면 FastAPI가 실제 /guide, /og-guide.png, /robots.txt를 정상 서빙
    if built_guide_html.is_file():
        monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

        guide_resp = client.get("/guide")
        assert guide_resp.status_code == 200
        assert guide_resp.headers.get("x-robots-tag") == "noindex, nofollow"
        assert guide_resp.headers.get("cache-control") == "no-cache"

        og_resp = client.get("/og-guide.png")
        assert og_resp.status_code == 200
        assert og_resp.headers.get("content-type", "").startswith("image/png")
        assert _read_png_dimensions(og_resp.content) == (1200, 630)

        robots_resp = client.get("/robots.txt")
        assert robots_resp.status_code == 200
        assert "Disallow: /" in robots_resp.text
