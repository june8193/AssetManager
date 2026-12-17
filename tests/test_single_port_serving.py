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
    (dist_dir / "manifest.webmanifest").write_text('{"name":"AssetManager"}', encoding="utf-8")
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

