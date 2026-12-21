# -*- coding: utf-8 -*-
"""원격 Streamable HTTP /mcp 엔드포인트 및 인프로세스 22개 도구 통합 테스트 모듈입니다."""

from contextlib import contextmanager
import json
from typing import Any

from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.market import get_market_provider
from src.backend.routers import system as system_router
from src.backend.services.auth_service import get_auth_settings
from src.backend.services.rate_limiter import SlidingWindowRateLimiter, get_mcp_rate_limiter


EXPECTED_22_TOOLS: set[str] = {
    "get_asset_summary",
    "get_asset_ratios",
    "get_portfolio_status",
    "get_yearly_stats",
    "get_monthly_stats",
    "get_daily_stats",
    "get_snapshots",
    "get_watchlist_prices",
    "get_market_history",
    "get_stock_history",
    "refresh_market_prices",
    "get_transactions",
    "check_market_holiday",
    "get_db_tables",
    "get_db_schema",
    "execute_db_query",
    "get_system_logs",
    "get_expense_categories",
    "get_expense_summary",
    "get_expenses",
    "get_benchmark_attribution",
    "get_portfolio_volatility",
}


def _build_auth_config(*, mcp_api_key: str = "test-mcp-bearer-key") -> AuthConfig:
    """테스트용 AuthConfig를 생성합니다."""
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
def _mcp_client(auth_config: AuthConfig | None = None):
    """lifespan이 활성화된 TestClient와 AuthConfig 오버라이드를 제공합니다."""
    cfg = auth_config or _build_auth_config()
    app.dependency_overrides[get_auth_settings] = lambda: cfg
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def _parse_mcp_response(resp) -> dict[str, Any]:
    """Streamable HTTP(JSON 또는 SSE) 응답 본문에서 JSON-RPC 메시지를 파싱합니다."""
    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        return resp.json()
    for line in resp.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    raise AssertionError(f"예상치 못한 MCP 응답 형식: status={resp.status_code}, body={resp.text}")


def _build_initialize_payload() -> dict[str, Any]:
    """Streamable HTTP /mcp initialize JSON-RPC 요청 본문을 생성합니다."""
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest-client", "version": "1.0.0"},
        },
    }


