# -*- coding: utf-8 -*-
"""OAuth 2.1 토큰 교환·Rotation·폐기, /mcp 병행 인증·역할 상속 및 REST API 격리 통합 테스트 모듈입니다."""

import base64
import datetime
import hashlib
import json

from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.market import get_market_provider
from src.backend.models import OAuthAuthorizationCode, OAuthConnection, OAuthToken, utc_now_naive
from src.backend.services import system_inspection_service
from src.backend.services.auth_service import get_auth_settings
from src.backend.services.rate_limiter import SlidingWindowRateLimiter, get_oauth_rate_limiter
from src.backend.services.oauth_service import (
    AuthorizeRequestParams,
    create_oauth_client,
    issue_authorization_code,
    validate_authorize_request,
)


def _build_auth_config(
    *,
    admin_emails: list[str] | None = None,
    viewer_emails: list[str] | None = None,
    mcp_api_key: str = "test-mcp-bearer-key",
    public_base_url: str = "https://asset.example.com",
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
        public_base_url=public_base_url,
    )


def _sha256_hex(raw: str) -> str:
    """문자열 원문의 SHA-256 16진수 해시를 계산합니다."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _post_auth_code_token(
    client: TestClient,
    *,
    code: str,
    redirect_uri: str,
    client_id: str,
    code_verifier: str,
    client_secret: str | None = None,
):
    """POST /oauth/token (authorization_code) 요청을 전송합니다."""
    form_data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "code_verifier": code_verifier,
    }
    if client_secret is not None:
        form_data["client_secret"] = client_secret
    return client.post("/oauth/token", data=form_data)


def _make_s256_challenge(verifier: str) -> str:
    """PKCE S256 code_challenge를 계산합니다."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _issue_code_for_user(
    db_session,
    *,
    client_id: str,
    redirect_uri: str,
    verifier: str,
    user_email: str = "admin@example.com",
    resource: str | None = "https://asset.example.com/mcp",
) -> str:
    """테스트용 1회용 OAuth Authorization Code를 발급합니다."""
    validated = validate_authorize_request(
        db_session,
        params=AuthorizeRequestParams(
            client_id=client_id,
            redirect_uri=redirect_uri,
            response_type="code",
            code_challenge=_make_s256_challenge(verifier),
            code_challenge_method="S256",
            state="state-xyz",
            resource=resource,
            scope="mcp",
        ),
        public_base_url="https://asset.example.com",
    )
    return issue_authorization_code(db_session, validated=validated, user_email=user_email)


