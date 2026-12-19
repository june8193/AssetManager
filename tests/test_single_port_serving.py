# -*- coding: utf-8 -*-
"""단일 포트 정적 자산·SPA 서빙 및 보안 응답 헤더 테스트 모듈입니다."""

from pathlib import Path
from fastapi.testclient import TestClient

from src.backend.main import app


SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
}


def _assert_security_headers(resp) -> None:
    """응답에 필수 보안 헤더 3종이 모두 포함되어 있는지 검증합니다."""
    for header, expected in SECURITY_HEADERS.items():
        assert resp.headers.get(header) == expected


def _create_mock_dist(tmp_path: Path) -> Path:
    """테스트용 프론트엔드 dist 디렉토리를 생성합니다."""
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>AssetManager SPA</body></html>", encoding="utf-8")
    (dist_dir / "sw.js").write_text("self.addEventListener('install', () => {});", encoding="utf-8")
    (dist_dir / "registerSW.js").write_text("navigator.serviceWorker.register('/sw.js');", encoding="utf-8")
    (dist_dir / "manifest.webmanifest").write_text('{"name":"AssetManager"}', encoding="utf-8")
    (dist_dir / "version.json").write_text(
        '{"version":"2.17.0","buildId":"build-test-1","builtAt":"2026-01-01T00:00:00.000Z"}',
        encoding="utf-8",
    )
    (assets_dir / "app-abc123.js").write_text("console.log('assetmanager');", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('assetmanager');", encoding="utf-8")
    return dist_dir


def test_security_headers_present_on_api_and_404_responses(client: TestClient) -> None:
    """API 정상 응답과 404 오류 응답 모두에 필수 보안 헤더가 포함되어야 합니다."""
    ok_resp = client.get("/api/auth/me")
    assert ok_resp.status_code == 200
    _assert_security_headers(ok_resp)

    not_found_resp = client.get("/api/does-not-exist")
    assert not_found_resp.status_code == 404
    _assert_security_headers(not_found_resp)

    preflight_resp = client.options(
        "/api/auth/me",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight_resp.status_code == 200
    _assert_security_headers(preflight_resp)


def test_single_port_serves_static_assets_and_spa_fallback(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """빌드된 dist 디렉토리가 있으면 정적 자산과 SPA fallback을 서빙하고 /api/*는 우선 매칭합니다."""
    dist_dir = _create_mock_dist(tmp_path)
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

    # 1. 루트 경로 -> index.html
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "AssetManager SPA" in root_resp.text
    _assert_security_headers(root_resp)

    # 2. 정적 자산 파일 -> 해당 파일 내용
    js_resp = client.get("/assets/app.js")
    assert js_resp.status_code == 200
    assert "console.log('assetmanager');" in js_resp.text

    manifest_resp = client.get("/manifest.webmanifest")
    assert manifest_resp.status_code == 200
    assert '"AssetManager"' in manifest_resp.text

    # 3. SPA 클라이언트 라우트 -> index.html fallback
    for spa_path in ("/dashboard", "/m/assets", "/system/settings"):
        spa_resp = client.get(spa_path)
        assert spa_resp.status_code == 200
        assert "AssetManager SPA" in spa_resp.text

    # 4. 기존 /api/* 라우터가 fallback보다 우선 매칭됨
    api_resp = client.get("/api/auth/me")
    assert api_resp.status_code == 200
    assert "authenticated" in api_resp.json()

    # 5. 미존재 /api/* 경로는 메서드와 무관하게 index.html이 아닌 404 JSON 반환
    for method in ("get", "post", "put", "delete"):
        missing_api_resp = getattr(client, method)("/api/nonexistent/endpoint")
        assert missing_api_resp.status_code == 404
        assert missing_api_resp.headers.get("content-type", "").startswith("application/json")
        assert missing_api_resp.json()["detail"] == "Not Found"


def test_single_port_blocks_path_traversal(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """dist 상위 디렉토리로의 경로 순회 시도는 차단되어야 합니다."""
    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("TOP_SECRET", encoding="utf-8")
    dist_dir = _create_mock_dist(tmp_path)
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

    resp = client.get("/..%2Fsecret.txt")
    assert resp.status_code in (200, 400, 404)
    assert "TOP_SECRET" not in resp.text


def test_settings_toml_example_contains_valid_auth_template() -> None:
    """settings.toml.example의 [auth] 템플릿이 Settings로 정상 로드되어야 합니다."""
    from src.backend.config import Settings

    example_path = Path(__file__).resolve().parents[1] / "settings.toml.example"
    settings = Settings.load_from_toml(example_path)

    assert settings.auth.session_cookie_name == "assetmanager_session"
    assert settings.auth.session_ttl_days == 180
    assert settings.auth.session_cookie_secure is True
    assert settings.auth.dev_auth_bypass is False
    assert "admin@example.com" in settings.auth.admin_emails
    assert "family@example.com" in settings.auth.viewer_emails


def test_single_port_applies_no_cache_headers_to_entrypoints_and_spa_fallback(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """진입점, PWA 제어 파일, version.json 및 SPA fallback 응답에는 비캐시 헤더가 적용되어야 합니다."""
    dist_dir = _create_mock_dist(tmp_path)
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

    no_cache_paths = (
        "/",
        "/index.html",
        "/sw.js",
        "/registerSW.js",
        "/manifest.webmanifest",
        "/version.json",
        "/dashboard",
        "/m/settings",
    )

    for path in no_cache_paths:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} 응답 코드 오류"
        assert resp.headers.get("cache-control") == "no-cache, no-store, must-revalidate", (
            f"{path} Cache-Control 불일치: {resp.headers.get('cache-control')}"
        )
        assert resp.headers.get("pragma") == "no-cache", (
            f"{path} Pragma 불일치: {resp.headers.get('pragma')}"
        )
        _assert_security_headers(resp)


def test_single_port_applies_immutable_cache_headers_to_hashed_assets(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """/assets/* 하위 정적 번들 파일에는 장기 immutable 캐시 헤더가 적용되어야 합니다."""
    dist_dir = _create_mock_dist(tmp_path)
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

    for asset_path in ("/assets/app-abc123.js", "/assets/app.js"):
        resp = client.get(asset_path)
        assert resp.status_code == 200
        assert resp.headers.get("cache-control") == "public, max-age=31536000, immutable"
        assert resp.headers.get("pragma") is None
        _assert_security_headers(resp)

