# -*- coding: utf-8 -*-
"""MCP API Key(X-API-Key) 최소 권한 인증 및 원격 HTTP 어댑터 통합 테스트 모듈입니다."""

from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from src.asset_query import AssetQueryError, HttpAssetQueryAdapter
from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.routers import system as system_router
from src.backend.services.auth_service import get_auth_settings


def _build_prod_mcp_config(*, mcp_api_key: str = "mcp-secret-key-12345") -> AuthConfig:
    """MCP API Key 테스트용 운영 AuthConfig를 생성합니다."""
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


def test_mcp_api_key_authentication_rejects_missing_invalid_or_unconfigured(monkeypatch):
    """X-API-Key 누락, 불일치, 빈 값 또는 서버 mcp_api_key 미설정 시 401을 반환합니다."""
    # 1. 유효한 키가 설정된 운영 환경
    configured = _build_prod_mcp_config(mcp_api_key="mcp-secret-key-12345")
    with _with_auth_env(monkeypatch, app_env="production", auth_config=configured) as client:
        # 헤더 누락 -> 401
        assert client.get("/api/db/users").status_code == 401
        # 빈 헤더 -> 401
        assert client.get("/api/db/users", headers={"X-API-Key": ""}).status_code == 401
        # 잘못된 키 -> 401
        assert client.get("/api/db/users", headers={"X-API-Key": "wrong-key"}).status_code == 401
        # 유효한 키 -> 200
        resp = client.get("/api/db/users", headers={"X-API-Key": "mcp-secret-key-12345"})
        assert resp.status_code == 200

    # 2. 서버에 mcp_api_key가 미설정된 상태 -> 어떠한 X-API-Key도 401 거부
    unconfigured = _build_prod_mcp_config(mcp_api_key="")
    with _with_auth_env(monkeypatch, app_env="production", auth_config=unconfigured) as client:
        assert client.get("/api/db/users", headers={"X-API-Key": ""}).status_code == 401
        assert client.get("/api/db/users", headers={"X-API-Key": "any-key"}).status_code == 401


def test_mcp_api_key_allows_read_refresh_and_db_query_scope(monkeypatch):
    """유효한 MCP API Key는 조회 GET, 시세 갱신, DB 탐색/SELECT 쿼리, 시스템 로그 조회를 허용합니다."""
    auth_cfg = _build_prod_mcp_config(mcp_api_key="mcp-secret-key-12345")
    headers = {"X-API-Key": "mcp-secret-key-12345"}

    with _with_auth_env(monkeypatch, app_env="production", auth_config=auth_cfg) as client:
        allowed_gets = [
            "/api/db/users",
            "/api/dashboard/yearly",
            "/api/dashboard/monthly",
            "/api/dashboard/daily",
            "/api/dashboard/snapshots",
            "/api/db/transactions",
            "/api/db/snapshots",
            "/api/ratios/targets",
            "/api/expenses/categories",
            "/api/expenses/stats",
            "/api/expenses",
            "/api/v1/system/db/tables",
            "/api/v1/system/db/schema/users",
            "/api/v1/system/logs/files",
            "/api/v1/system/logs/content",
            "/api/v1/system/tasks/status",
        ]
        for path in allowed_gets:
            resp = client.get(path, headers=headers)
            assert resp.status_code not in (401, 403), f"GET {path} -> {resp.status_code}"

        # 허용된 POST 엔드포인트 2종 (시세 갱신, Read-Only DB 쿼리)
        resp_query = client.post(
            "/api/v1/system/db/query",
            json={"query": "SELECT 1 AS ok"},
            headers=headers,
        )
        assert resp_query.status_code == 200

        resp_refresh = client.post("/api/dashboard/refresh", headers=headers)
        assert resp_refresh.status_code not in (401, 403)


