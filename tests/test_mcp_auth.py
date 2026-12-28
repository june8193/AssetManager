# -*- coding: utf-8 -*-
"""REST /api/* 레거시 X-API-Key 헤더 제거 및 세션 쿠키 전용 인증 격리 검증 테스트 모듈입니다."""

from contextlib import contextmanager

from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.services.auth_service import get_auth_settings


def _build_prod_mcp_config(*, mcp_api_key: str = "mcp-secret-key-12345") -> AuthConfig:
    """테스트용 운영 AuthConfig를 생성합니다."""
    return AuthConfig(
        google_client_id="google-client-123",
        google_client_secret="google-secret-456",
        google_redirect_uri="https://asset.example.com/api/auth/google/callback",
        oauth_state_secret="super-secret-hmac-key",
        session_cookie_secure=False,
        session_ttl_days=180,
        admin_emails=["admin@example.com"],
        viewer_emails=["viewer@example.com"],
        mcp_api_key=mcp_api_key,
    )


@contextmanager
def _with_auth_env(monkeypatch, *, app_env: str, auth_config: AuthConfig):
    """테스트용 APP_ENV 및 AuthConfig 의존성 오버라이드를 적용합니다."""
    monkeypatch.setenv("APP_ENV", app_env)
    app.dependency_overrides[get_auth_settings] = lambda: auth_config
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def test_rest_api_rejects_legacy_x_api_key_header(monkeypatch):
    """REST /api/* 엔드포인트는 유효한 mcp_api_key가 X-API-Key로 전달되어도 401을 반환합니다."""
    auth_cfg = _build_prod_mcp_config(mcp_api_key="mcp-secret-key-12345")
    headers = {"X-API-Key": "mcp-secret-key-12345"}

    with _with_auth_env(monkeypatch, app_env="production", auth_config=auth_cfg) as client:
        for method, path in [
            ("GET", "/api/db/users"),
            ("GET", "/api/v1/system/db/tables"),
            ("GET", "/api/v1/system/logs/content"),
            ("POST", "/api/dashboard/refresh"),
            ("POST", "/api/v1/system/db/query"),
        ]:
            resp = client.request(method, path, headers=headers)
            assert resp.status_code == 401, f"{method} {path} -> {resp.status_code} (expected 401)"


def test_authenticate_bearer_token_prefers_static_key_and_falls_back_to_oauth(db_session):
    """통합 Bearer 인증이 정적 API 키 우선 검증 시 DB를 열지 않고, 그 외에만 OAuth 토큰을 조회·종료합니다."""
    import base64
    import hashlib
    from src.backend.services.auth_service import authenticate_bearer_token
    from src.backend.services.oauth_service import (
        AuthorizeRequestParams,
        OAuthClientCredentials,
        create_oauth_client,
        exchange_authorization_code,
        issue_authorization_code,
        validate_authorize_request,
    )

    auth_cfg = _build_prod_mcp_config(mcp_api_key="static-mcp-key-xyz")
    opened_sessions = 0
    closed_sessions = 0

    class _TrackedSession:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def close(self):
            nonlocal closed_sessions
            closed_sessions += 1

    def tracked_session_factory():
        nonlocal opened_sessions
        opened_sessions += 1
        return _TrackedSession(db_session)

    # 1. 누락·형식 오류·빈 Bearer 토큰은 DB 세션을 열지 않고 None 반환
    for bad_header in (None, "", "Basic abc", "Bearer   "):
        assert (
            authenticate_bearer_token(
                bad_header,
                auth_config=auth_cfg,
                session_factory=tracked_session_factory,
            )
            is None
        )
    assert opened_sessions == 0

    # 2. 정적 API 키 일치는 DB 세션을 열지 않고 mcp 컨텍스트 반환
    static_ctx = authenticate_bearer_token(
        "Bearer static-mcp-key-xyz",
        auth_config=auth_cfg,
        session_factory=tracked_session_factory,
    )
    assert static_ctx is not None
    assert static_ctx.authenticated is True
    assert static_ctx.role == "mcp"
    assert static_ctx.auth_method == "mcp_api_key"
    assert opened_sessions == 0

    # 3. 유효한 OAuth Access Token은 DB 세션을 1회 열고 닫으며 동적 역할(viewer) 반환
    client_row, _ = create_oauth_client(
        db_session,
        client_name="Unified Bearer App",
        redirect_uris=["https://claude.ai/api/mcp/auth_callback"],
        is_dynamic=True,
        token_endpoint_auth_method="none",
    )
    verifier = "unified-bearer-verifier-123456789012345678901234567890"
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    validated = validate_authorize_request(
        db_session,
        params=AuthorizeRequestParams(
            client_id=client_row.client_id,
            redirect_uri="https://claude.ai/api/mcp/auth_callback",
            response_type="code",
            code_challenge=challenge,
            code_challenge_method="S256",
            scope="mcp",
        ),
        public_base_url="https://asset.example.com",
    )
    code = issue_authorization_code(db_session, validated=validated, user_email="viewer@example.com")
    token_payload = exchange_authorization_code(
        db_session,
        auth_config=auth_cfg,
        credentials=OAuthClientCredentials(client_id=client_row.client_id),
        code=code,
        redirect_uri="https://claude.ai/api/mcp/auth_callback",
        code_verifier=verifier,
        public_base_url="https://asset.example.com",
    )

    oauth_ctx = authenticate_bearer_token(
        f"bearer {token_payload['access_token']}",
        auth_config=auth_cfg,
        session_factory=tracked_session_factory,
    )
    assert oauth_ctx is not None
    assert oauth_ctx.authenticated is True
    assert oauth_ctx.email == "viewer@example.com"
    assert oauth_ctx.role == "viewer"
    assert oauth_ctx.auth_method == "oauth_bearer"
    assert opened_sessions == 1
    assert closed_sessions == 1

    # 4. 알 수 없는 토큰도 DB 세션을 정상 종료하고 None 반환
    assert (
        authenticate_bearer_token(
            "Bearer unknown-token",
            auth_config=auth_cfg,
            session_factory=tracked_session_factory,
        )
        is None
    )
    assert opened_sessions == 2
    assert closed_sessions == 2
