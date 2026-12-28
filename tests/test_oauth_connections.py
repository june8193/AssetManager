# -*- coding: utf-8 -*-
"""OAuth 연결 관리 API(/api/oauth/connections, /api/admin/oauth-connections) 및 연쇄 폐기 통합 테스트 모듈입니다."""

import base64
import hashlib

from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.models import OAuthConnection, OAuthToken
from src.backend.services.auth_service import create_auth_session, get_auth_settings
from src.backend.services.oauth_service import (
    AuthorizeRequestParams,
    OAuthClientCredentials,
    create_oauth_client,
    exchange_authorization_code,
    issue_authorization_code,
    validate_authorize_request,
)


def _build_auth_config(
    *,
    admin_emails: list[str] | None = None,
    viewer_emails: list[str] | None = None,
    mcp_api_key: str = "test-mcp-bearer-key",
) -> AuthConfig:
    """테스트용 AuthConfig 인스턴스를 생성합니다."""
    return AuthConfig(
        google_client_id="google-client-123",
        google_client_secret="google-secret-456",
        google_redirect_uri="https://asset.example.com/api/auth/google/callback",
        oauth_state_secret="super-secret-hmac-key",
        session_cookie_secure=False,
        session_ttl_days=180,
        admin_emails=["admin@example.com"] if admin_emails is None else admin_emails,
        viewer_emails=["viewer@example.com"] if viewer_emails is None else viewer_emails,
        mcp_api_key=mcp_api_key,
        public_base_url="https://asset.example.com",
    )


