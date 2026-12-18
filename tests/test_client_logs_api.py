# -*- coding: utf-8 -*-
"""클라이언트(PWA) 로그 수집 API 및 시스템 로그 뷰어 통합 테스트 모듈입니다."""

from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.services.auth_service import create_auth_session, get_auth_settings


def _build_prod_auth_config() -> AuthConfig:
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
    )


@contextmanager
def _with_prod_auth(monkeypatch, auth_config: AuthConfig):
    """운영 인증 환경을 시뮬레이션하는 컨텍스트 매니저입니다."""
    monkeypatch.setenv("APP_ENV", "production")
    app.dependency_overrides[get_auth_settings] = lambda: auth_config
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)


def _create_admin_and_viewer_sessions(db_session) -> tuple[str, str]:
    """테스트용 admin 및 viewer 세션 토큰 쌍을 생성합니다."""
    admin_token, _ = create_auth_session(
        db=db_session,
        email="admin@example.com",
        name="관리자",
        picture=None,
        ttl_days=30,
    )
    viewer_token, _ = create_auth_session(
        db=db_session,
        email="viewer@example.com",
        name="가족 뷰어",
        picture=None,
        ttl_days=30,
    )
    return admin_token, viewer_token


@pytest.fixture
def mock_client_logs_dir(tmp_path, monkeypatch) -> Path:
    """클라이언트 로그 및 시스템 로그 조회가 동일한 임시 디렉터리를 바라보도록 격리합니다."""
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    from src.backend.routers import system
    from src.backend.services import client_log_service

    monkeypatch.setattr(system, "LOGS_DIR", logs_dir.resolve())
    monkeypatch.setattr(system, "ALLOWED_LOG_DIRS", [logs_dir.resolve()])
    monkeypatch.setattr(client_log_service, "DEFAULT_LOGS_DIR", logs_dir.resolve(), raising=False)
    return logs_dir


def test_post_client_logs_requires_auth_and_allows_admin_and_viewer(
    db_session, monkeypatch, mock_client_logs_dir
):
    """미인증 요청은 401로 차단하고, 로그인된 admin/viewer의 배치 전송은 202를 반환합니다."""
    auth_cfg = _build_prod_auth_config()
    admin_token, viewer_token = _create_admin_and_viewer_sessions(db_session)

    sample_payload = {
        "entries": [
            {
                "level": "ERROR",
                "device_type": "mobile",
                "display_mode": "pwa",
                "app_version": "1.2.3",
                "category": "runtime",
                "path": "/dashboard",
                "message": "Uncaught TypeError",
                "detail": "at Dashboard.jsx:42",
            }
        ]
    }

    with _with_prod_auth(monkeypatch, auth_cfg) as client:
        # 1. 미인증 요청 -> 401 Unauthorized
        unauth_resp = client.post("/api/client-logs", json=sample_payload)
        assert unauth_resp.status_code == 401

        # 2. admin 요청 -> 202 Accepted 및 수용 건수 반환
        client.cookies.set("assetmanager_session", admin_token)
        admin_resp = client.post("/api/client-logs", json=sample_payload)
        assert admin_resp.status_code == 202
        assert admin_resp.json()["accepted"] == 1

        # 3. viewer 요청 -> 202 Accepted, 단 시스템 로그 조회는 여전히 403 Forbidden
        client.cookies.set("assetmanager_session", viewer_token)
        viewer_resp = client.post("/api/client-logs", json=sample_payload)
        assert viewer_resp.status_code == 202
        assert viewer_resp.json()["accepted"] == 1

        assert client.get("/api/v1/system/logs/files").status_code == 403
        assert client.get("/api/v1/system/logs/content?log_type=client").status_code == 403


def test_post_client_logs_validates_batch_size_fields_and_levels(
    client: TestClient, mock_client_logs_dir
):
    """배치 50건 초과, 필드 길이 초과, 허용되지 않은 로그 레벨을 422로 거부합니다."""
    base_entry = {
        "level": "warn",
        "message": "Slow network detected",
    }

    # 소문자 레벨 정규화 허용
    ok_resp = client.post("/api/client-logs", json={"entries": [base_entry]})
    assert ok_resp.status_code == 202
    assert ok_resp.json()["accepted"] == 1

    # 빈 배치 거부
    assert client.post("/api/client-logs", json={"entries": []}).status_code == 422

    # 51건 초과 배치 거부
    too_many = {"entries": [base_entry for _ in range(51)]}
    assert client.post("/api/client-logs", json=too_many).status_code == 422

    # 허용되지 않은 레벨 거부
    bad_level = {"entries": [{"level": "DEBUG", "message": "verbose"}]}
    assert client.post("/api/client-logs", json=bad_level).status_code == 422

    # 메시지 최대 길이(500자) 초과 거부
    too_long_msg = {"entries": [{"level": "ERROR", "message": "x" * 501}]}
    assert client.post("/api/client-logs", json=too_long_msg).status_code == 422

    # 상세 정보 최대 길이(2,000자) 초과 거부
    too_long_detail = {
        "entries": [{"level": "ERROR", "message": "err", "detail": "d" * 2001}]
    }
    assert client.post("/api/client-logs", json=too_long_detail).status_code == 422

    # 전체 페이로드 크기(256KB) 초과 거부
    oversized_body = '{"entries": [{"level": "INFO", "message": "' + ("a" * (260 * 1024)) + '"}]}'
    oversized_resp = client.post(
        "/api/client-logs",
        content=oversized_body,
        headers={"Content-Type": "application/json"},
    )
    assert oversized_resp.status_code == 413


