# -*- coding: utf-8 -*-
"""RBAC(Admin/Viewer) 접근 제어 및 개발용 역할 전환기 테스트 모듈입니다."""

from contextlib import contextmanager

from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.services.auth_service import create_auth_session, get_auth_settings


def _build_prod_rbac_config(
    *,
    admin_emails: list[str] | None = None,
    viewer_emails: list[str] | None = None,
) -> AuthConfig:
    """RBAC 테스트용 운영 AuthConfig를 생성합니다."""
    return AuthConfig(
        google_client_id="google-client-123",
        google_client_secret="google-secret-456",
        google_redirect_uri="https://asset.example.com/api/auth/google/callback",
        oauth_state_secret="super-secret-hmac-key",
        session_cookie_secure=False,
        session_ttl_days=180,
        admin_emails=admin_emails if admin_emails is not None else ["admin@example.com"],
        viewer_emails=viewer_emails if viewer_emails is not None else ["viewer@example.com"],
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


def test_viewer_allows_non_system_get_and_blocks_system_endpoints(db_session, monkeypatch):
    """Viewer는 일반 GET 요청은 허용되지만 /api/system/* 및 /api/v1/system/* 경로는 403으로 차단됩니다."""
    auth_cfg = _build_prod_rbac_config()
    raw_token, _ = create_auth_session(
        db=db_session,
        email="viewer@example.com",
        name="가족 뷰어",
        picture=None,
        ttl_days=30,
    )

    with _with_auth_env(monkeypatch, app_env="production", auth_config=auth_cfg) as client:
        client.cookies.set("assetmanager_session", raw_token)

        # 일반 GET 요청은 RBAC 차단(403) 없이 통과
        assert client.get("/api/db/users").status_code == 200
        assert client.get("/api/simulation/presets").status_code == 200
        assert client.get("/api/ratios/targets").status_code == 200

        # /api/v1/system/* 경로는 GET 포함 무조건 403 차단
        assert client.get("/api/v1/system/logs/files").status_code == 403
        assert client.get("/api/v1/system/logs/content").status_code == 403
        assert client.get("/api/v1/system/db/tables").status_code == 403
        assert client.get("/api/v1/system/settings").status_code == 403
        assert client.get("/api/v1/system/tasks/status").status_code == 403
        assert client.post("/api/v1/system/db/query", json={"query": "SELECT 1"}).status_code == 403
        assert client.post("/api/v1/system/restart").status_code == 403


def test_viewer_allows_simulation_run_and_blocks_all_other_writes(db_session, monkeypatch):
    """Viewer는 비파괴 시뮬레이션 계산 POST만 허용되고, 그 외 모든 쓰기 요청은 403으로 차단됩니다."""
    auth_cfg = _build_prod_rbac_config()
    viewer_token, _ = create_auth_session(
        db=db_session,
        email="viewer@example.com",
        name="가족 뷰어",
        picture=None,
        ttl_days=30,
    )
    admin_token, _ = create_auth_session(
        db=db_session,
        email="admin@example.com",
        name="관리자",
        picture=None,
        ttl_days=30,
    )

    with _with_auth_env(monkeypatch, app_env="production", auth_config=auth_cfg) as client:
        client.cookies.set("assetmanager_session", viewer_token)

        # 비파괴 시뮬레이션 계산 POST 3종은 RBAC를 통과해 핸들러(422 유효성 등, 403 아님)에 도달
        for sim_path in (
            "/api/simulation/run",
            "/api/simulation/run-recurring",
            "/api/simulation/run-dynamic",
        ):
            resp = client.post(sim_path, json={})
            assert resp.status_code != 403, f"{sim_path}가 viewer에게 403으로 차단되었습니다."

        # 그 외 모든 쓰기 엔드포인트는 403 차단
        blocked_writes = [
            ("POST", "/api/db/accounts", {"name": "신규계좌"}),
            ("PUT", "/api/db/accounts/1", {"name": "수정계좌"}),
            ("DELETE", "/api/db/accounts/1", None),
            ("POST", "/api/db/assets", {"name": "신규자산"}),
            ("PUT", "/api/db/assets/1", {"name": "수정자산"}),
            ("DELETE", "/api/db/assets/1", None),
            ("POST", "/api/db/transactions/bulk", {"items": []}),
            ("DELETE", "/api/db/snapshots/2026-01-01", None),
            ("POST", "/api/dashboard/refresh", None),
            ("POST", "/api/ratios/targets", []),
            ("POST", "/api/simulation/presets", {"name": "프리셋"}),
            ("PUT", "/api/simulation/presets/1", {"name": "프리셋"}),
            ("DELETE", "/api/simulation/presets/1", None),
            ("POST", "/api/expenses/categories", {"name": "식비"}),
            ("PATCH", "/api/expenses/1", {"memo": "수정"}),
            ("DELETE", "/api/expenses/1", None),
            ("POST", "/api/watchlist", {"stock_code": "005930"}),
            ("DELETE", "/api/watchlist/005930", None),
            ("POST", "/api/kiwoom/sync-transactions", None),
        ]
        for method, path, payload in blocked_writes:
            resp = client.request(method, path, json=payload)
            assert resp.status_code == 403, f"{method} {path} -> {resp.status_code} (expected 403)"

        # Admin은 시스템 API와 쓰기 엔드포인트가 403으로 차단되지 않음
        client.cookies.set("assetmanager_session", admin_token)
        assert client.get("/api/v1/system/tasks/status").status_code == 200
        assert client.post("/api/simulation/presets", json={}).status_code != 403


def test_whitelist_role_change_and_removal_reflect_immediately_without_relogin(db_session, monkeypatch):
    """화이트리스트 역할 변경 또는 제거 시 재로그인 없이 기존 세션에 즉시 반영됩니다."""
    dynamic_config = _build_prod_rbac_config(
        admin_emails=["admin@example.com", "member@example.com"],
        viewer_emails=[],
    )
    raw_token, _ = create_auth_session(
        db=db_session,
        email="member@example.com",
        name="구성원",
        picture=None,
        ttl_days=30,
    )

    monkeypatch.setenv("APP_ENV", "production")
    app.dependency_overrides[get_auth_settings] = lambda: dynamic_config
    try:
        client = TestClient(app)
        client.cookies.set("assetmanager_session", raw_token)

        # 1. 초기 admin 권한: 시스템 API 접근 허용
        assert client.get("/api/auth/me").json()["role"] == "admin"
        assert client.get("/api/v1/system/tasks/status").status_code == 200

        # 2. 화이트리스트에서 viewer로 강등 -> 재로그인 없이 즉시 403 차단
        dynamic_config = _build_prod_rbac_config(
            admin_emails=["admin@example.com"],
            viewer_emails=["member@example.com"],
        )
        assert client.get("/api/auth/me").json()["role"] == "viewer"
        assert client.get("/api/v1/system/tasks/status").status_code == 403
        assert client.get("/api/db/users").status_code == 200

        # 3. 화이트리스트에서 제거 -> 재로그인 없이 즉시 세션 폐기 및 401 반환
        dynamic_config = _build_prod_rbac_config(
            admin_emails=["admin@example.com"],
            viewer_emails=[],
        )
        assert client.get("/api/db/users").status_code == 401
        assert client.get("/api/auth/me").json()["authenticated"] is False
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def test_dev_role_switcher_works_in_dev_and_e2e_only(monkeypatch):
    """개발/E2E 환경에서만 역할 전환 API가 동작하고 백엔드 RBAC에 즉시 반영됩니다."""
    dev_cfg = AuthConfig(dev_auth_bypass=True)

    for env_name in ("development", "e2e"):
        with _with_auth_env(monkeypatch, app_env=env_name, auth_config=dev_cfg) as client:
            # 1. 초기 상태: admin + dev_role_switcher_enabled=True
            me_initial = client.get("/api/auth/me")
            assert me_initial.status_code == 200
            assert me_initial.json()["role"] == "admin"
            assert me_initial.json()["dev_role_switcher_enabled"] is True

            # 2. viewer로 전환
            switch_viewer = client.post("/api/auth/dev/role", json={"role": "viewer"})
            assert switch_viewer.status_code == 200
            assert switch_viewer.json()["role"] == "viewer"
            assert client.get("/api/auth/me").json()["role"] == "viewer"

            # 3. viewer RBAC 즉시 적용 확인
            assert client.get("/api/db/users").status_code == 200
            assert client.get("/api/v1/system/tasks/status").status_code == 403
            assert client.post("/api/db/accounts", json={"name": "차단"}).status_code == 403
            assert client.post("/api/simulation/run", json={}).status_code != 403

            # 4. viewer 상태에서도 admin으로 재전환 가능
            switch_admin = client.post("/api/auth/dev/role", json={"role": "admin"})
            assert switch_admin.status_code == 200
            assert switch_admin.json()["role"] == "admin"
            assert client.get("/api/v1/system/tasks/status").status_code == 200

            # 5. X-Dev-Role 헤더로도 전환 동작
            resp_header = client.get("/api/v1/system/tasks/status", headers={"X-Dev-Role": "viewer"})
            assert resp_header.status_code == 403


def test_dev_role_switcher_disabled_in_production_and_when_bypass_off(db_session, monkeypatch):
    """운영 환경(APP_ENV=production) 및 dev_auth_bypass=False 환경에서는 역할 전환기가 완전히 비활성화됩니다."""
    # 1. APP_ENV=production (dev_auth_bypass=True여도 무조건 비활성화)
    prod_cfg = AuthConfig(
        google_client_id="google-client-123",
        google_client_secret="google-secret-456",
        google_redirect_uri="https://asset.example.com/api/auth/google/callback",
        oauth_state_secret="super-secret-hmac-key",
        session_cookie_secure=False,
        admin_emails=["admin@example.com"],
        dev_auth_bypass=True,
    )
    admin_token, _ = create_auth_session(
        db=db_session,
        email="admin@example.com",
        name="운영 관리자",
        picture=None,
        ttl_days=30,
    )
    with _with_auth_env(monkeypatch, app_env="production", auth_config=prod_cfg) as client:
        client.cookies.set("assetmanager_session", admin_token)
        me_prod = client.get("/api/auth/me")
        assert me_prod.status_code == 200
        assert me_prod.json()["dev_role_switcher_enabled"] is False
        assert me_prod.json()["role"] == "admin"

        # 전환 API 비활성화 (404)
        assert client.post("/api/auth/dev/role", json={"role": "viewer"}).status_code == 404

        # 쿠키/헤더로 역할 변조 시도해도 무시됨
        client.cookies.set("assetmanager_dev_role", "viewer")
        assert client.get("/api/auth/me", headers={"X-Dev-Role": "viewer"}).json()["role"] == "admin"
        assert client.get("/api/v1/system/tasks/status", headers={"X-Dev-Role": "viewer"}).status_code == 200

    # 2. APP_ENV=development + dev_auth_bypass=False -> 비활성화
    dev_no_bypass_cfg = AuthConfig(dev_auth_bypass=False)
    with _with_auth_env(monkeypatch, app_env="development", auth_config=dev_no_bypass_cfg) as client:
        assert client.get("/api/auth/me").json()["dev_role_switcher_enabled"] is False
        assert client.post("/api/auth/dev/role", json={"role": "viewer"}).status_code == 404