def _make_s256_challenge(verifier: str) -> str:
    """PKCE S256 code_challenge를 계산합니다."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _create_user_oauth_connection(
    db_session,
    *,
    auth_config: AuthConfig,
    client_name: str,
    user_email: str,
) -> tuple[int, str]:
    """OAuth 클라이언트 및 인가 교환을 통해 사용자 OAuth 연결과 Access Token을 생성합니다."""
    client_row, _ = create_oauth_client(
        db_session,
        client_name=client_name,
        redirect_uris=["https://claude.ai/api/mcp/auth_callback"],
        is_dynamic=True,
        token_endpoint_auth_method="none",
    )
    verifier = f"verifier-{len(user_email)}-12345678901234567890123456789012345"
    validated = validate_authorize_request(
        db_session,
        params=AuthorizeRequestParams(
            client_id=client_row.client_id,
            redirect_uri="https://claude.ai/api/mcp/auth_callback",
            response_type="code",
            code_challenge=_make_s256_challenge(verifier),
            code_challenge_method="S256",
            scope="mcp",
        ),
        public_base_url="https://asset.example.com",
    )
    code = issue_authorization_code(db_session, validated=validated, user_email=user_email)
    token_payload = exchange_authorization_code(
        db_session,
        auth_config=auth_config,
        credentials=OAuthClientCredentials(client_id=client_row.client_id),
        code=code,
        redirect_uri="https://claude.ai/api/mcp/auth_callback",
        code_verifier=verifier,
        public_base_url="https://asset.example.com",
    )
    conn = (
        db_session.query(OAuthConnection)
        .filter(
            OAuthConnection.client_id == client_row.client_id,
            OAuthConnection.user_email == user_email,
        )
        .first()
    )
    assert conn is not None
    return conn.id, str(token_payload["access_token"])


def test_user_oauth_connections_list_and_revoke_own_only(
    client: TestClient,
    db_session,
    monkeypatch,
):
    """Admin/Viewer 로그인 사용자가 본인 OAuth 연결만 조회·해제하고 타 사용자 연결은 접근할 수 없습니다."""
    monkeypatch.setenv("APP_ENV", "production")
    cfg = _build_auth_config()
    app.dependency_overrides[get_auth_settings] = lambda: cfg

    # 미인증 호출은 401 차단
    unauth_resp = client.get("/api/oauth/connections")
    assert unauth_resp.status_code == 401

    admin_token, _ = create_auth_session(db_session, "admin@example.com", "Admin", None)
    viewer_token, _ = create_auth_session(db_session, "viewer@example.com", "Viewer", None)

    admin_conn_id, _ = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="Admin Gemini App",
        user_email="admin@example.com",
    )
    viewer_conn_id, viewer_access_token = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="Viewer Claude App",
        user_email="viewer@example.com",
    )

    # Viewer 본인 목록 조회 -> 본인 연결만 보임
    viewer_list_resp = client.get(
        "/api/oauth/connections",
        cookies={cfg.session_cookie_name: viewer_token},
    )
    assert viewer_list_resp.status_code == 200
    viewer_items = viewer_list_resp.json()
    assert len(viewer_items) == 1
    assert viewer_items[0]["id"] == viewer_conn_id
    assert viewer_items[0]["client_name"] == "Viewer Claude App"
    assert viewer_items[0]["is_revoked"] is False
    assert viewer_items[0]["revoked_at"] is None
    assert viewer_items[0]["created_at"] is not None
    assert viewer_items[0]["last_used_at"] is not None

    # Viewer가 Admin 연결 해제 시도 -> 404 (타 사용자 연결 접근 불가)
    cross_del_resp = client.delete(
        f"/api/oauth/connections/{admin_conn_id}",
        cookies={cfg.session_cookie_name: viewer_token},
    )
    assert cross_del_resp.status_code == 404

    # Viewer가 본인 연결 해제 -> 200 및 즉시 폐기
    own_del_resp = client.delete(
        f"/api/oauth/connections/{viewer_conn_id}",
        cookies={cfg.session_cookie_name: viewer_token},
    )
    assert own_del_resp.status_code == 200
    assert own_del_resp.json()["status"] == "revoked"
    assert own_del_resp.json()["id"] == viewer_conn_id

    # 해제 후 목록에서 revoked 상태 확인
    viewer_list_after = client.get(
        "/api/oauth/connections",
        cookies={cfg.session_cookie_name: viewer_token},
    )
    assert viewer_list_after.status_code == 200
    assert viewer_list_after.json()[0]["is_revoked"] is True
    assert viewer_list_after.json()[0]["revoked_at"] is not None

    # 해제된 연결의 Access Token으로 /mcp 호출 시 401 차단
    mcp_resp = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {viewer_access_token}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp_resp.status_code == 401

    # Admin 본인 목록에는 Admin 연결만 보이고 폐기되지 않음
    admin_list_resp = client.get(
        "/api/oauth/connections",
        cookies={cfg.session_cookie_name: admin_token},
    )
    assert admin_list_resp.status_code == 200
    admin_items = admin_list_resp.json()
    assert len(admin_items) == 1
    assert admin_items[0]["id"] == admin_conn_id
    assert admin_items[0]["is_revoked"] is False


def test_admin_oauth_connections_list_and_force_revoke(
    client: TestClient,
    db_session,
    monkeypatch,
):
    """Admin은 전체 사용자의 OAuth 연결 목록을 조회·강제 해제할 수 있으며 Viewer 등은 거부됩니다."""
    monkeypatch.setenv("APP_ENV", "production")
    cfg = _build_auth_config()
    app.dependency_overrides[get_auth_settings] = lambda: cfg

    admin_token, _ = create_auth_session(db_session, "admin@example.com", "Admin", None)
    viewer_token, _ = create_auth_session(db_session, "viewer@example.com", "Viewer", None)

    admin_conn_id, _ = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="Admin App",
        user_email="admin@example.com",
    )
    viewer_conn_id, viewer_access_token = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="Viewer App",
        user_email="viewer@example.com",
    )

    # 미인증 401, Viewer 403
    assert client.get("/api/admin/oauth-connections").status_code == 401
    assert (
        client.get(
            "/api/admin/oauth-connections",
            cookies={cfg.session_cookie_name: viewer_token},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/admin/oauth-connections/{viewer_conn_id}",
            cookies={cfg.session_cookie_name: viewer_token},
        ).status_code
        == 403
    )

    # Admin 전체 조회
    list_resp = client.get(
        "/api/admin/oauth-connections",
        cookies={cfg.session_cookie_name: admin_token},
    )
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 2
    assert {item["id"] for item in items} == {admin_conn_id, viewer_conn_id}
    assert {item["user_email"] for item in items} == {"admin@example.com", "viewer@example.com"}

    # Admin이 Viewer 연결 강제 해제
    del_resp = client.delete(
        f"/api/admin/oauth-connections/{viewer_conn_id}",
        cookies={cfg.session_cookie_name: admin_token},
    )
    assert del_resp.status_code == 200
    assert del_resp.json() == {"status": "revoked", "id": viewer_conn_id}

    # 없는 ID 삭제 시 404
    missing_resp = client.delete(
        "/api/admin/oauth-connections/999999",
        cookies={cfg.session_cookie_name: admin_token},
    )
    assert missing_resp.status_code == 404

    # 강제 해제된 Viewer 토큰으로 /mcp 호출 시 401 차단
    mcp_resp = client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {viewer_access_token}"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert mcp_resp.status_code == 401


def test_whitelist_removal_cascades_revoke_oauth_connections(
    client: TestClient,
    db_session,
    tmp_path,
    monkeypatch,
):
    """화이트리스트에서 이메일 제거 시 기존 웹 세션과 활성 OAuth 연결도 연쇄적으로 즉시 폐기됩니다."""
    from src.backend.config import get_settings
    from src.backend.models import AuthSession

    settings_file = tmp_path / "settings.toml"
    settings_file.write_text(
        """