def test_mcp_api_key_blocks_settings_restart_and_all_mutations(monkeypatch):
    """유효한 MCP API Key라도 settings*, restart 및 모든 쓰기/삭제 엔드포인트는 403으로 차단됩니다."""
    auth_cfg = _build_prod_mcp_config(mcp_api_key="mcp-secret-key-12345")
    headers = {"X-API-Key": "mcp-secret-key-12345"}

    with _with_auth_env(monkeypatch, app_env="production", auth_config=auth_cfg) as client:
        blocked_requests = [
            # 시스템 설정 및 재시작 차단 (GET 포함)
            ("GET", "/api/v1/system/settings", None),
            ("PUT", "/api/v1/system/settings", {"mode": "raw", "raw_text": ""}),
            ("POST", "/api/v1/system/settings/restore", None),
            ("POST", "/api/v1/system/restart", None),
            # 자산/거래/스냅샷/지출/관심종목/시뮬레이션/키움 동기화 등 모든 쓰기/삭제 차단
            ("POST", "/api/db/accounts", {"name": "신규계좌"}),
            ("PUT", "/api/db/accounts/1", {"name": "수정계좌"}),
            ("DELETE", "/api/db/accounts/1", None),
            ("POST", "/api/db/assets", {"name": "신규자산"}),
            ("PUT", "/api/db/assets/1", {"name": "수정자산"}),
            ("DELETE", "/api/db/assets/1", None),
            ("POST", "/api/db/transactions/bulk", {"items": []}),
            ("DELETE", "/api/db/snapshots/2026-01-01", None),
            ("POST", "/api/ratios/targets", []),
            ("POST", "/api/simulation/presets", {"name": "프리셋"}),
            ("PUT", "/api/simulation/presets/1", {"name": "프리셋"}),
            ("DELETE", "/api/simulation/presets/1", None),
            ("POST", "/api/simulation/run", {}),
            ("POST", "/api/simulation/run-recurring", {}),
            ("POST", "/api/simulation/run-dynamic", {}),
            ("POST", "/api/expenses/categories", {"name": "식비"}),
            ("PATCH", "/api/expenses/1", {"memo": "수정"}),
            ("DELETE", "/api/expenses/1", None),
            ("POST", "/api/watchlist", {"stock_code": "005930"}),
            ("DELETE", "/api/watchlist/005930", None),
            ("POST", "/api/kiwoom/sync-transactions", None),
        ]
        for method, path, payload in blocked_requests:
            resp = client.request(method, path, json=payload, headers=headers)
            assert resp.status_code == 403, f"{method} {path} -> {resp.status_code} (expected 403)"


@pytest.mark.asyncio
async def test_http_adapter_sends_api_key_and_enforces_scope_via_asgi_transport(monkeypatch, tmp_path):
    """HttpAssetQueryAdapter가 ASSET_MANAGER_API_KEY를 X-API-Key로 전송하고 허용/차단 경계를 통과하는지 검증합니다."""
    auth_cfg = _build_prod_mcp_config(mcp_api_key="mcp-secret-key-12345")
    monkeypatch.setenv("APP_ENV", "production")
    (tmp_path / "pm2-err.log").write_text("2026-12-18 INFO test log\n", encoding="utf-8")
    monkeypatch.setattr(system_router, "ALLOWED_LOG_DIRS", [tmp_path.resolve()])
    app.dependency_overrides[get_auth_settings] = lambda: auth_cfg

    transport = httpx.ASGITransport(app=app)
    adapter = HttpAssetQueryAdapter(base_url="http://testserver", transport=transport)
    try:
        # 1. ASSET_MANAGER_API_KEY 미설정 -> 401
        monkeypatch.delenv("ASSET_MANAGER_API_KEY", raising=False)
        with pytest.raises(AssetQueryError, match="401"):
            await adapter.get_json("/api/db/users")

        # 2. 잘못된 ASSET_MANAGER_API_KEY -> 401
        monkeypatch.setenv("ASSET_MANAGER_API_KEY", "invalid-key")
        with pytest.raises(AssetQueryError, match="401"):
            await adapter.get_json("/api/db/users")

        # 3. 유효한 ASSET_MANAGER_API_KEY -> 허용 스코프 성공
        monkeypatch.setenv("ASSET_MANAGER_API_KEY", "mcp-secret-key-12345")
        users = await adapter.get_json("/api/db/users")
        assert isinstance(users, list)

        tables = await adapter.get_json("/api/v1/system/db/tables")
        assert isinstance(tables, list)

        logs = await adapter.get_json("/api/v1/system/logs/content")
        assert isinstance(logs, dict)

        query_res = await adapter.post_json(
            "/api/v1/system/db/query",
            json_data={"query": "SELECT 1 AS val"},
        )
        assert query_res["rows"] == [[1]]

        # 4. 유효한 키라도 비허용 엔드포인트(settings, restart, kiwoom sync) -> 403 차단
        with pytest.raises(AssetQueryError, match="403"):
            await adapter.get_json("/api/v1/system/settings")

        with pytest.raises(AssetQueryError, match="403"):
            await adapter.post_json("/api/v1/system/restart")

        with pytest.raises(AssetQueryError, match="403"):
            await adapter.sync_kiwoom_transactions(days=7)
    finally:
        await adapter.aclose()
        app.dependency_overrides.pop(get_auth_settings, None)

