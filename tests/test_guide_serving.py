# -*- coding: utf-8 -*-
"""공개 사용 매뉴얼(/guide) 비인증 정적 서빙, 헤더 및 에셋 유효성 테스트 모듈입니다."""

from html.parser import HTMLParser
from pathlib import Path
import struct
from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.services.auth_service import get_auth_settings


SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
}


def _assert_security_headers(resp) -> None:
    """응답에 필수 보안 헤더 3종이 포함되어 있는지 검증합니다."""
    for header, expected in SECURITY_HEADERS.items():
        assert resp.headers.get(header) == expected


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
            _assert_security_headers(resp)

        # HEAD 요청도 동일 헤더로 200 응답
        head_resp = client.head("/guide")
        assert head_resp.status_code == 200
        assert head_resp.headers.get("x-robots-tag") == "noindex, nofollow"
        assert head_resp.headers.get("cache-control") == "no-cache"
        _assert_security_headers(head_resp)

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