base_url = "https://api.kiwoom.com"
ws_url = "wss://api.kiwoom.com/ws"

[database]
url = "sqlite:///./src/assets.db"

[[accounts]]
broker = "키움증권"
account = "5526-9093"
app_key = "SAMPLE_APP_KEY"
secret_key = "SAMPLE_SECRET_KEY"

[backup]
interval_hours = 24
path = "./backups"
max_files = 7

[telegram]
bot_token = "123456:SAMPLE"
allowed_user_ids = [123456789]
enabled = false
storage_dir = "./storage"

[naver]
client_id = "SAMPLE_NAVER_ID"
client_secret = "SAMPLE_NAVER_SECRET"

[auth]
google_client_id = "google-client-123"
google_client_secret = "google-secret-456"
google_redirect_uri = "https://asset.example.com/api/auth/google/callback"
oauth_state_secret = "super-secret-hmac-key"
admin_emails = ["admin@example.com", "co-admin@example.com"]
viewer_emails = ["viewer@example.com"]
mcp_api_key = "test-mcp-bearer-key"
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("SETTINGS_PATH", str(settings_file))
    get_settings(str(settings_file), reload=True)
    monkeypatch.setenv("APP_ENV", "production")

    cfg = _build_auth_config(
        admin_emails=["admin@example.com", "co-admin@example.com"],
        viewer_emails=["viewer@example.com"],
    )
    app.dependency_overrides[get_auth_settings] = lambda: cfg

    admin_token, _ = create_auth_session(db_session, "admin@example.com", "Admin", None)
    _, viewer_session = create_auth_session(db_session, "viewer@example.com", "Viewer", None)
    _, coadmin_session = create_auth_session(db_session, "co-admin@example.com", "CoAdmin", None)

    viewer_conn_id, _ = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="Viewer App",
        user_email="viewer@example.com",
    )
    coadmin_conn_id, _ = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="CoAdmin App",
        user_email="co-admin@example.com",
    )
    admin_conn_id, _ = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="Admin App",
        user_email="admin@example.com",
    )

    # 1) auth-whitelist 엔드포인트로 viewer@example.com 제거, co-admin은 viewer로 강등(유지)
    resp = client.put(
        "/api/v1/system/settings/auth-whitelist",
        cookies={cfg.session_cookie_name: admin_token},
        json={
            "admin_emails": ["admin@example.com"],
            "viewer_emails": ["co-admin@example.com"],
        },
    )
    assert resp.status_code == 200

    db_session.expire_all()
    assert db_session.get(AuthSession, viewer_session.id).revoked_at is not None
    assert db_session.get(OAuthConnection, viewer_conn_id).revoked_at is not None
    viewer_tokens = db_session.query(OAuthToken).filter(OAuthToken.connection_id == viewer_conn_id).all()
    assert all(tok.revoked_at is not None for tok in viewer_tokens)

    # co-admin(역할만 이동)과 admin은 폐기되지 않음
    assert db_session.get(AuthSession, coadmin_session.id).revoked_at is None
    assert db_session.get(OAuthConnection, coadmin_conn_id).revoked_at is None
    assert db_session.get(OAuthConnection, admin_conn_id).revoked_at is None

    # 2) raw 모드 PUT /api/v1/system/settings로 co-admin@example.com 제거 -> 연쇄 폐기
    raw_toml = settings_file.read_text(encoding="utf-8").replace(
        'viewer_emails = ["co-admin@example.com"]',
        'viewer_emails = []',
    )
    raw_resp = client.put(
        "/api/v1/system/settings",
        cookies={cfg.session_cookie_name: admin_token},
        json={"mode": "raw", "raw_toml": raw_toml},
    )
    assert raw_resp.status_code == 200

    db_session.expire_all()
    assert db_session.get(AuthSession, coadmin_session.id).revoked_at is not None
    assert db_session.get(OAuthConnection, coadmin_conn_id).revoked_at is not None
    assert db_session.get(OAuthConnection, admin_conn_id).revoked_at is None