def test_token_authorization_code_exchange_public_and_confidential_clients(
    client: TestClient,
    db_session,
):
    """authorization_code grant가 PKCE·redirect_uri·client_secret·1회용·만료를 검증하고 해시만 저장합니다."""
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config()
    try:
        redirect_uri = "https://gemini.example.com/oauth/callback"
        verifier = "pkce-verifier-0123456789abcdefghijklmnopqrstuvwxyz"

        # 1. Public 클라이언트 (token_endpoint_auth_method="none") 정상 교환
        public_client, _ = create_oauth_client(
            db_session,
            client_name="Gemini Public",
            redirect_uris=[redirect_uri],
            is_dynamic=True,
            token_endpoint_auth_method="none",
        )
        code = _issue_code_for_user(
            db_session,
            client_id=public_client.client_id,
            redirect_uri=redirect_uri,
            verifier=verifier,
        )
        token_resp = _post_auth_code_token(
            client,
            code=code,
            redirect_uri=redirect_uri,
            client_id=public_client.client_id,
            code_verifier=verifier,
        )
        assert token_resp.status_code == 200, token_resp.text
        assert token_resp.headers.get("cache-control") == "no-store"
        body = token_resp.json()
        assert body["token_type"] == "Bearer"
        assert body["expires_in"] == 3600
        assert body["scope"] == "mcp"
        assert body["access_token"]
        assert body["refresh_token"]

        # DB에는 토큰 원문이 아닌 SHA-256 해시만 저장되어야 함
        stored_tokens = db_session.query(OAuthToken).all()
        assert len(stored_tokens) == 2
        stored_hashes = {row.token_hash for row in stored_tokens}
        assert body["access_token"] not in stored_hashes
        assert body["refresh_token"] not in stored_hashes
        assert _sha256_hex(body["access_token"]) in stored_hashes
        assert _sha256_hex(body["refresh_token"]) in stored_hashes

        # 2. 동일 code 재사용 차단 (1회용)
        reused_resp = _post_auth_code_token(
            client,
            code=code,
            redirect_uri=redirect_uri,
            client_id=public_client.client_id,
            code_verifier=verifier,
        )
        assert reused_resp.status_code == 400
        assert reused_resp.json()["error"] == "invalid_grant"

        # 3. 잘못된 PKCE verifier / redirect_uri 불일치 / 만료 code 거부
        code_bad_pkce = _issue_code_for_user(
            db_session,
            client_id=public_client.client_id,
            redirect_uri=redirect_uri,
            verifier=verifier,
        )
        bad_pkce_resp = _post_auth_code_token(
            client,
            code=code_bad_pkce,
            redirect_uri=redirect_uri,
            client_id=public_client.client_id,
            code_verifier="wrong-verifier-0123456789abcdefghijklmnopqrstuvwxyz",
        )
        assert bad_pkce_resp.status_code == 400
        assert bad_pkce_resp.json()["error"] == "invalid_grant"

        code_bad_uri = _issue_code_for_user(
            db_session,
            client_id=public_client.client_id,
            redirect_uri=redirect_uri,
            verifier=verifier,
        )
        bad_uri_resp = _post_auth_code_token(
            client,
            code=code_bad_uri,
            redirect_uri="https://other.example.com/cb",
            client_id=public_client.client_id,
            code_verifier=verifier,
        )
        assert bad_uri_resp.status_code == 400
        assert bad_uri_resp.json()["error"] == "invalid_grant"

        expired_code = _issue_code_for_user(
            db_session,
            client_id=public_client.client_id,
            redirect_uri=redirect_uri,
            verifier=verifier,
        )
        code_row = db_session.query(OAuthAuthorizationCode).filter_by(code_hash=_sha256_hex(expired_code)).first()
        code_row.expires_at = utc_now_naive() - datetime.timedelta(seconds=1)
        db_session.commit()
        expired_resp = _post_auth_code_token(
            client,
            code=expired_code,
            redirect_uri=redirect_uri,
            client_id=public_client.client_id,
            code_verifier=verifier,
        )
        assert expired_resp.status_code == 400
        assert expired_resp.json()["error"] == "invalid_grant"

        # 4. Confidential 클라이언트 (client_secret_post) 검증
        conf_client, raw_secret = create_oauth_client(
            db_session,
            client_name="Admin Pre-Registered",
            redirect_uris=[redirect_uri],
            is_dynamic=False,
            token_endpoint_auth_method="client_secret_post",
            created_by_email="admin@example.com",
        )
        assert raw_secret is not None
        conf_code = _issue_code_for_user(
            db_session,
            client_id=conf_client.client_id,
            redirect_uri=redirect_uri,
            verifier=verifier,
        )
        missing_secret_resp = _post_auth_code_token(
            client,
            code=conf_code,
            redirect_uri=redirect_uri,
            client_id=conf_client.client_id,
            code_verifier=verifier,
        )
        assert missing_secret_resp.status_code == 401
        assert missing_secret_resp.json()["error"] == "invalid_client"

        wrong_secret_resp = _post_auth_code_token(
            client,
            code=conf_code,
            redirect_uri=redirect_uri,
            client_id=conf_client.client_id,
            client_secret="wrong-secret",
            code_verifier=verifier,
        )
        assert wrong_secret_resp.status_code == 401
        assert wrong_secret_resp.json()["error"] == "invalid_client"

        ok_conf_resp = _post_auth_code_token(
            client,
            code=conf_code,
            redirect_uri=redirect_uri,
            client_id=conf_client.client_id,
            client_secret=raw_secret,
            code_verifier=verifier,
        )
        assert ok_conf_resp.status_code == 200
        assert ok_conf_resp.json()["access_token"]

        # 5. 미지원 grant_type 거부
        unsupported_resp = client.post(
            "/oauth/token",
            data={"grant_type": "client_credentials"},
        )
        assert unsupported_resp.status_code == 400
        assert unsupported_resp.json()["error"] == "unsupported_grant_type"
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def test_token_refresh_rotation_sliding_expiry_and_reuse_detection(
    client: TestClient,
    db_session,
):
    """refresh_token grant가 Rotation·180일 슬라이딩 연장·재사용 시 연결 전체 폐기를 수행합니다."""
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config()
    try:
        first_body, client_id = _issue_tokens_with_client(
            client,
            db_session,
            user_email="admin@example.com",
        )
        rt1 = first_body["refresh_token"]

        # 기존 Refresh Token 만료를 10일 뒤로 앞당겨 놓고 갱신 시 180일로 슬라이딩 연장되는지 확인
        rt1_row = db_session.query(OAuthToken).filter_by(token_hash=_sha256_hex(rt1)).first()
        assert rt1_row is not None
        rt1_row.expires_at = utc_now_naive() + datetime.timedelta(days=10)
        db_session.commit()

        refresh_resp = client.post(
            "/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": rt1,
                "client_id": client_id,
            },
        )
        assert refresh_resp.status_code == 200, refresh_resp.text
        refresh_body = refresh_resp.json()
        rt2 = refresh_body["refresh_token"]
        at2 = refresh_body["access_token"]
        assert rt2 != rt1
        assert refresh_body["expires_in"] == 3600

        # 새 Refresh Token은 약 180일 뒤로 슬라이딩 연장되어야 함
        rt2_row = db_session.query(OAuthToken).filter_by(token_hash=_sha256_hex(rt2)).first()
        assert rt2_row is not None
        remaining_days = (rt2_row.expires_at - utc_now_naive()).total_seconds() / 86400
        assert 179.0 <= remaining_days <= 180.1

        # 이미 교체된 이전 Refresh Token(rt1)을 재사용 -> 탈취 시도로 간주해 연결 전체 폐기!
        reuse_resp = client.post(
            "/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": rt1,
                "client_id": client_id,
            },
        )
        assert reuse_resp.status_code == 400
        assert reuse_resp.json()["error"] == "invalid_grant"

        db_session.expire_all()
        conn = db_session.query(OAuthConnection).filter_by(id=rt2_row.connection_id).first()
        assert conn is not None and conn.revoked_at is not None

        # 연결이 폐기되었으므로 정상 발급됐던 최신 rt2도 즉시 거부되어야 함
        rt2_after_reuse = client.post(
            "/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": rt2,
                "client_id": client_id,
            },
        )
        assert rt2_after_reuse.status_code == 400
        assert rt2_after_reuse.json()["error"] == "invalid_grant"

        # 폐기된 access_token(at2)도 무효화되어야 함
        at2_row = db_session.query(OAuthToken).filter_by(token_hash=_sha256_hex(at2)).first()
        assert at2_row is not None and at2_row.revoked_at is not None
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def test_oauth_revoke_and_ip_rate_limit(client: TestClient, db_session):
    """POST /oauth/revoke(RFC 7009)가 토큰·연결을 즉시 폐기하고 /oauth/token·/oauth/revoke에 rate-limit을 적용합니다."""
    app.dependency_overrides[get_auth_settings] = lambda: _build_auth_config()
    try:
        token_body, client_id = _issue_tokens_with_client(
            client,
            db_session,
            user_email="admin@example.com",
        )
        access_token = token_body["access_token"]
        refresh_token = token_body["refresh_token"]

        # 1. Access Token으로 revoke 호출 시 연결 및 Refresh Token까지 즉시 폐기
        revoke_resp = client.post(
            "/oauth/revoke",
            data={"token": access_token, "token_type_hint": "access_token"},
        )
        assert revoke_resp.status_code == 200, revoke_resp.text

        refresh_after_revoke = client.post(
            "/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
            },
        )
        assert refresh_after_revoke.status_code == 400
        assert refresh_after_revoke.json()["error"] == "invalid_grant"

        # 2. 존재하지 않는 토큰 폐기 요청도 RFC 7009에 따라 200 OK 반환
        unknown_revoke = client.post(
            "/oauth/revoke",
            data={"token": "nonexistent-token"},
        )
        assert unknown_revoke.status_code == 200

        # 3. /oauth/token 및 /oauth/revoke IP 기반 rate-limit 적용 검증
        strict_limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60)
        app.dependency_overrides[get_oauth_rate_limiter] = lambda: strict_limiter
        try:
            assert client.post("/oauth/token", data={"grant_type": "client_credentials"}).status_code == 400
            assert client.post("/oauth/token", data={"grant_type": "client_credentials"}).status_code == 429
            assert client.post("/oauth/revoke", data={"token": "any"}).status_code == 429
        finally:
            app.dependency_overrides.pop(get_oauth_rate_limiter, None)
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def _parse_mcp_response(resp) -> dict:
    """Streamable HTTP(JSON 또는 SSE) 응답 본문에서 JSON-RPC 메시지를 파싱합니다."""
    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        return resp.json()
    for line in resp.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    raise AssertionError(f"예상치 못한 MCP 응답 형식: status={resp.status_code}, body={resp.text}")


