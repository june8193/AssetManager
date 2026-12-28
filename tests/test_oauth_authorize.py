# -*- coding: utf-8 -*-
"""OAuth 2.1 인가 엔드포인트(/oauth/authorize), Google 로그인 next 복귀 및 동의 화면 통합 테스트 모듈입니다."""

import base64
import hashlib
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.services.auth_service import get_auth_settings
from src.backend.services.oauth_service import create_oauth_client


def _build_auth_config(
    *,
    public_base_url: str = "https://asset.example.com",
    dev_auth_bypass: bool = False,
) -> AuthConfig:
    """테스트용 AuthConfig 인스턴스를 생성합니다."""
    return AuthConfig(
        google_client_id="google-client-123",
        google_client_secret="google-secret-456",
        google_redirect_uri="https://asset.example.com/api/auth/google/callback",
        oauth_state_secret="super-secret-hmac-key",
        session_cookie_secure=False,
        session_ttl_days=180,
        admin_emails=["admin@example.com"],
        viewer_emails=["viewer@example.com"],
        mcp_api_key="test-mcp-key",
        public_base_url=public_base_url,
        dev_auth_bypass=dev_auth_bypass,
    )


def _make_s256_challenge(verifier: str = "test-pkce-verifier-value-with-sufficient-length-0123456789") -> str:
    """PKCE S256 code_challenge를 계산합니다."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


class _FakeGoogleOAuthClient:
    """테스트용 Google OAuth 클라이언트 대역입니다."""

    async def exchange_code(self, *, code, code_verifier, redirect_uri, client_id, client_secret):
        return {"access_token": "fake-google-token"}

    async def fetch_userinfo(self, *, access_token):
        from src.backend.adapters.google_oauth import GoogleUserInfo

        return GoogleUserInfo(
            email="admin@example.com",
            email_verified=True,
            name="관리자",
            picture=None,
        )


def test_authorize_rejects_unknown_client_and_mismatched_redirect_uri_without_redirect(
    client: TestClient,
    db_session,
):
    """등록되지 않은 client_id나 일치하지 않는 redirect_uri는 리디렉션 없이 400을 반환합니다."""
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config()
    registered, _ = create_oauth_client(
        db_session,
        client_name="Gemini App",
        redirect_uris=["https://gemini.example.com/oauth/callback"],
        is_dynamic=True,
    )
    challenge = _make_s256_challenge()

    # 1. 존재하지 않는 client_id
    resp_unknown = client.get(
        "/oauth/authorize",
        params={
            "client_id": "am_nonexistent",
            "redirect_uri": "https://gemini.example.com/oauth/callback",
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    assert resp_unknown.status_code == 400
    assert resp_unknown.json()["error"] == "invalid_client"

    # 2. 등록되지 않은 redirect_uri (부분 일치·다른 경로 포함)
    for bad_uri in (
        "https://gemini.example.com/oauth/callback/extra",
        "https://evil.example.com/oauth/callback",
        "http://gemini.example.com/oauth/callback",
    ):
        resp_bad_uri = client.get(
            "/oauth/authorize",
            params={
                "client_id": registered.client_id,
                "redirect_uri": bad_uri,
                "response_type": "code",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
            follow_redirects=False,
        )
        assert resp_bad_uri.status_code == 400
        assert resp_bad_uri.json()["error"] == "invalid_redirect_uri"
        assert "location" not in resp_bad_uri.headers


def test_authorize_validates_response_type_pkce_s256_and_resource(
    client: TestClient,
    db_session,
):
    """유효한 client_id·redirect_uri에서 response_type, PKCE S256, resource 오류 시 redirect_uri로 에러를 반환합니다."""
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config(
        public_base_url="https://asset.example.com",
    )
    registered, _ = create_oauth_client(
        db_session,
        client_name="Gemini App",
        redirect_uris=["https://gemini.example.com/oauth/callback"],
        is_dynamic=True,
    )
    challenge = _make_s256_challenge()

    # 1. response_type != code
    resp_rt = client.get(
        "/oauth/authorize",
        params={
            "client_id": registered.client_id,
            "redirect_uri": "https://gemini.example.com/oauth/callback",
            "response_type": "token",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st-1",
        },
        follow_redirects=False,
    )
    assert resp_rt.status_code == 302
    qs_rt = parse_qs(urlparse(resp_rt.headers["location"]).query)
    assert qs_rt["error"] == ["unsupported_response_type"]
    assert qs_rt["state"] == ["st-1"]

    # 2. code_challenge_method == plain (S256만 허용)
    resp_plain = client.get(
        "/oauth/authorize",
        params={
            "client_id": registered.client_id,
            "redirect_uri": "https://gemini.example.com/oauth/callback",
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "plain",
            "state": "st-2",
        },
        follow_redirects=False,
    )
    assert resp_plain.status_code == 302
    qs_plain = parse_qs(urlparse(resp_plain.headers["location"]).query)
    assert qs_plain["error"] == ["invalid_request"]
    assert qs_plain["state"] == ["st-2"]

    # 3. code_challenge 누락 또는 길이 미달
    resp_no_challenge = client.get(
        "/oauth/authorize",
        params={
            "client_id": registered.client_id,
            "redirect_uri": "https://gemini.example.com/oauth/callback",
            "response_type": "code",
            "code_challenge": "too-short",
            "code_challenge_method": "S256",
            "state": "st-3",
        },
        follow_redirects=False,
    )
    assert resp_no_challenge.status_code == 302
    qs_nc = parse_qs(urlparse(resp_no_challenge.headers["location"]).query)
    assert qs_nc["error"] == ["invalid_request"]
    assert qs_nc["state"] == ["st-3"]

    # 4. RFC 8707 resource 불일치
    resp_res = client.get(
        "/oauth/authorize",
        params={
            "client_id": registered.client_id,
            "redirect_uri": "https://gemini.example.com/oauth/callback",
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "resource": "https://other-server.example.com/mcp",
            "state": "st-4",
        },
        follow_redirects=False,
    )
    assert resp_res.status_code == 302
    qs_res = parse_qs(urlparse(resp_res.headers["location"]).query)
    assert qs_res["error"] == ["invalid_target"]
    assert qs_res["state"] == ["st-4"]


def test_authorize_unauthenticated_redirects_to_google_login_and_returns_via_next(
    client: TestClient,
    db_session,
    monkeypatch,
):
    """미로그인 사용자가 /oauth/authorize 접근 시 Google 로그인 후 원래 /oauth/authorize?...로 복귀합니다."""
    from src.backend.adapters.google_oauth import get_google_oauth_client
    from src.backend.services import auth_service

    monkeypatch.setattr(auth_service, "resolve_app_env", lambda: "production")
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config(
        public_base_url="https://asset.example.com",
    )
    app.dependency_overrides[get_google_oauth_client] = lambda: _FakeGoogleOAuthClient()

    registered, _ = create_oauth_client(
        db_session,
        client_name="Gemini App",
        redirect_uris=["https://gemini.example.com/oauth/callback"],
        is_dynamic=True,
    )
    challenge = _make_s256_challenge()
    auth_params = {
        "client_id": registered.client_id,
        "redirect_uri": "https://gemini.example.com/oauth/callback",
        "response_type": "code",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": "client-state-99",
        "resource": "https://asset.example.com/mcp",
    }

    # 1. 미로그인 상태에서 /oauth/authorize 요청 -> /api/auth/google/login?next=... 리디렉션
    auth_resp = client.get("/oauth/authorize", params=auth_params, follow_redirects=False)
    assert auth_resp.status_code == 302
    login_location = auth_resp.headers["location"]
    parsed_login = urlparse(login_location)
    assert parsed_login.path == "/api/auth/google/login"
    next_values = parse_qs(parsed_login.query).get("next", [])
    assert len(next_values) == 1
    assert next_values[0].startswith("/oauth/authorize?")

    # 2. /api/auth/google/login?next=... 호출 -> Google 인가 URL 리디렉션
    google_login_resp = client.get(login_location, follow_redirects=False)
    assert google_login_resp.status_code == 302
    google_qs = parse_qs(urlparse(google_login_resp.headers["location"]).query)
    google_state = google_qs["state"][0]

    # 3. /api/auth/google/callback -> 세션 발급 후 원래 /oauth/authorize?... 로 복귀
    cb_resp = client.get(
        "/api/auth/google/callback",
        params={"code": "google-code-123", "state": google_state},
        follow_redirects=False,
    )
    assert cb_resp.status_code == 302
    returned_location = cb_resp.headers["location"]
    assert returned_location == next_values[0]

    # 4. 복귀한 /oauth/authorize?... 요청 시 로그인된 상태로 권한 동의 화면(200 HTML) 표시
    consent_resp = client.get(returned_location, follow_redirects=False)
    assert consent_resp.status_code == 200
    assert "text/html" in consent_resp.headers["content-type"]
    assert "Gemini App" in consent_resp.text


def test_google_login_blocks_open_redirect_in_next_param(
    client: TestClient,
    monkeypatch,
):
    """Google 로그인 next 파라미터의 외부 URL·프로토콜 상대 URL·비허용 경로는 차단되고 '/'로 폴백합니다."""
    from src.backend.adapters.google_oauth import get_google_oauth_client
    from src.backend.services import auth_service

    monkeypatch.setattr(auth_service, "resolve_app_env", lambda: "production")
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config()
    app.dependency_overrides[get_google_oauth_client] = lambda: _FakeGoogleOAuthClient()

    for unsafe_next in (
        "https://evil.example.com/steal",
        "//evil.example.com/steal",
        "/\\evil.example.com",
        "javascript:alert(1)",
        "/api/system/settings",
    ):
        login_resp = client.get(
            "/api/auth/google/login",
            params={"next": unsafe_next},
            follow_redirects=False,
        )
        assert login_resp.status_code == 302
        google_state = parse_qs(urlparse(login_resp.headers["location"]).query)["state"][0]

        cb_resp = client.get(
            "/api/auth/google/callback",
            params={"code": "google-code", "state": google_state},
            follow_redirects=False,
        )
        assert cb_resp.status_code == 302
        assert cb_resp.headers["location"] == "/"


def _request_authorize_consent(
    client: TestClient,
    db_session,
    *,
    client_name: str,
):
    """사전 등록 OAuth 클라이언트를 만들고 /oauth/authorize 동의 화면 응답을 반환합니다."""
    redirect_uri = "http://localhost:8080/callback"
    registered, _ = create_oauth_client(
        db_session,
        client_name=client_name,
        redirect_uris=[redirect_uri],
        is_dynamic=False,
    )
    return client.get(
        "/oauth/authorize",
        params={
            "client_id": registered.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "code_challenge": _make_s256_challenge(),
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )


def test_authorize_works_with_dev_auth_bypass(
    client: TestClient,
    db_session,
    monkeypatch,
):
    """DEV_AUTH_BYPASS=True 개발 환경에서는 Google 로그인 없이 즉시 권한 동의 화면을 제공합니다."""
    from src.backend.services import auth_service

    monkeypatch.setattr(auth_service, "resolve_app_env", lambda: "development")
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config(dev_auth_bypass=True)

    resp = _request_authorize_consent(
        client,
        db_session,
        client_name="Local Dev Client",
    )
    assert resp.status_code == 200
    assert "Local Dev Client" in resp.text
    assert "dev@local.test" in resp.text


@pytest.mark.parametrize(
    ("role_email", "expected_text", "unexpected_text"),
    [
        ("admin@example.com", "전체(25종)", "22종"),
        ("viewer@example.com", "조회 도구(21종)", "18종"),
    ],
)
def test_authorize_consent_screen_displays_current_mcp_tool_counts(
    client: TestClient,
    db_session,
    monkeypatch,
    role_email: str,
    expected_text: str,
    unexpected_text: str,
):
    """동의 화면 HTML은 역할별 최신 MCP 도구 수(admin 25종, viewer 21종)를 안내합니다."""
    from src.backend.services import auth_service
    from src.backend.services.auth_service import create_auth_session

    monkeypatch.setattr(auth_service, "resolve_app_env", lambda: "production")
    auth_cfg = _build_auth_config(public_base_url="https://asset.example.com")
    app.dependency_overrides[get_auth_settings] = lambda: auth_cfg

    raw_session_token, _ = create_auth_session(
        db=db_session,
        email=role_email,
        name="Tester",
        picture=None,
    )
    client.cookies.set(auth_cfg.session_cookie_name, raw_session_token)

    resp = _request_authorize_consent(
        client,
        db_session,
        client_name="Count Check Client",
    )
    assert resp.status_code == 200
    assert expected_text in resp.text
    assert unexpected_text not in resp.text


def _extract_csrf_token(html_text: str) -> str:
    """동의 화면 HTML에서 hidden input csrf_token 값을 추출합니다."""
    import re

    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html_text)
    assert match is not None, "HTML 응답에서 csrf_token input을 찾을 수 없습니다."
    return match.group(1)


def test_authorize_consent_screen_csrf_and_approve_issues_code(
    client: TestClient,
    db_session,
    monkeypatch,
):
    """화이트리스트(viewer 포함) 사용자가 동의 화면에서 승인 시 CSRF 검증 후 5분 만료 SHA-256 해시 코드를 발급합니다."""
    import datetime
    import hashlib
    from src.backend.models import OAuthAuthorizationCode
    from src.backend.services import auth_service
    from src.backend.services.auth_service import create_auth_session

    monkeypatch.setattr(auth_service, "resolve_app_env", lambda: "production")
    auth_cfg = _build_auth_config(public_base_url="https://asset.example.com")
    app.dependency_overrides[get_auth_settings] = lambda: auth_cfg

    raw_session_token, _ = create_auth_session(
        db=db_session,
        email="viewer@example.com",
        name="뷰어",
        picture=None,
    )
    client.cookies.set(auth_cfg.session_cookie_name, raw_session_token)

    registered, _ = create_oauth_client(
        db_session,
        client_name="Claude Desktop",
        redirect_uris=["https://claude.example.com/oauth/cb"],
        is_dynamic=False,
    )
    challenge = _make_s256_challenge()
    query_params = {
        "client_id": registered.client_id,
        "redirect_uri": "https://claude.example.com/oauth/cb",
        "response_type": "code",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": "state-approve-1",
        "resource": "https://asset.example.com/mcp",
        "scope": "mcp",
    }

    get_resp = client.get("/oauth/authorize", params=query_params, follow_redirects=False)
    assert get_resp.status_code == 200
    assert "Claude Desktop" in get_resp.text
    assert "claude.example.com" in get_resp.text
    assert "viewer@example.com" in get_resp.text
    assert "mcp" in get_resp.text
    csrf_token = _extract_csrf_token(get_resp.text)

    # 1. CSRF 토큰 불일치 시 403 차단
    bad_post = client.post(
        "/oauth/authorize",
        data={**query_params, "csrf_token": "tampered-csrf-token", "decision": "approve"},
        follow_redirects=False,
    )
    assert bad_post.status_code == 403
    assert db_session.query(OAuthAuthorizationCode).count() == 0

    # 2. 정상 CSRF 토큰 + 승인 시 1회용 Authorization Code 발급 및 리디렉션
    approve_post = client.post(
        "/oauth/authorize",
        data={**query_params, "csrf_token": csrf_token, "decision": "approve"},
        follow_redirects=False,
    )
    assert approve_post.status_code == 302
    parsed_loc = urlparse(approve_post.headers["location"])
    assert f"{parsed_loc.scheme}://{parsed_loc.netloc}{parsed_loc.path}" == "https://claude.example.com/oauth/cb"
    qs = parse_qs(parsed_loc.query)
    assert qs["state"] == ["state-approve-1"]
    raw_code = qs["code"][0]
    assert len(raw_code) >= 24

    code_rows = db_session.query(OAuthAuthorizationCode).all()
    assert len(code_rows) == 1
    code_row = code_rows[0]
    assert code_row.code_hash == hashlib.sha256(raw_code.encode("utf-8")).hexdigest()
    assert code_row.code_hash != raw_code
    assert code_row.client_id == registered.client_id
    assert code_row.user_email == "viewer@example.com"
    assert code_row.redirect_uri == "https://claude.example.com/oauth/cb"
    assert code_row.code_challenge == challenge
    assert code_row.code_challenge_method == "S256"
    assert code_row.resource == "https://asset.example.com/mcp"
    assert code_row.used_at is None
    assert (code_row.expires_at - code_row.created_at) == datetime.timedelta(minutes=5)


def test_authorize_consent_deny_redirects_with_access_denied(
    client: TestClient,
    db_session,
    monkeypatch,
):
    """권한 동의 화면에서 거절 시 error=access_denied로 리디렉션하고 인가 코드를 발급하지 않습니다."""
    from src.backend.models import OAuthAuthorizationCode
    from src.backend.services import auth_service
    from src.backend.services.auth_service import create_auth_session

    monkeypatch.setattr(auth_service, "resolve_app_env", lambda: "production")
    auth_cfg = _build_auth_config(public_base_url="https://asset.example.com")
    app.dependency_overrides[get_auth_settings] = lambda: auth_cfg

    raw_session_token, _ = create_auth_session(
        db=db_session,
        email="admin@example.com",
        name="관리자",
        picture=None,
    )
    client.cookies.set(auth_cfg.session_cookie_name, raw_session_token)

    registered, _ = create_oauth_client(
        db_session,
        client_name="Gemini App",
        redirect_uris=["https://gemini.example.com/oauth/cb"],
        is_dynamic=True,
    )
    query_params = {
        "client_id": registered.client_id,
        "redirect_uri": "https://gemini.example.com/oauth/cb",
        "response_type": "code",
        "code_challenge": _make_s256_challenge(),
        "code_challenge_method": "S256",
        "state": "state-deny-1",
    }
    get_resp = client.get("/oauth/authorize", params=query_params, follow_redirects=False)
    assert get_resp.status_code == 200
    csrf_token = _extract_csrf_token(get_resp.text)

    deny_post = client.post(
        "/oauth/authorize",
        data={**query_params, "csrf_token": csrf_token, "decision": "deny"},
        follow_redirects=False,
    )
    assert deny_post.status_code == 302
    qs = parse_qs(urlparse(deny_post.headers["location"]).query)
    assert qs["error"] == ["access_denied"]
    assert qs["state"] == ["state-deny-1"]
    assert db_session.query(OAuthAuthorizationCode).count() == 0


def test_authorize_ip_rate_limit(client: TestClient, db_session):
    """GET/POST /oauth/authorize에 IP 기반 슬라이딩 윈도우 rate-limit이 적용됩니다."""
    from src.backend.services.rate_limiter import SlidingWindowRateLimiter, get_oauth_rate_limiter

    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)
    app.dependency_overrides[get_oauth_rate_limiter] = lambda: limiter
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config()

    registered, _ = create_oauth_client(
        db_session,
        client_name="Rate Limit Client",
        redirect_uris=["https://client.example.com/cb"],
        is_dynamic=True,
    )
    params = {
        "client_id": registered.client_id,
        "redirect_uri": "https://client.example.com/cb",
        "response_type": "code",
        "code_challenge": _make_s256_challenge(),
        "code_challenge_method": "S256",
    }

    assert client.get("/oauth/authorize", params=params, headers={"X-Forwarded-For": "198.51.100.1"}).status_code == 200
    assert client.get("/oauth/authorize", params=params, headers={"X-Forwarded-For": "198.51.100.1"}).status_code == 200
    assert client.get("/oauth/authorize", params=params, headers={"X-Forwarded-For": "198.51.100.1"}).status_code == 429

    # 다른 IP는 허용됨
    assert client.get("/oauth/authorize", params=params, headers={"X-Forwarded-For": "198.51.100.2"}).status_code == 200