def test_revoke_credentials_for_emails_is_atomic(db_session, monkeypatch):
    """이메일 기준 연쇄 자격 폐기가 단일 트랜잭션으로 동작하며 중간 실패 시 세션 폐기도 롤백됩니다."""
    import datetime
    import pytest
    from src.backend.models import AuthSession
    from src.backend.services import oauth_service
    from src.backend.services.auth_service import revoke_credentials_for_emails

    cfg = _build_auth_config()
    now = datetime.datetime(2026, 12, 28, 12, 0, 0)

    _, target_session = create_auth_session(db_session, "viewer@example.com", "Viewer", None, now=now)
    _, keep_session = create_auth_session(db_session, "admin@example.com", "Admin", None, now=now)
    target_conn_id, _ = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="Viewer Target App",
        user_email="viewer@example.com",
    )
    keep_conn_id, _ = _create_user_oauth_connection(
        db_session,
        auth_config=cfg,
        client_name="Admin Keep App",
        user_email="admin@example.com",
    )

    # 1. OAuth 폐기 중 오류 발생 시 웹 세션 폐기도 함께 롤백되어야 함
    def _boom(*args, **kwargs):
        raise RuntimeError("simulated oauth revocation failure")

    monkeypatch.setattr(oauth_service, "revoke_oauth_connection", _boom)
    with pytest.raises(RuntimeError, match="simulated oauth revocation failure"):
        revoke_credentials_for_emails(db_session, ["  VIEWER@Example.COM "], now=now)

    db_session.expire_all()
    assert db_session.get(AuthSession, target_session.id).revoked_at is None
    assert db_session.get(OAuthConnection, target_conn_id).revoked_at is None
    target_tokens_before = db_session.query(OAuthToken).filter(OAuthToken.connection_id == target_conn_id).all()
    assert all(tok.revoked_at is None for tok in target_tokens_before)

    # 2. 정상 실행 시 대상 세션·연결·토큰만 원자적으로 폐기되고 반환값으로 집계됨
    monkeypatch.undo()
    summary = revoke_credentials_for_emails(db_session, ["  VIEWER@Example.COM "], now=now)
    assert summary.sessions == 1
    assert summary.oauth_connections == 1

    db_session.expire_all()
    assert db_session.get(AuthSession, target_session.id).revoked_at == now
    assert db_session.get(OAuthConnection, target_conn_id).revoked_at == now
    target_tokens_after = db_session.query(OAuthToken).filter(OAuthToken.connection_id == target_conn_id).all()
    assert all(tok.revoked_at == now for tok in target_tokens_after)

    # 비대상 계정 자격은 그대로 유지됨
    assert db_session.get(AuthSession, keep_session.id).revoked_at is None
    assert db_session.get(OAuthConnection, keep_conn_id).revoked_at is None

    # 3. 빈 목록 또는 이미 폐기된 이메일 재호출 시 0건 반환
    assert revoke_credentials_for_emails(db_session, ["   "], now=now).sessions == 0
    assert revoke_credentials_for_emails(db_session, ["viewer@example.com"], now=now).sessions == 0
    assert revoke_credentials_for_emails(db_session, ["viewer@example.com"], now=now).oauth_connections == 0