def _initialize_mcp_session(client: TestClient, token: str) -> str:
    """Streamable HTTP /mcp 세션을 초기화하고 mcp-session-id를 반환합니다."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
    }
    init_resp = client.post(
        "/mcp",
        headers=headers,
        json=_build_initialize_payload(),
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


def test_mcp_streamable_http_initialize_and_list_all_22_tools():
    """/mcp Streamable HTTP 엔드포인트가 초기화되고 22개 도구를 모두 반환하는지 검증합니다."""
    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        list_resp = client.post(
            "/mcp",
            headers={
                "Authorization": "Bearer test-mcp-bearer-key",
                "Accept": "application/json, text/event-stream",
                "mcp-session-id": session_id,
            },
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            follow_redirects=False,
        )
        assert list_resp.status_code == 200, list_resp.text
        payload = _parse_mcp_response(list_resp)
        tool_names = {tool["name"] for tool in payload["result"]["tools"]}
        assert tool_names == EXPECTED_22_TOOLS


def _call_mcp_tool(
    client: TestClient,
    session_id: str,
    token: str,
    name: str,
    arguments: dict[str, Any] | None = None,
    req_id: int = 10,
) -> dict[str, Any]:
    """Streamable HTTP /mcp 엔드포인트를 통해 MCP 도구를 호출하고 결과 JSON을 반환합니다."""
    resp = client.post(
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
            "params": {"name": name, "arguments": arguments or {}},
        },
        follow_redirects=False,
    )
    assert resp.status_code == 200, resp.text
    payload = _parse_mcp_response(resp)
    assert "error" not in payload, payload
    result = payload["result"]
    assert not result.get("isError"), result
    text_content = result["content"][0]["text"]
    return json.loads(text_content)


def test_mcp_streamable_http_calls_domain_and_system_tools_in_process(
    portfolio_builder,
    seeded_expense_categories,
    fake_market_provider,
    tmp_path,
    monkeypatch,
):
    """/mcp 도구 호출이 루프백 HTTP 없이 인프로세스 어댑터로 도메인·시스템 4종 도구를 처리하는지 검증합니다."""
    portfolio_builder.with_account(name="Main", provider="키움증권")
    portfolio_builder.db.commit()

    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    (log_dir / "pm2-err.log").write_text("2026-12-21 [ERROR] Test error line\n", encoding="utf-8")
    monkeypatch.setattr(system_router, "LOGS_DIR", log_dir)
    monkeypatch.setattr(system_router, "ALLOWED_LOG_DIRS", [log_dir.resolve()])

    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        with _mcp_client() as client:
            session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")

            summary = _call_mcp_tool(client, session_id, "test-mcp-bearer-key", "get_asset_summary", req_id=10)
            assert "cumulative_roi" in summary

            categories = _call_mcp_tool(client, session_id, "test-mcp-bearer-key", "get_expense_categories", req_id=11)
            assert len(categories["categories"]) > 0

            tables = _call_mcp_tool(client, session_id, "test-mcp-bearer-key", "get_db_tables", req_id=12)
            assert any(t["name"] == "accounts" and t["row_count"] == 1 for t in tables)

            schema = _call_mcp_tool(
                client,
                session_id,
                "test-mcp-bearer-key",
                "get_db_schema",
                {"table_name": "accounts"},
                req_id=13,
            )
            assert schema["table_name"] == "accounts"

            query_res = _call_mcp_tool(
                client,
                session_id,
                "test-mcp-bearer-key",
                "execute_db_query",
                {"query": "SELECT id, name FROM accounts", "limit": 10},
                req_id=14,
            )
            assert query_res["columns"] == ["id", "name"]
            assert query_res["rows"][0][1] == "Main"

            logs_res = _call_mcp_tool(
                client,
                session_id,
                "test-mcp-bearer-key",
                "get_system_logs",
                {"log_type": "error"},
                req_id=15,
            )
            assert logs_res["filename"] == "pm2-err.log"
            assert logs_res["lines"] == ["2026-12-21 [ERROR] Test error line"]
    finally:
        app.dependency_overrides.pop(get_market_provider, None)


def test_mcp_bearer_auth_rejects_missing_invalid_and_unconfigured():
    """/mcp 요청 시 Bearer 토큰 누락·형식 오류·불일치·서버 키 미설정이면 401을 반환합니다."""
    init_body = _build_initialize_payload()
    headers_base = {"Accept": "application/json, text/event-stream"}

    with _mcp_client(_build_auth_config(mcp_api_key="test-mcp-bearer-key")) as client:
        assert client.post("/mcp", headers=headers_base, json=init_body).status_code == 401
        assert client.get("/mcp", headers=headers_base).status_code == 401
        assert client.delete("/mcp", headers=headers_base).status_code == 401
        assert (
            client.post(
                "/mcp",
                headers={**headers_base, "Authorization": "Basic dGVzdDp0ZXN0"},
                json=init_body,
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/mcp",
                headers={**headers_base, "Authorization": "Bearer "},
                json=init_body,
            ).status_code
            == 401
        )
        resp_wrong = client.post(
            "/mcp",
            headers={**headers_base, "Authorization": "Bearer wrong-key"},
            json=init_body,
        )
        assert resp_wrong.status_code == 401
        assert resp_wrong.headers.get("x-content-type-options") == "nosniff"

    with _mcp_client(_build_auth_config(mcp_api_key="")) as client:
        resp_unconfigured = client.post(
            "/mcp",
            headers={**headers_base, "Authorization": "Bearer any-token"},
            json=init_body,
        )
        assert resp_unconfigured.status_code == 401


def test_mcp_ip_sliding_window_rate_limit():
    """/mcp 엔드포인트에 IP 기반 슬라이딩 윈도우 Rate Limit(429)이 적용되는지 검증합니다."""
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)
    app.dependency_overrides[get_mcp_rate_limiter] = lambda: limiter
    init_body = _build_initialize_payload()
    headers = {
        "Authorization": "Bearer test-mcp-bearer-key",
        "Accept": "application/json, text/event-stream",
        "X-Forwarded-For": "203.0.113.10",
    }

    try:
        with _mcp_client() as client:
            assert client.post("/mcp", headers=headers, json=init_body).status_code == 200
            assert client.post("/mcp", headers=headers, json=init_body).status_code == 200
            blocked = client.post("/mcp", headers=headers, json=init_body)
            assert blocked.status_code == 429

            other_ip_resp = client.post(
                "/mcp",
                headers={**headers, "X-Forwarded-For": "203.0.113.11"},
                json=init_body,
            )
            assert other_ip_resp.status_code == 200
    finally:
        app.dependency_overrides.pop(get_mcp_rate_limiter, None)


def test_mcp_does_not_interfere_with_spa_fallback_and_excludes_mcp_subpaths(tmp_path, monkeypatch):
    """SPA fallback이 /mcp를 가로채지 않고, /mcp/* 미매칭 경로도 index.html 대신 404 JSON을 반환합니다."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>AssetManager SPA</body></html>", encoding="utf-8")
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

    with _mcp_client() as client:
        spa_resp = client.get("/dashboard")
        assert spa_resp.status_code == 200
        assert "AssetManager SPA" in spa_resp.text

        unauth_mcp = client.get("/mcp")
        assert unauth_mcp.status_code == 401
        assert "AssetManager SPA" not in unauth_mcp.text

        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        assert session_id

        unknown_mcp_subpath = client.get("/mcp/unknown-subpath")
        assert unknown_mcp_subpath.status_code == 404
        assert unknown_mcp_subpath.headers.get("content-type", "").startswith("application/json")
        assert unknown_mcp_subpath.json()["detail"] == "Not Found"
