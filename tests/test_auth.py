# -*- coding: utf-8 -*-
"""인증 설정, DB 세션, Fail-Closed 가드 및 인증 엔드포인트 테스트 모듈입니다."""

from src.backend.config import Settings


def test_auth_config_defaults_and_toml_loading(tmp_path, monkeypatch):
    """[auth] 섹션의 기본값 및 settings.toml 파싱·이메일 정규화를 검증합니다."""
    # 기본값 검증 (섹션 누락 시)
    missing_file = tmp_path / "missing.toml"
    monkeypatch.setenv("SETTINGS_PATH", str(missing_file))
    default_settings = Settings.load_from_toml()

    assert default_settings.auth.session_cookie_name == "assetmanager_session"
    assert default_settings.auth.session_ttl_days == 180
    assert default_settings.auth.session_cookie_secure is True
    assert default_settings.auth.dev_auth_bypass is False
    assert default_settings.auth.admin_emails == []
    assert default_settings.auth.viewer_emails == []

    # TOML 파싱 및 이메일 소문자·공백 제거 정규화 검증
    settings_file = tmp_path / "auth_settings.toml"
    settings_file.write_text(
        """
[auth]
google_client_id = "client-123"
google_client_secret = "secret-456"
google_redirect_uri = "https://app.example.com/api/auth/google/callback"
session_cookie_name = "custom_session"
session_ttl_days = 30
session_cookie_secure = false
oauth_state_secret = "state-secret-xyz"
admin_emails = ["  Admin@Example.COM ", "owner@example.com"]
viewer_emails = [" Viewer@Example.COM", "admin@example.com "]
mcp_api_key = "mcp-key-999"
dev_auth_bypass = true
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("SETTINGS_PATH", str(settings_file))
    loaded = Settings.load_from_toml()

    assert loaded.auth.google_client_id == "client-123"
    assert loaded.auth.google_client_secret == "secret-456"
    assert loaded.auth.google_redirect_uri == "https://app.example.com/api/auth/google/callback"
    assert loaded.auth.session_cookie_name == "custom_session"
    assert loaded.auth.session_ttl_days == 30
    assert loaded.auth.session_cookie_secure is False
    assert loaded.auth.oauth_state_secret == "state-secret-xyz"
    assert loaded.auth.admin_emails == ["admin@example.com", "owner@example.com"]
    assert loaded.auth.viewer_emails == ["viewer@example.com", "admin@example.com"]
    assert loaded.auth.mcp_api_key == "mcp-key-999"
    assert loaded.auth.dev_auth_bypass is True

    # 역할 판정: 동일 이메일이 양쪽에 있으면 admin 우선
    assert loaded.auth.resolve_role(" ADMIN@EXAMPLE.COM ") == "admin"
    assert loaded.auth.resolve_role("viewer@example.com") == "viewer"
    assert loaded.auth.resolve_role("stranger@example.com") is None


def test_auth_config_env_overrides(tmp_path, monkeypatch):
    """[auth] 설정이 환경변수로 정상 오버라이드되는지 검증합니다."""
    settings_file = tmp_path / "base.toml"
    settings_file.write_text(
        """
[auth]
google_client_id = "toml-client"
admin_emails = ["old@example.com"]
dev_auth_bypass = false
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("SETTINGS_PATH", str(settings_file))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "env-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "env-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://env.example.com/callback")
    monkeypatch.setenv("SESSION_COOKIE_NAME", "env_cookie")
    monkeypatch.setenv("SESSION_TTL_DAYS", "90")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    monkeypatch.setenv("OAUTH_STATE_SECRET", "env-state-secret")
    monkeypatch.setenv("ADMIN_EMAILS", " EnvAdmin@Example.com , second@example.com ")
    monkeypatch.setenv("VIEWER_EMAILS", "EnvViewer@Example.com")
    monkeypatch.setenv("MCP_API_KEY", "env-mcp-key")
    monkeypatch.setenv("DEV_AUTH_BYPASS", "true")

    loaded = Settings.load_from_toml()

    assert loaded.auth.google_client_id == "env-client"
    assert loaded.auth.google_client_secret == "env-secret"
    assert loaded.auth.google_redirect_uri == "https://env.example.com/callback"
    assert loaded.auth.session_cookie_name == "env_cookie"
    assert loaded.auth.session_ttl_days == 90
    assert loaded.auth.session_cookie_secure is False
    assert loaded.auth.oauth_state_secret == "env-state-secret"
    assert loaded.auth.admin_emails == ["envadmin@example.com", "second@example.com"]
    assert loaded.auth.viewer_emails == ["envviewer@example.com"]
    assert loaded.auth.mcp_api_key == "env-mcp-key"
    assert loaded.auth.dev_auth_bypass is True


def test_migration_creates_auth_sessions_table():
    """Alembic 마이그레이션 실행 시 auth_sessions 테이블과 필수 컬럼이 생성되는지 검증합니다."""
    from sqlalchemy import create_engine, inspect
    from src.backend.migrations import run_migrations

    engine = create_engine("sqlite:///:memory:")
    run_migrations(engine)

    inspector = inspect(engine)
    assert "auth_sessions" in inspector.get_table_names()

    columns = {col["name"] for col in inspector.get_columns("auth_sessions")}
    expected_columns = {
        "id",
        "token_hash",
        "email",
        "name",
        "picture",
        "created_at",
        "expires_at",
        "revoked_at",
    }
    assert expected_columns.issubset(columns)

    indexes = inspector.get_indexes("auth_sessions")
    token_hash_indexes = [idx for idx in indexes if "token_hash" in idx["column_names"]]
    assert any(idx.get("unique") for idx in token_hash_indexes)


def test_session_lifecycle_hash_expiry_revocation_and_dynamic_role(db_session):
    """세션 생성(SHA-256 해시), 검증, 만료, 폐기 및 화이트리스트 동적 역할 판정을 검증합니다."""
    import datetime
    import hashlib
    from src.backend.config import AuthConfig
    from src.backend.models import AuthSession
    from src.backend.services.auth_service import (
        authenticate_session_token,
        create_auth_session,
        revoke_session_by_token,
    )

    auth_config = AuthConfig(
        admin_emails=["admin@example.com"],
        viewer_emails=["viewer@example.com"],
        session_ttl_days=30,
    )

    # 1. 세션 생성: 원문 토큰 반환, DB에는 SHA-256 해시 저장
    now = datetime.datetime(2026, 12, 17, 12, 0, 0)
    raw_token, row = create_auth_session(
        db=db_session,
        email="  Admin@Example.com ",
        name="홍길동",
        picture="https://example.com/p.png",
        ttl_days=auth_config.session_ttl_days,
        now=now,
    )
    expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    assert row.token_hash == expected_hash
    assert row.token_hash != raw_token
    assert row.email == "admin@example.com"
    assert row.expires_at == now + datetime.timedelta(days=30)

    # 2. 유효한 세션 검증
    ctx = authenticate_session_token(
        db=db_session,
        raw_token=raw_token,
        auth_config=auth_config,
        now=now + datetime.timedelta(days=1),
    )
    assert ctx is not None
    assert ctx.authenticated is True
    assert ctx.email == "admin@example.com"
    assert ctx.role == "admin"
    assert ctx.auth_method == "session"

    # 3. 동적 역할 판정: 설정에서 admin -> viewer로 변경 시 즉시 viewer로 반영
    downgraded_config = AuthConfig(
        admin_emails=[],
        viewer_emails=["admin@example.com"],
    )
    ctx_viewer = authenticate_session_token(
        db=db_session,
        raw_token=raw_token,
        auth_config=downgraded_config,
        now=now + datetime.timedelta(days=1),
    )
    assert ctx_viewer is not None
    assert ctx_viewer.role == "viewer"

    # 4. 화이트리스트에서 제거되면 즉시 세션 폐기 및 거부
    removed_config = AuthConfig(admin_emails=[], viewer_emails=[])
    ctx_removed = authenticate_session_token(
        db=db_session,
        raw_token=raw_token,
        auth_config=removed_config,
        now=now + datetime.timedelta(days=2),
    )
    assert ctx_removed is None
    db_session.refresh(row)
    assert row.revoked_at is not None

    # 5. 만료된 세션 거부
    expired_token, _ = create_auth_session(
        db=db_session,
        email="viewer@example.com",
        name="Viewer",
        picture=None,
        ttl_days=1,
        now=now,
    )
    assert (
        authenticate_session_token(
            db=db_session,
            raw_token=expired_token,
            auth_config=auth_config,
            now=now + datetime.timedelta(days=1, seconds=1),
        )
        is None
    )

    # 6. 명시적 폐기(로그아웃) 후 거부
    active_token, active_row = create_auth_session(
        db=db_session,
        email="viewer@example.com",
        name="Viewer",
        picture=None,
        ttl_days=10,
        now=now,
    )
    assert revoke_session_by_token(db=db_session, raw_token=active_token, now=now) is True
    assert (
        authenticate_session_token(
            db=db_session,
            raw_token=active_token,
            auth_config=auth_config,
            now=now + datetime.timedelta(minutes=5),
        )
        is None
    )
    db_session.refresh(active_row)
    assert active_row.revoked_at == now
    assert db_session.query(AuthSession).count() == 3


def test_production_fail_closed_guard_blocks_unauthenticated_and_local_bypass(
    db_session, monkeypatch
):
    """APP_ENV=production에서 미인증 요청, dev_auth_bypass=True, 127.0.0.1 요청 모두 401로 차단되는지 검증합니다."""
    from fastapi.testclient import TestClient
    from src.backend.config import AuthConfig
    from src.backend.main import app
    from src.backend.services.auth_service import create_auth_session, get_auth_settings

    monkeypatch.setenv("APP_ENV", "production")
    prod_auth = AuthConfig(
        google_client_id="gid",
        google_client_secret="gsec",
        google_redirect_uri="https://app.example.com/api/auth/google/callback",
        oauth_state_secret="state-secret",
        admin_emails=["admin@example.com"],
        dev_auth_bypass=True,  # 운영에서는 무시되어야 함
    )
    app.dependency_overrides[get_auth_settings] = lambda: prod_auth

    try:
        client = TestClient(app, client=("127.0.0.1", 50000))

        # 1. 보호 API는 미인증 시 401 (127.0.0.1 + dev_auth_bypass=True 여도 우회 불가)
        resp_accounts = client.get("/api/db/users")
        assert resp_accounts.status_code == 401

        resp_system = client.get("/api/v1/system/db/tables")
        assert resp_system.status_code == 401

        # 2. GET /api/auth/me는 미인증 시 200 + authenticated: false
        resp_me_unauth = client.get("/api/auth/me")
        assert resp_me_unauth.status_code == 200
        assert resp_me_unauth.json()["authenticated"] is False

        # 3. 유효한 세션 쿠키로 요청 시 보호 API 통과 및 /api/auth/me 인증 정보 반환
        raw_token, _ = create_auth_session(
            db=db_session,
            email="admin@example.com",
            name="관리자",
            picture="https://example.com/a.png",
            ttl_days=30,
        )
        client.cookies.set("assetmanager_session", raw_token)

        resp_me_auth = client.get("/api/auth/me")
        assert resp_me_auth.status_code == 200
        me_data = resp_me_auth.json()
        assert me_data["authenticated"] is True
        assert me_data["email"] == "admin@example.com"
        assert me_data["name"] == "관리자"
        assert me_data["role"] == "admin"
        assert me_data["auth_method"] == "session"

        resp_accounts_auth = client.get("/api/db/users")
        assert resp_accounts_auth.status_code == 200

        # 4. POST /api/auth/logout 호출 시 DB 세션 폐기 및 쿠키 삭제, 이후 401
        resp_logout = client.post("/api/auth/logout")
        assert resp_logout.status_code == 200
        assert resp_logout.json()["authenticated"] is False
        set_cookie_header = resp_logout.headers.get("set-cookie", "")
        assert "assetmanager_session=" in set_cookie_header

        resp_after_logout = client.get("/api/db/users")
        assert resp_after_logout.status_code == 401
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def test_production_fail_closed_when_oauth_or_whitelist_missing(db_session, monkeypatch):
    """APP_ENV=production에서 OAuth 또는 화이트리스트 필수 설정 누락 시 Fail-Closed(503)로 차단되는지 검증합니다."""
    from fastapi.testclient import TestClient
    from src.backend.config import AuthConfig
    from src.backend.main import app
    from src.backend.services.auth_service import create_auth_session, get_auth_settings

    monkeypatch.setenv("APP_ENV", "production")
    incomplete_auth = AuthConfig(
        google_client_id="",  # OAuth 필수 설정 누락
        admin_emails=[],      # 화이트리스트 누락
    )
    app.dependency_overrides[get_auth_settings] = lambda: incomplete_auth

    try:
        client = TestClient(app)
        raw_token, _ = create_auth_session(
            db=db_session,
            email="admin@example.com",
            name="관리자",
            picture=None,
            ttl_days=30,
        )
        client.cookies.set("assetmanager_session", raw_token)

        # 설정 누락 시 유효한 세션 쿠키가 있어도 보호 API는 503으로 차단
        resp = client.get("/api/db/users")
        assert resp.status_code == 503

        # /api/auth/me는 여전히 200으로 미인증 상태 반환
        resp_me = client.get("/api/auth/me")
        assert resp_me.status_code == 200
        assert resp_me.json()["authenticated"] is False
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def test_dev_and_e2e_auth_bypass_boundary(monkeypatch):
    """APP_ENV=development|e2e에서 dev_auth_bypass 설정에 따른 우회 허용/차단 경계를 검증합니다."""
    from fastapi.testclient import TestClient
    from src.backend.config import AuthConfig
    from src.backend.main import app
    from src.backend.services.auth_service import get_auth_settings

    client = TestClient(app)

    try:
        # 1. development + dev_auth_bypass=True -> 우회 허용
        monkeypatch.setenv("APP_ENV", "development")
        app.dependency_overrides[get_auth_settings] = lambda: AuthConfig(dev_auth_bypass=True)
        resp_dev = client.get("/api/db/users")
        assert resp_dev.status_code == 200
        resp_me = client.get("/api/auth/me")
        assert resp_me.status_code == 200
        assert resp_me.json()["authenticated"] is True
        assert resp_me.json()["auth_method"] == "dev_bypass"

        # 2. e2e + dev_auth_bypass=True -> 우회 허용
        monkeypatch.setenv("APP_ENV", "e2e")
        assert client.get("/api/db/users").status_code == 200

        # 3. development + dev_auth_bypass=False -> 401 차단
        monkeypatch.setenv("APP_ENV", "development")
        app.dependency_overrides[get_auth_settings] = lambda: AuthConfig(dev_auth_bypass=False)
        assert client.get("/api/db/users").status_code == 401
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def _build_prod_oauth_config(
    *,
    session_cookie_secure: bool = True,
    configured: bool = True,
):
    """OAuth 테스트용 운영 AuthConfig 인스턴스를 생성합니다."""
    from src.backend.config import AuthConfig

    if not configured:
        return AuthConfig(google_client_id="", google_redirect_uri="", oauth_state_secret="")
    return AuthConfig(
        google_client_id="google-client-123",
        google_client_secret="google-secret-456",
        google_redirect_uri="https://asset.example.com/api/auth/google/callback",
        oauth_state_secret="super-secret-hmac-key",
        session_cookie_secure=session_cookie_secure,
        session_ttl_days=180,
        admin_emails=["admin@example.com"],
    )


def _override_auth_dependencies(monkeypatch, auth_cfg, oauth_client=None):
    """운영 환경 변수 및 인증/OAuth 의존성을 테스트용으로 설정하는 컨텍스트 매니저를 반환합니다."""
    from contextlib import contextmanager
    from src.backend.adapters.google_oauth import get_google_oauth_client
    from src.backend.main import app
    from src.backend.services.auth_service import get_auth_settings

    @contextmanager
    def _ctx():
        monkeypatch.setenv("APP_ENV", "production")
        app.dependency_overrides[get_auth_settings] = lambda: auth_cfg
        if oauth_client is not None:
            app.dependency_overrides[get_google_oauth_client] = lambda: oauth_client
        try:
            yield
        finally:
            app.dependency_overrides.pop(get_auth_settings, None)
            if oauth_client is not None:
                app.dependency_overrides.pop(get_google_oauth_client, None)

    return _ctx()


def test_google_oauth_login_generates_pkce_and_signed_state_cookie(monkeypatch):
    """GET /api/auth/google/login이 PKCE(S256) 및 서명된 state 쿠키를 생성해 Google 인가 URL로 리다이렉트하는지 검증합니다."""
    from urllib.parse import parse_qs, urlparse
    from fastapi.testclient import TestClient
    from src.backend.main import app

    auth_cfg = _build_prod_oauth_config(session_cookie_secure=True)
    with _override_auth_dependencies(monkeypatch, auth_cfg):
        client = TestClient(app)
        resp = client.get("/api/auth/google/login", follow_redirects=False)
        assert resp.status_code in (302, 307)

        location = resp.headers["location"]
        parsed = urlparse(location)
        assert parsed.scheme == "https"
        assert parsed.netloc == "accounts.google.com"
        assert parsed.path == "/o/oauth2/v2/auth"

        qs = parse_qs(parsed.query)
        assert qs["client_id"] == ["google-client-123"]
        assert qs["redirect_uri"] == ["https://asset.example.com/api/auth/google/callback"]
        assert qs["response_type"] == ["code"]
        assert qs["code_challenge_method"] == ["S256"]
        assert len(qs["code_challenge"][0]) >= 43
        assert len(qs["state"][0]) >= 16
        assert "openid" in qs["scope"][0]
        assert "email" in qs["scope"][0]

        set_cookie = resp.headers.get("set-cookie", "")
        assert "assetmanager_oauth_state=" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite=lax" in set_cookie.lower().replace("samesite=lax", "SameSite=lax")
        assert "Secure" in set_cookie


def test_google_oauth_login_fails_closed_when_oauth_unconfigured(monkeypatch):
    """OAuth 필수 설정이 누락된 경우 GET /api/auth/google/login이 503으로 차단되는지 검증합니다."""
    from fastapi.testclient import TestClient
    from src.backend.main import app

    auth_cfg = _build_prod_oauth_config(configured=False)
    with _override_auth_dependencies(monkeypatch, auth_cfg):
        client = TestClient(app)
        resp = client.get("/api/auth/google/login", follow_redirects=False)
        assert resp.status_code == 503


def test_google_oauth_callback_pkce_success_issues_session_cookie(db_session, monkeypatch):
    """Fake OAuth 어댑터 심으로 login -> callback PKCE 검증, 세션 생성 및 쿠키 발급 후 / 리다이렉트를 검증합니다."""
    import base64
    import hashlib
    from urllib.parse import parse_qs, urlparse
    from fastapi.testclient import TestClient
    from src.backend.adapters.google_oauth import GoogleUserInfo
    from src.backend.main import app
    from src.backend.models import AuthSession

    auth_cfg = _build_prod_oauth_config(session_cookie_secure=True)
    captured_calls = []

    class FakeGoogleOAuthClient:
        async def exchange_code(self, *, code, code_verifier, redirect_uri, client_id, client_secret):
            captured_calls.append({
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "client_secret": client_secret,
            })
            return {"access_token": "fake-access-token"}

        async def fetch_userinfo(self, *, access_token):
            assert access_token == "fake-access-token"
            return GoogleUserInfo(
                email="Admin@Example.com",
                email_verified=True,
                name="홍길동",
                picture="https://example.com/avatar.png",
            )

    with _override_auth_dependencies(monkeypatch, auth_cfg, FakeGoogleOAuthClient()):
        client = TestClient(app, base_url="https://testserver")
        login_resp = client.get("/api/auth/google/login", follow_redirects=False)
        assert login_resp.status_code == 302
        qs = parse_qs(urlparse(login_resp.headers["location"]).query)
        state = qs["state"][0]
        code_challenge = qs["code_challenge"][0]

        callback_resp = client.get(
            "/api/auth/google/callback",
            params={"code": "auth-code-xyz", "state": state},
            follow_redirects=False,
        )
        assert callback_resp.status_code in (302, 307)
        assert callback_resp.headers["location"] == "/"

        # PKCE code_verifier -> S256(code_verifier) == code_challenge 일치 검증
        assert len(captured_calls) == 1
        verifier = captured_calls[0]["code_verifier"]
        computed_challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        assert computed_challenge == code_challenge
        assert captured_calls[0]["code"] == "auth-code-xyz"

        # 세션 쿠키 발급 및 DB 레코드 생성 확인
        set_cookies = callback_resp.headers.get_list("set-cookie")
        session_cookie_headers = [h for h in set_cookies if h.startswith("assetmanager_session=")]
        assert len(session_cookie_headers) == 1
        assert "HttpOnly" in session_cookie_headers[0]
        assert "Secure" in session_cookie_headers[0]
        assert "samesite=lax" in session_cookie_headers[0].lower()

        assert db_session.query(AuthSession).count() == 1
        me_resp = client.get("/api/auth/me")
        assert me_resp.status_code == 200
        assert me_resp.json()["authenticated"] is True
        assert me_resp.json()["email"] == "admin@example.com"
        assert me_resp.json()["role"] == "admin"


def test_google_oauth_callback_rejects_tampered_state_unverified_and_non_whitelisted(db_session, monkeypatch):
    """state 변조/누락(400), email_verified=False(403), 비화이트리스트 계정(403)을 차단하는지 검증합니다."""
    from urllib.parse import parse_qs, urlparse
    from fastapi.testclient import TestClient
    from src.backend.adapters.google_oauth import GoogleUserInfo
    from src.backend.main import app
    from src.backend.models import AuthSession

    auth_cfg = _build_prod_oauth_config(session_cookie_secure=False)
    user_to_return = GoogleUserInfo(
        email="admin@example.com",
        email_verified=False,
        name="미인증",
    )

    class ConfigurableFakeOAuthClient:
        async def exchange_code(self, **_kwargs):
            return {"access_token": "tok"}

        async def fetch_userinfo(self, **_kwargs):
            return user_to_return

    with _override_auth_dependencies(monkeypatch, auth_cfg, ConfigurableFakeOAuthClient()):
        client = TestClient(app)

        def _login_and_get_state() -> str:
            login_resp = client.get("/api/auth/google/login", follow_redirects=False)
            return parse_qs(urlparse(login_resp.headers["location"]).query)["state"][0]

        # 1. state 쿠키 없이 콜백 호출 -> 400
        resp_no_cookie = client.get(
            "/api/auth/google/callback",
            params={"code": "c1", "state": "missing-cookie-state"},
            follow_redirects=False,
        )
        assert resp_no_cookie.status_code == 400

        # 2. 로그인 후 변조된 state로 콜백 호출 -> 400
        valid_state = _login_and_get_state()
        resp_bad_state = client.get(
            "/api/auth/google/callback",
            params={"code": "c1", "state": valid_state + "-tampered"},
            follow_redirects=False,
        )
        assert resp_bad_state.status_code == 400

        # 3. email_verified=False -> 403
        state2 = _login_and_get_state()
        resp_unverified = client.get(
            "/api/auth/google/callback",
            params={"code": "c2", "state": state2},
            follow_redirects=False,
        )
        assert resp_unverified.status_code == 403

        # 4. 화이트리스트 미등록 이메일 -> 403
        user_to_return = GoogleUserInfo(
            email="outsider@example.com",
            email_verified=True,
            name="외부인",
        )
        state3 = _login_and_get_state()
        resp_outsider = client.get(
            "/api/auth/google/callback",
            params={"code": "c3", "state": state3},
            follow_redirects=False,
        )
        assert resp_outsider.status_code == 403

        assert db_session.query(AuthSession).count() == 0


def test_auth_endpoints_ip_sliding_window_rate_limit():
    """/api/auth/* 엔드포인트에 IP 기반 슬라이딩 윈도우 Rate Limiting(429)이 적용되는지 검증합니다."""
    from fastapi.testclient import TestClient
    from src.backend.main import app
    from src.backend.services.rate_limiter import SlidingWindowRateLimiter, get_auth_rate_limiter

    now = [1000.0]
    limiter = SlidingWindowRateLimiter(
        max_requests=3,
        window_seconds=60.0,
        clock=lambda: now[0],
    )
    app.dependency_overrides[get_auth_rate_limiter] = lambda: limiter

    try:
        client = TestClient(app)
        ip1_headers = {"X-Forwarded-For": "203.0.113.10"}
        ip2_headers = {"X-Forwarded-For": "203.0.113.11"}

        for _ in range(3):
            assert client.get("/api/auth/me", headers=ip1_headers).status_code == 200

        # 4번째 요청은 429 차단
        blocked = client.get("/api/auth/me", headers=ip1_headers)
        assert blocked.status_code == 429

        # 다른 IP는 독립적으로 허용
        assert client.get("/api/auth/me", headers=ip2_headers).status_code == 200

        # 윈도우 경과 후 다시 허용
        now[0] += 61.0
        assert client.get("/api/auth/me", headers=ip1_headers).status_code == 200
    finally:
        app.dependency_overrides.pop(get_auth_rate_limiter, None)