def test_post_client_logs_rate_limits_excessive_requests(
    client: TestClient, monkeypatch, mock_client_logs_dir
):
    """사용자/IP 기준 슬라이딩 윈도우 Rate Limit 초과 시 429 Too Many Requests를 반환합니다."""
    from src.backend.routers import client_logs as client_logs_router
    from src.backend.services.client_log_service import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)
    monkeypatch.setattr(client_logs_router, "rate_limiter", limiter)

    payload = {"entries": [{"level": "INFO", "message": "heartbeat"}]}
    for _ in range(3):
        resp = client.post("/api/client-logs", json=payload)
        assert resp.status_code == 202

    blocked_resp = client.post("/api/client-logs", json=payload)
    assert blocked_resp.status_code == 429


def test_post_client_logs_writes_structured_single_line_and_integrates_with_system_logs(
    db_session, monkeypatch, mock_client_logs_dir
):
    """세션 email/role 결합, 개행 인젝션 정규화(1건=1라인), system logs 조회(log_type=client) 통합을 검증합니다."""
    auth_cfg = _build_prod_auth_config()
    admin_token, viewer_token = _create_admin_and_viewer_sessions(db_session)

    with _with_prod_auth(monkeypatch, auth_cfg) as client:
        # viewer가 개행·제어문자가 섞인 ERROR 로그 전송
        client.cookies.set("assetmanager_session", viewer_token)
        resp = client.post(
            "/api/client-logs",
            json={
                "entries": [
                    {
                        "level": "ERROR",
                        "device_type": "mobile",
                        "display_mode": "pwa",
                        "app_version": "2.0.1",
                        "category": "api",
                        "path": "/dashboard",
                        "message": "Fetch failed\nFAKE_INJECTED_LINE",
                        "detail": "500 Internal\r\n\x00Error",
                    },
                    {
                        "level": "INFO",
                        "device_type": "pc",
                        "display_mode": "browser",
                        "app_version": "2.0.1",
                        "category": "pwa",
                        "path": "/assets",
                        "message": "Online restored",
                    },
                ]
            },
        )
        assert resp.status_code == 202

        # 파일이 생성되고 정확히 2줄만 기록되었는지 확인 (인젝션 방지)
        log_file = mock_client_logs_dir / "client-pwa.log"
        assert log_file.exists()
        raw_lines = log_file.read_text(encoding="utf-8").splitlines()
        assert len(raw_lines) == 2

        first_line = raw_lines[0]
        assert "| ERROR |" in first_line
        assert "[mobile/pwa]" in first_line
        assert "[viewer@example.com(viewer)]" in first_line
        assert "[2.0.1]" in first_line
        assert "[api]" in first_line
        assert "/dashboard" in first_line
        assert "Fetch failed FAKE_INJECTED_LINE" in first_line
        assert "500 Internal Error" in first_line

        # admin이 시스템 로그 목록 및 log_type=client로 조회·필터링
        client.cookies.set("assetmanager_session", admin_token)
        files_resp = client.get("/api/v1/system/logs/files")
        assert files_resp.status_code == 200
        assert any(item["name"] == "client-pwa.log" for item in files_resp.json())

        content_resp = client.get("/api/v1/system/logs/content?log_type=client")
        assert content_resp.status_code == 200
        content_data = content_resp.json()
        assert content_data["filename"] == "client-pwa.log"
        assert content_data["total_lines"] == 2

        err_resp = client.get(
            "/api/v1/system/logs/content?log_type=client&level=ERROR&keyword=viewer@example.com"
        )
        assert err_resp.status_code == 200
        assert err_resp.json()["total_lines"] == 1
        assert "Fetch failed FAKE_INJECTED_LINE" in err_resp.json()["lines"][0]


def test_client_log_rotation_and_windows_permission_error_fallback(
    tmp_path, monkeypatch
):
    """크기 기반 로테이션(최대 백업 수 유지) 및 Windows PermissionError 폴백을 검증합니다."""
    from src.backend.schemas.client_logs import ClientLogEntry
    from src.backend.services.auth_service import AuthContext
    from src.backend.services.client_log_service import write_client_logs

    logs_dir = tmp_path / "rot_logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    auth_ctx = AuthContext(authenticated=True, email="admin@example.com", role="admin")
    entry = ClientLogEntry(
        level="INFO",
        device_type="pc",
        display_mode="browser",
        app_version="1.0.0",
        category="runtime",
        path="/",
        message="Rotation test payload line",
        detail="detail",
    )

    # 작은 max_bytes로 여러 번 기록해 로테이션 발생
    for _ in range(8):
        write_client_logs(
            [entry],
            auth_ctx=auth_ctx,
            log_dir=logs_dir,
            max_bytes=180,
            backup_count=3,
        )

    assert (logs_dir / "client-pwa.log").exists()
    assert (logs_dir / "client-pwa.log.1").exists()
    assert not (logs_dir / "client-pwa.log.4").exists()

    # Windows 파일 잠금(PermissionError) 시뮬레이션 시 예외 없이 안전하게 폴백
    def raise_permission_error(self, target):
        raise PermissionError("WinError 32: file in use")

    monkeypatch.setattr(Path, "replace", raise_permission_error)
    write_client_logs(
        [entry],
        auth_ctx=auth_ctx,
        log_dir=logs_dir,
        max_bytes=10,
        backup_count=3,
    )
    assert (logs_dir / "client-pwa.log").exists()


def test_client_logs_endpoint_does_not_use_sqlite_db_session():
    """클라이언트 로그 수집 라우터가 SQLAlchemy DB 세션을 주입받거나 사용하지 않음을 검증합니다."""
    import inspect
    from src.backend.routers.client_logs import ingest_client_logs

    sig = inspect.signature(ingest_client_logs)
    assert "db" not in sig.parameters
    for param in sig.parameters.values():
        assert "Session" not in str(param.annotation)
