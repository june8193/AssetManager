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