def _init_mcp_session(client: TestClient, token: str) -> str:
    """Streamable HTTP /mcp 세션을 초기화하고 mcp-session-id를 반환합니다."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
    }
    init_resp = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest-oauth-client", "version": "1.0.0"},
            },
        },
        follow_redirects=False,
    )
    assert init_resp.status_code == 200, init_resp.text
    session_id = init_resp.headers.get("mcp-session-id")
    assert session_id
    notif_resp = client.post(
        "/mcp",
        headers={**headers, "mcp-session-id": session_id},
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        follow_redirects=False,
    )
    assert notif_resp.status_code in (200, 202), notif_resp.text
    return session_id


def _call_mcp_raw(
    client: TestClient,
    *,
    session_id: str,
    token: str,
    tool_name: str,
    arguments: dict | None = None,
    req_id: int = 10,
):
    """Streamable HTTP /mcp 도구를 호출하고 원시 HTTP 응답을 반환합니다."""
    return client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "mcp-session-id": session_id,
        },
        json={
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments or {}},
        },
        follow_redirects=False,
    )


def _issue_tokens_with_client(
    client: TestClient,
    db_session,
    *,
    user_email: str,
) -> tuple[dict, str]:
    """지정된 이메일로 클라이언트 등록·인가 코드·토큰 교환을 완료하고 (토큰 JSON, client_id)를 반환합니다."""
    redirect_uri = "https://gemini.example.com/oauth/callback"
    verifier = "pkce-verifier-0123456789abcdefghijklmnopqrstuvwxyz"
    oauth_client, _ = create_oauth_client(
        db_session,
        client_name=f"Client for {user_email}",
        redirect_uris=[redirect_uri],
        is_dynamic=True,
    )
    code = _issue_code_for_user(
        db_session,
        client_id=oauth_client.client_id,
        redirect_uri=redirect_uri,
        verifier=verifier,
        user_email=user_email,
    )
    resp = _post_auth_code_token(
        client,
        code=code,
        redirect_uri=redirect_uri,
        client_id=oauth_client.client_id,
        code_verifier=verifier,
    )
    assert resp.status_code == 200, resp.text
    return resp.json(), oauth_client.client_id


def _issue_tokens_for_email(
    client: TestClient,
    db_session,
    *,
    user_email: str,
) -> dict:
    """지정된 이메일로 인가 코드 발급 및 토큰 교환을 완료하고 토큰 응답 JSON을 반환합니다."""
    tokens, _ = _issue_tokens_with_client(client, db_session, user_email=user_email)
    return tokens


def test_mcp_dual_auth_www_authenticate_and_realtime_role_inheritance(
    client: TestClient,
    db_session,
    portfolio_builder,
    fake_market_provider,
    tmp_path,
    monkeypatch,
):
    """/mcp가 OAuth·mcp_api_key 병행 인증, WWW-Authenticate 401 챌린지, 실시간 역할 상속(viewer 4종 차단)을 수행합니다."""
    portfolio_builder.with_account(name="Main", provider="키움증권")
    portfolio_builder.db.commit()

    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    (log_dir / "pm2-err.log").write_text("2026-12-21 [ERROR] Test log\n", encoding="utf-8")
    monkeypatch.setattr(system_inspection_service, "LOGS_DIR", log_dir)
    monkeypatch.setattr(system_inspection_service, "ALLOWED_LOG_DIRS", [log_dir.resolve()])

    current_cfg = _build_auth_config()
    app.dependency_overrides[get_auth_settings] = lambda: current_cfg
    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
      with TestClient(app) as mcp_client:
        # 1. 미인증 및 잘못된 토큰 -> 401 + WWW-Authenticate: Bearer resource_metadata="..."
        unauth_resp = mcp_client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        assert unauth_resp.status_code == 401
        assert (
            unauth_resp.headers.get("www-authenticate")
            == 'Bearer resource_metadata="https://asset.example.com/.well-known/oauth-protected-resource"'
        )

        invalid_resp = mcp_client.post(
            "/mcp",
            headers={"Authorization": "Bearer invalid-token"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert invalid_resp.status_code == 401
        assert "resource_metadata=" in (invalid_resp.headers.get("www-authenticate") or "")

        # 2. Admin OAuth Access Token -> 22개 전체 도구 허용 및 last_used_at 갱신
        admin_tokens = _issue_tokens_for_email(mcp_client, db_session, user_email="admin@example.com")
        admin_at = admin_tokens["access_token"]
        admin_conn = (
            db_session.query(OAuthToken).filter_by(token_hash=_sha256_hex(admin_at)).first().connection
        )
        old_last_used = utc_now_naive() - datetime.timedelta(days=1)
        admin_conn.last_used_at = old_last_used
        db_session.commit()

        admin_sid = _init_mcp_session(mcp_client, admin_at)
        admin_tables_resp = _call_mcp_raw(mcp_client, session_id=admin_sid, token=admin_at, tool_name="get_db_tables")
        assert admin_tables_resp.status_code == 200
        assert not _parse_mcp_response(admin_tables_resp)["result"].get("isError")

        db_session.expire_all()
        assert admin_conn.last_used_at > old_last_used

        # 3. Viewer OAuth Access Token -> 도메인·refresh_market_prices 허용, 시스템 4종 차단
        viewer_tokens = _issue_tokens_for_email(mcp_client, db_session, user_email="viewer@example.com")
        viewer_at = viewer_tokens["access_token"]
        viewer_sid = _init_mcp_session(mcp_client, viewer_at)

        summary_resp = _call_mcp_raw(mcp_client, session_id=viewer_sid, token=viewer_at, tool_name="get_asset_summary", req_id=11)
        assert not _parse_mcp_response(summary_resp)["result"].get("isError")

        refresh_resp = _call_mcp_raw(mcp_client, session_id=viewer_sid, token=viewer_at, tool_name="refresh_market_prices", req_id=12)
        assert not _parse_mcp_response(refresh_resp)["result"].get("isError")

        for idx, blocked_tool in enumerate(
            [
                ("get_db_tables", {}),
                ("get_db_schema", {"table_name": "accounts"}),
                ("execute_db_query", {"query": "SELECT 1"}),
                ("get_system_logs", {}),
            ],
            start=20,
        ):
            tool_name, args = blocked_tool
            blocked_resp = _call_mcp_raw(
                mcp_client,
                session_id=viewer_sid,
                token=viewer_at,
                tool_name=tool_name,
                arguments=args,
                req_id=idx,
            )
            assert blocked_resp.status_code == 200
            parsed = _parse_mcp_response(blocked_resp)
            assert parsed["result"].get("isError") is True, f"Viewer가 {tool_name} 호출을 차단당해야 합니다: {parsed}"

        # 4. 실시간 역할 상속: viewer@example.com을 admin으로 승격 시 기존 토큰으로 시스템 도구 즉시 허용
        current_cfg = _build_auth_config(
            admin_emails=["admin@example.com", "viewer@example.com"],
            viewer_emails=[],
        )
        promoted_resp = _call_mcp_raw(mcp_client, session_id=viewer_sid, token=viewer_at, tool_name="get_db_tables", req_id=30)
        assert not _parse_mcp_response(promoted_resp)["result"].get("isError")

        # 5. 화이트리스트에서 제거 시 기존 토큰 즉시 401 거부 및 연결 폐기
        current_cfg = _build_auth_config(admin_emails=["admin@example.com"], viewer_emails=[])
        removed_resp = _call_mcp_raw(mcp_client, session_id=viewer_sid, token=viewer_at, tool_name="get_asset_summary", req_id=31)
        assert removed_resp.status_code == 401
        assert "resource_metadata=" in (removed_resp.headers.get("www-authenticate") or "")

        # 6. auth.mcp_api_key 병행 인증은 여전히 전체 22개 도구 허용
        key_sid = _init_mcp_session(mcp_client, "test-mcp-bearer-key")
        key_tables_resp = _call_mcp_raw(mcp_client, session_id=key_sid, token="test-mcp-bearer-key", tool_name="get_db_tables", req_id=32)
        assert not _parse_mcp_response(key_tables_resp)["result"].get("isError")
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)
        app.dependency_overrides.pop(get_market_provider, None)


def test_rest_api_rejects_oauth_bearer_and_x_api_key_in_production(
    client: TestClient,
    db_session,
    monkeypatch,
):
    """REST /api/* 엔드포인트는 OAuth Bearer 토큰과 X-API-Key를 모두 거부하고 세션 쿠키만 허용합니다."""
    cfg = _build_auth_config()
    monkeypatch.setenv("APP_ENV", "production")
    app.dependency_overrides[get_auth_settings] = lambda: cfg
    try:
        tokens = _issue_tokens_for_email(client, db_session, user_email="admin@example.com")
        oauth_access = tokens["access_token"]

        for method, path in [
            ("GET", "/api/db/users"),
            ("GET", "/api/v1/system/db/tables"),
            ("GET", "/api/admin/oauth-clients"),
            ("POST", "/api/dashboard/refresh"),
        ]:
            # OAuth Bearer 토큰 거부 -> 401
            bearer_resp = client.request(
                method,
                path,
                headers={"Authorization": f"Bearer {oauth_access}"},
            )
            assert bearer_resp.status_code == 401, f"{method} {path} Bearer -> {bearer_resp.status_code}"

            # 정적 mcp_api_key Bearer 거부 -> 401
            mcp_bearer_resp = client.request(
                method,
                path,
                headers={"Authorization": f"Bearer {cfg.mcp_api_key}"},
            )
            assert mcp_bearer_resp.status_code == 401

            # 레거시 X-API-Key 헤더 거부 -> 401
            x_api_key_resp = client.request(
                method,
                path,
                headers={"X-API-Key": cfg.mcp_api_key},
            )
            assert x_api_key_resp.status_code == 401, f"{method} {path} X-API-Key -> {x_api_key_resp.status_code}"
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)
