# -*- coding: utf-8 -*-
"""OAuth 2.1 Discovery 메타데이터, DCR 및 Admin 사전 등록 클라이언트 API 통합 테스트 모듈입니다."""

from fastapi.testclient import TestClient

from src.backend.config import AuthConfig, Settings
from src.backend.main import app
from src.backend.services.auth_service import get_auth_settings


def _build_auth_config(
    *,
    public_base_url: str = "",
    google_redirect_uri: str = "https://asset.example.com/api/auth/google/callback",
) -> AuthConfig:
    """테스트용 AuthConfig 인스턴스를 생성합니다."""
    return AuthConfig(
        google_client_id="google-client-123",
        google_client_secret="google-secret-456",
        google_redirect_uri=google_redirect_uri,
        oauth_state_secret="super-secret-hmac-key",
        session_cookie_secure=False,
        session_ttl_days=180,
        admin_emails=["admin@example.com"],
        viewer_emails=["viewer@example.com"],
        mcp_api_key="test-mcp-key",
        public_base_url=public_base_url,
    )


def test_public_base_url_config_toml_and_env_override(tmp_path, monkeypatch):
    """[auth].public_base_url TOML 파싱 및 PUBLIC_BASE_URL 환경변수 오버라이드를 검증합니다."""
    settings_file = tmp_path / "oauth_settings.toml"
    settings_file.write_text(
        """
[auth]
public_base_url = "https://toml-base.example.com/"
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("SETTINGS_PATH", str(settings_file))
    loaded = Settings.load_from_toml()
    assert loaded.auth.public_base_url == "https://toml-base.example.com/"

    monkeypatch.setenv("PUBLIC_BASE_URL", "https://env-base.example.com")
    overridden = Settings.load_from_toml()
    assert overridden.auth.public_base_url == "https://env-base.example.com"


def test_oauth_discovery_uses_public_base_url_priority(client: TestClient):
    """PUBLIC_BASE_URL 설정 시 RFC 9728 / RFC 8414 메타데이터가 해당 URL을 최우선 사용합니다."""
    cfg = _build_auth_config(
        public_base_url="https://funnel.tailnet.ts.net/",
        google_redirect_uri="https://other.example.com/api/auth/google/callback",
    )
    app.dependency_overrides[get_auth_settings] = lambda: cfg

    pr_resp = client.get("/.well-known/oauth-protected-resource")
    assert pr_resp.status_code == 200
    assert pr_resp.json() == {
        "resource": "https://funnel.tailnet.ts.net/mcp",
        "authorization_servers": ["https://funnel.tailnet.ts.net"],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["mcp"],
    }

    as_resp = client.get("/.well-known/oauth-authorization-server")
    assert as_resp.status_code == 200
    as_data = as_resp.json()
    assert as_data["issuer"] == "https://funnel.tailnet.ts.net"
    assert as_data["authorization_endpoint"] == "https://funnel.tailnet.ts.net/oauth/authorize"
    assert as_data["token_endpoint"] == "https://funnel.tailnet.ts.net/oauth/token"
    assert as_data["registration_endpoint"] == "https://funnel.tailnet.ts.net/oauth/register"
    assert as_data["revocation_endpoint"] == "https://funnel.tailnet.ts.net/oauth/revoke"
    assert as_data["response_types_supported"] == ["code"]
    assert as_data["grant_types_supported"] == ["authorization_code", "refresh_token"]
    assert as_data["code_challenge_methods_supported"] == ["S256"]
    assert as_data["token_endpoint_auth_methods_supported"] == ["none", "client_secret_post"]


def test_oauth_discovery_falls_back_to_google_redirect_origin_and_proxy_headers(client: TestClient):
    """PUBLIC_BASE_URL 미설정 시 google_redirect_uri origin, 그 다음 프록시 헤더 순으로 fallback합니다."""
    # 1. google_redirect_uri origin fallback
    cfg_redirect = _build_auth_config(
        public_base_url="",
        google_redirect_uri="https://redirect-origin.example.com:8443/api/auth/google/callback",
    )
    app.dependency_overrides[get_auth_settings] = lambda: cfg_redirect
    resp = client.get("/.well-known/oauth-protected-resource")
    assert resp.status_code == 200
    assert resp.json()["resource"] == "https://redirect-origin.example.com:8443/mcp"
    assert resp.json()["authorization_servers"] == ["https://redirect-origin.example.com:8443"]

    # 2. 프록시 헤더 fallback (둘 다 미설정 시)
    cfg_proxy = _build_auth_config(public_base_url="", google_redirect_uri="")
    app.dependency_overrides[get_auth_settings] = lambda: cfg_proxy
    resp_proxy = client.get(
        "/.well-known/oauth-authorization-server",
        headers={
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "proxy.tailnet.ts.net",
        },
    )
    assert resp_proxy.status_code == 200
    assert resp_proxy.json()["issuer"] == "https://proxy.tailnet.ts.net"
    assert resp_proxy.json()["registration_endpoint"] == "https://proxy.tailnet.ts.net/oauth/register"


def test_spa_fallback_does_not_intercept_well_known_or_oauth(client: TestClient):
    """SPA fallback이 /.well-known 및 /oauth 하위 미존재 경로를 가로채지 않고 404 JSON을 반환합니다."""
    for path in ("/.well-known/unknown-resource", "/oauth/nonexistent"):
        resp = client.get(path)
        assert resp.status_code == 404
        assert resp.headers["content-type"].startswith("application/json")
        assert resp.json() == {"detail": "Not Found"}


def test_dcr_register_valid_redirect_uris_and_secret_hashing(client: TestClient, db_session):
    """POST /oauth/register가 https 및 localhost/127.0.0.1 리디렉션 URI를 허용하고 시크릿을 해시 저장합니다."""
    from src.backend.models import OAuthClient

    # 1. Public PKCE 클라이언트 (token_endpoint_auth_method=none)
    resp = client.post(
        "/oauth/register",
        json={
            "client_name": "Gemini App",
            "redirect_uris": [
                "https://gemini.google.com/oauth/callback",
                "http://localhost:3000/cb",
                "http://127.0.0.1:8080/callback",
            ],
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["client_id"].startswith("am_")
    assert data["client_name"] == "Gemini App"
    assert data["redirect_uris"] == [
        "https://gemini.google.com/oauth/callback",
        "http://localhost:3000/cb",
        "http://127.0.0.1:8080/callback",
    ]
    assert data["token_endpoint_auth_method"] == "none"
    assert "client_secret" not in data
    assert isinstance(data["client_id_issued_at"], int)

    row = db_session.query(OAuthClient).filter(OAuthClient.client_id == data["client_id"]).one()
    assert row.is_dynamic is True
    assert row.client_secret_hash is None

    # 2. Confidential DCR 클라이언트 (client_secret_post)
    resp_secret = client.post(
        "/oauth/register",
        json={
            "client_name": "Confidential MCP Client",
            "redirect_uris": ["https://client.example.com/cb"],
            "token_endpoint_auth_method": "client_secret_post",
        },
    )
    assert resp_secret.status_code == 201
    secret_data = resp_secret.json()
    raw_secret = secret_data["client_secret"]
    assert raw_secret
    row_secret = db_session.query(OAuthClient).filter(OAuthClient.client_id == secret_data["client_id"]).one()
    assert row_secret.client_secret_hash is not None
    assert row_secret.client_secret_hash != raw_secret
    assert len(row_secret.client_secret_hash) == 64


def test_dcr_register_rejects_invalid_redirect_uris(client: TestClient):
    """POST /oauth/register가 비허용 스킴/호스트 및 fragment 포함 redirect_uri를 거부합니다."""
    invalid_cases = [
        [],
        ["http://example.com/callback"],
        ["http://192.168.0.10:8000/callback"],
        ["javascript:alert(1)"],
        ["https://app.example.com/callback#fragment"],
        ["/relative/callback"],
    ]
    for bad_uris in invalid_cases:
        resp = client.post(
            "/oauth/register",
            json={"client_name": "Bad Client", "redirect_uris": bad_uris},
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["error"] in ("invalid_redirect_uri", "invalid_client_metadata")


def test_dcr_register_ip_rate_limit(client: TestClient):
    """POST /oauth/register에 IP 기반 슬라이딩 윈도우 rate-limit이 적용됩니다."""
    from src.backend.services.rate_limiter import SlidingWindowRateLimiter, get_oauth_rate_limiter

    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)
    app.dependency_overrides[get_oauth_rate_limiter] = lambda: limiter

    payload = {
        "client_name": "Rate Limited Client",
        "redirect_uris": ["https://client.example.com/cb"],
    }
    assert client.post("/oauth/register", json=payload, headers={"X-Forwarded-For": "203.0.113.10"}).status_code == 201
    assert client.post("/oauth/register", json=payload, headers={"X-Forwarded-For": "203.0.113.10"}).status_code == 201
    blocked = client.post("/oauth/register", json=payload, headers={"X-Forwarded-For": "203.0.113.10"})
    assert blocked.status_code == 429

    # 다른 IP는 허용
    assert client.post("/oauth/register", json=payload, headers={"X-Forwarded-For": "203.0.113.11"}).status_code == 201


def test_dcr_register_cleans_up_expired_unused_clients(client: TestClient, db_session):
    """24시간 이상 경과한 미사용 DCR 클라이언트는 정리되고, 연결된 클라이언트·최근 클라이언트는 유지됩니다."""
    import datetime
    import json
    from src.backend.models import OAuthClient, OAuthConnection

    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    old_unused = OAuthClient(
        client_id="am_old_unused",
        client_name="Old Unused",
        redirect_uris_json=json.dumps(["https://old.example.com/cb"]),
        is_dynamic=True,
        token_endpoint_auth_method="none",
        created_at=now - datetime.timedelta(hours=25),
    )
    fresh_unused = OAuthClient(
        client_id="am_fresh_unused",
        client_name="Fresh Unused",
        redirect_uris_json=json.dumps(["https://fresh.example.com/cb"]),
        is_dynamic=True,
        token_endpoint_auth_method="none",
        created_at=now - datetime.timedelta(hours=2),
    )
    old_connected = OAuthClient(
        client_id="am_old_connected",
        client_name="Old Connected",
        redirect_uris_json=json.dumps(["https://connected.example.com/cb"]),
        is_dynamic=True,
        token_endpoint_auth_method="none",
        created_at=now - datetime.timedelta(hours=48),
    )
    db_session.add_all([old_unused, fresh_unused, old_connected])
    db_session.flush()

    db_session.add(
        OAuthConnection(
            client_id="am_old_connected",
            user_email="admin@example.com",
            scope="mcp",
            created_at=now - datetime.timedelta(hours=47),
        )
    )
    db_session.commit()

    resp = client.post(
        "/oauth/register",
        json={"client_name": "New DCR", "redirect_uris": ["https://new.example.com/cb"]},
    )
    assert resp.status_code == 201

    remaining_ids = {c.client_id for c in db_session.query(OAuthClient).all()}
    assert "am_old_unused" not in remaining_ids
    assert "am_fresh_unused" in remaining_ids
    assert "am_old_connected" in remaining_ids


def test_admin_oauth_clients_crud_and_one_time_secret(client: TestClient, db_session, monkeypatch):
    """Admin이 사전 등록 OAuth 클라이언트를 생성(1회성 시크릿)·조회(시크릿 미포함)·삭제할 수 있습니다."""
    from src.backend.models import OAuthClient
    from src.backend.services.oauth_service import create_oauth_client
    from src.backend.services.auth_service import create_auth_session

    monkeypatch.setenv("APP_ENV", "production")
    cfg = _build_auth_config()
    app.dependency_overrides[get_auth_settings] = lambda: cfg

    admin_token, _ = create_auth_session(
        db_session,
        email="admin@example.com",
        name="Admin User",
        picture=None,
    )
    cookies = {cfg.session_cookie_name: admin_token}

    # DCR 클라이언트는 Admin 사전 등록 목록에 노출되지 않아야 함
    create_oauth_client(
        db_session,
        client_name="Dynamic Client",
        redirect_uris=["https://dyn.example.com/cb"],
        is_dynamic=True,
        token_endpoint_auth_method="none",
    )

    # 1. 생성 (응답에 1회만 client_secret 원문 포함)
    create_resp = client.post(
        "/api/admin/oauth-clients",
        json={
            "client_name": "Manual Desktop Client",
            "redirect_uris": ["https://manual.example.com/cb", "http://localhost:9000/cb"],
        },
        cookies=cookies,
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    client_id = created["client_id"]
    raw_secret = created["client_secret"]
    assert client_id.startswith("am_")
    assert raw_secret
    assert created["client_name"] == "Manual Desktop Client"
    assert created["redirect_uris"] == ["https://manual.example.com/cb", "http://localhost:9000/cb"]
    assert created["created_by_email"] == "admin@example.com"

    row = db_session.query(OAuthClient).filter(OAuthClient.client_id == client_id).one()
    assert row.is_dynamic is False
    assert row.client_secret_hash is not None
    assert row.client_secret_hash != raw_secret
    assert len(row.client_secret_hash) == 64

    # 2. 목록 조회 (시크릿 미포함, 사전 등록 클라이언트만 반환)
    list_resp = client.get("/api/admin/oauth-clients", cookies=cookies)
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 1
    assert items[0]["client_id"] == client_id
    assert items[0]["client_name"] == "Manual Desktop Client"
    assert items[0]["has_client_secret"] is True
    assert "client_secret" not in items[0]
    assert "client_secret_hash" not in items[0]

    # 3. 잘못된 redirect_uri 거부
    bad_resp = client.post(
        "/api/admin/oauth-clients",
        json={"client_name": "Bad", "redirect_uris": ["http://evil.example.com/cb"]},
        cookies=cookies,
    )
    assert bad_resp.status_code == 400

    # 4. 삭제 및 미존재 404
    del_resp = client.delete(f"/api/admin/oauth-clients/{client_id}", cookies=cookies)
    assert del_resp.status_code == 200
    assert client.get("/api/admin/oauth-clients", cookies=cookies).json() == []
    assert client.delete(f"/api/admin/oauth-clients/{client_id}", cookies=cookies).status_code == 404


def test_admin_oauth_clients_rejects_viewer_mcp_and_unauthenticated(client: TestClient, db_session, monkeypatch):
    """Viewer·MCP API Key 호출은 403으로, 미인증 호출은 401로 거부됩니다."""
    from src.backend.services.auth_service import create_auth_session

    monkeypatch.setenv("APP_ENV", "production")
    cfg = _build_auth_config()
    app.dependency_overrides[get_auth_settings] = lambda: cfg

    # 1. 미인증 -> 401
    assert client.get("/api/admin/oauth-clients").status_code == 401
    assert client.post(
        "/api/admin/oauth-clients",
        json={"client_name": "X", "redirect_uris": ["https://x.example.com/cb"]},
    ).status_code == 401

    # 2. Viewer -> 403 (GET/POST/DELETE 모두)
    viewer_token, _ = create_auth_session(
        db_session,
        email="viewer@example.com",
        name="Viewer User",
        picture=None,
    )
    viewer_cookies = {cfg.session_cookie_name: viewer_token}
    assert client.get("/api/admin/oauth-clients", cookies=viewer_cookies).status_code == 403
    assert client.post(
        "/api/admin/oauth-clients",
        json={"client_name": "X", "redirect_uris": ["https://x.example.com/cb"]},
        cookies=viewer_cookies,
    ).status_code == 403
    assert client.delete("/api/admin/oauth-clients/am_nonexistent", cookies=viewer_cookies).status_code == 403

    # 3. 레거시 X-API-Key 및 Bearer 토큰 -> 401 (REST /api/* 세션 쿠키 전용)
    mcp_headers = {"X-API-Key": cfg.mcp_api_key}
    assert client.get("/api/admin/oauth-clients", headers=mcp_headers).status_code == 401
