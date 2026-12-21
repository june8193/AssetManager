# -*- coding: utf-8 -*-
"""settings.toml 설정 조회, 검증, 저장 및 백업 복원 API에 대한 TDD 단위/통합 테스트 모듈입니다."""

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from src.backend.config import get_settings
from src.backend.main import app
from src.kiwoom.auth import KiwoomAuthManager


SAMPLE_TOML_CONTENT = """# 키움증권 REST API 서비스 URL
base_url = "https://api.kiwoom.com"
ws_url = "wss://api.kiwoom.com/ws"

# 데이터베이스 설정
[database]
url = "sqlite:///./src/dev_assets.db"

# 증권사 계좌 정보 목록 (여러 계정 등록 가능)
[[accounts]]
broker = "키움증권"                # 증권사 명칭
account = "5526-9093"             # 계좌 번호
app_key = "SAMPLE_APP_KEY"        # 발급받은 APP KEY
secret_key = "SAMPLE_SECRET_KEY"   # 발급받은 SECRET KEY

# 데이터베이스 자동 백업 설정
[backup]
interval_hours = 24    # 백업 주기 (단위: 시간)
path = "./backups"     # 백업 파일이 저장될 상대/절대 경로
max_files = 7           # 보관할 최대 백업 파일 개수

# 텔레그램 봇 연동 설정
[telegram]
bot_token = "123456:SAMPLE_TELEGRAM_TOKEN"
allowed_user_ids = [123456789]
enabled = false
storage_dir = "./storage"

# 네이버 뉴스 검색 API 연동 설정
[naver]
client_id = "SAMPLE_NAVER_CLIENT_ID"
client_secret = "SAMPLE_NAVER_CLIENT_SECRET"
"""


@pytest.fixture
def isolated_settings_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """임시 settings.toml 및 백업 경로를 설정하여 실제 설정 파일과 격리하는 픽스처입니다."""
    temp_settings = tmp_path / "settings.toml"
    temp_settings.write_text(SAMPLE_TOML_CONTENT, encoding="utf-8")
    monkeypatch.setenv("SETTINGS_PATH", str(temp_settings))

    # 테스트 전후 캐시 리셋
    get_settings(str(temp_settings), reload=True)
    KiwoomAuthManager._instance = None

    yield temp_settings

    # 정리 후 캐시 리셋
    KiwoomAuthManager._instance = None


def test_get_settings_success(client: TestClient, isolated_settings_env: Path):
    """GET /api/v1/system/settings 호출 시 구조화 데이터 및 평문 토큰/원문을 정상 반환하는지 테스트합니다."""
    response = client.get("/api/v1/system/settings")
    assert response.status_code == 200
    data = response.json()

    # 필수 최상위 키 검증
    assert "settings" in data
    assert "raw_toml" in data
    assert "has_backup" in data
    assert "backup_modified_at" in data

    # 초기 상태에서는 백업이 없음
    assert data["has_backup"] is False
    assert data["backup_modified_at"] is None

    # 마스킹 없는 평문 확인
    settings = data["settings"]
    assert settings["base_url"] == "https://api.kiwoom.com"
    assert settings["accounts"][0]["app_key"] == "SAMPLE_APP_KEY"
    assert settings["accounts"][0]["secret_key"] == "SAMPLE_SECRET_KEY"
    assert settings["telegram"]["bot_token"] == "123456:SAMPLE_TELEGRAM_TOKEN"
    assert settings["naver"]["client_secret"] == "SAMPLE_NAVER_CLIENT_SECRET"

    # raw_toml 원문에 한글 주석 포함 여부 확인
    assert "# 키움증권 REST API 서비스 URL" in data["raw_toml"]


def test_put_settings_form_mode_preserves_comments_and_creates_backup(
    client: TestClient, isolated_settings_env: Path
):
    """Form 모드로 수정 시 한글 주석을 보존하면서 값을 변경하고 백업(.bak)을 생성하는지 테스트합니다."""
    # 1. 수정할 페이로드 준비
    get_res = client.get("/api/v1/system/settings")
    current = get_res.json()["settings"]
    current["base_url"] = "https://updated.kiwoom.com"
    current["backup"]["interval_hours"] = 12
    current["accounts"][0]["account"] = "9999-1111"
    # 새 계좌 하나 추가
    current["accounts"].append({
        "broker": "토스증권",
        "account": "1234-5678",
        "app_key": "TOSS_KEY",
        "secret_key": "TOSS_SECRET",
    })

    payload = {
        "mode": "form",
        "settings": current,
        "raw_toml": None,
    }

    # 2. PUT 호출
    put_res = client.put("/api/v1/system/settings", json=payload)
    assert put_res.status_code == 200
    data = put_res.json()

    # 백업 생성 확인
    assert data["has_backup"] is True
    assert data["backup_modified_at"] is not None

    bak_file = isolated_settings_env.with_name(f"{isolated_settings_env.name}.bak")
    assert bak_file.exists()
    bak_content = bak_file.read_text(encoding="utf-8")
    assert "https://api.kiwoom.com" in bak_content

    # 파일 변경 및 주석 보존 확인
    new_content = isolated_settings_env.read_text(encoding="utf-8")
    assert "https://updated.kiwoom.com" in new_content
    assert "interval_hours = 12" in new_content
    assert "# 키움증권 REST API 서비스 URL" in new_content
    assert "# 증권사 명칭" in new_content

    # 인메모리 캐시 갱신 확인
    cached = get_settings()
    assert cached.base_url == "https://updated.kiwoom.com"
    assert cached.backup.interval_hours == 12


def test_put_settings_raw_mode_success(client: TestClient, isolated_settings_env: Path):
    """Raw 모드로 TOML 원문 텍스트를 전달하여 성공적으로 저장하는지 테스트합니다."""
    raw_toml = SAMPLE_TOML_CONTENT.replace(
        "https://api.kiwoom.com", "https://raw-mode.kiwoom.com"
    )

    payload = {
        "mode": "raw",
        "settings": None,
        "raw_toml": raw_toml,
    }

    response = client.put("/api/v1/system/settings", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["settings"]["base_url"] == "https://raw-mode.kiwoom.com"
    assert "https://raw-mode.kiwoom.com" in data["raw_toml"]

    file_content = isolated_settings_env.read_text(encoding="utf-8")
    assert "https://raw-mode.kiwoom.com" in file_content

    # 메모리 캐시 갱신 확인
    assert get_settings().base_url == "https://raw-mode.kiwoom.com"


def test_put_settings_validation_errors(client: TestClient, isolated_settings_env: Path):
    """TOML 문법 오류, 필수 키 누락, 잘못된 범위 등 유효성 오류 시 400 및 파일 보존을 테스트합니다."""
    orig_content = isolated_settings_env.read_text(encoding="utf-8")

    # 1. Raw 모드: 문법 오류
    bad_raw_payload = {
        "mode": "raw",
        "raw_toml": "base_url = [invalid toml syntax",
    }
    res1 = client.put("/api/v1/system/settings", json=bad_raw_payload)
    assert res1.status_code == 400
    assert "TOML" in res1.json()["detail"] or "문법" in res1.json()["detail"]

    # 2. Form 모드: 필수 키 누락 (accounts 빈 리스트)
    get_res = client.get("/api/v1/system/settings")
    bad_form = get_res.json()["settings"]
    bad_form["accounts"] = []
    res2 = client.put("/api/v1/system/settings", json={"mode": "form", "settings": bad_form})
    assert res2.status_code == 400

    # 3. Form 모드: 범위 오류 (interval_hours < 1)
    bad_form2 = get_res.json()["settings"]
    bad_form2["backup"]["interval_hours"] = 0
    res3 = client.put("/api/v1/system/settings", json={"mode": "form", "settings": bad_form2})
    assert res3.status_code == 400

    # 4. Form 모드: telegram.allowed_user_ids 잘못된 문자열
    bad_form3 = get_res.json()["settings"]
    bad_form3["telegram"]["allowed_user_ids"] = ["invalid_number"]
    res4 = client.put("/api/v1/system/settings", json={"mode": "form", "settings": bad_form3})
    assert res4.status_code == 400

    # 검증 실패 후 파일 내용이 전혀 오염되지 않았는지 확인
    assert isolated_settings_env.read_text(encoding="utf-8") == orig_content


def test_restore_settings_success(client: TestClient, isolated_settings_env: Path):
    """백업 파일(.bak)이 존재할 때 정상 복원 및 메모리 갱신을 테스트합니다."""
    # 1. 먼저 PUT을 호출하여 원본 백업 생성 및 변경 적용
    get_res = client.get("/api/v1/system/settings")
    modified = get_res.json()["settings"]
    modified["base_url"] = "https://before-restore.kiwoom.com"
    client.put("/api/v1/system/settings", json={"mode": "form", "settings": modified})

    assert get_settings().base_url == "https://before-restore.kiwoom.com"

    # 2. POST /api/v1/system/settings/restore 호출
    restore_res = client.post("/api/v1/system/settings/restore")
    assert restore_res.status_code == 200
    data = restore_res.json()

    # 복원된 값 확인 (초기 base_url로 복원)
    assert data["settings"]["base_url"] == "https://api.kiwoom.com"
    assert isolated_settings_env.read_text(encoding="utf-8").startswith("# 키움증권")
    assert get_settings().base_url == "https://api.kiwoom.com"


def test_restore_settings_not_found(client: TestClient, isolated_settings_env: Path):
    """백업 파일이 없을 때 POST /api/v1/system/settings/restore 호출 시 404를 반환하는지 테스트합니다."""
    bak_file = isolated_settings_env.with_name(f"{isolated_settings_env.name}.bak")
    if bak_file.exists():
        bak_file.unlink()

    response = client.post("/api/v1/system/settings/restore")
    assert response.status_code == 404
    assert "백업" in response.json()["detail"]


def test_restore_settings_corrupted_backup(
    client: TestClient, isolated_settings_env: Path
):
    """손상된 백업 파일(.bak)로 복원 시도 시 400 에러를 반환하는지 테스트합니다."""
    bak_file = isolated_settings_env.with_name(f"{isolated_settings_env.name}.bak")
    bak_file.write_text("corrupted toml content [[[", encoding="utf-8")

    response = client.post("/api/v1/system/settings/restore")
    assert response.status_code == 400
    assert "유효성" in response.json()["detail"] or "TOML" in response.json()["detail"]


def test_put_settings_reduce_accounts(
    client: TestClient, isolated_settings_env: Path
):
    """계좌 목록을 추가했다가 다시 축소할 때 정상 반영되는지 테스트합니다."""
    # 1. 2개로 증가
    get_res = client.get("/api/v1/system/settings")
    settings = get_res.json()["settings"]
    settings["accounts"].append({
        "broker": "KB증권",
        "account": "1111-2222",
        "app_key": "KB_KEY",
        "secret_key": "KB_SECRET",
    })
    res1 = client.put(
        "/api/v1/system/settings", json={"mode": "form", "settings": settings}
    )
    assert res1.status_code == 200
    assert len(res1.json()["settings"]["accounts"]) == 2

    # 2. 1개로 축소
    settings["accounts"].pop()
    res2 = client.put(
        "/api/v1/system/settings", json={"mode": "form", "settings": settings}
    )
    assert res2.status_code == 200
    assert len(res2.json()["settings"]["accounts"]) == 1
    assert res2.json()["settings"]["accounts"][0]["broker"] == "키움증권"


AUTH_TOML_ADDON = """
# 인증 및 접근 제어 설정
[auth]
google_client_id = "test-client-id.apps.googleusercontent.com"
google_client_secret = "GOCSPX-super-secret-value-9876"
google_redirect_uri = "https://asset.example.com/api/auth/google/callback"
oauth_state_secret = "state-hmac-secret-value-5432"
admin_emails = ["Admin@Example.com", "owner@example.com"]
viewer_emails = ["viewer@example.com"]
mcp_api_key = "mcp-raw-secret-token-1234"
dev_auth_bypass = false
"""


def test_get_settings_includes_auth_status_and_masks_secrets(
    client: TestClient, isolated_settings_env: Path
):
    """GET /api/v1/system/settings가 [auth] 상태와 마스킹된 시크릿을 반환하고 원문을 노출하지 않는지 검증합니다."""
    isolated_settings_env.write_text(
        SAMPLE_TOML_CONTENT + AUTH_TOML_ADDON, encoding="utf-8"
    )
    get_settings(str(isolated_settings_env), reload=True)

    response = client.get("/api/v1/system/settings")
    assert response.status_code == 200
    data = response.json()

    auth_info = data["settings"]["auth"]
    assert auth_info["oauth_configured"] is True
    assert auth_info["google_client_id"] == "test-client-id.apps.googleusercontent.com"
    assert auth_info["google_client_secret_masked"] == "****9876"
    assert auth_info["mcp_api_key_configured"] is True
    assert auth_info["mcp_api_key_masked"] == "****1234"
    assert auth_info["admin_emails"] == ["admin@example.com", "owner@example.com"]
    assert auth_info["viewer_emails"] == ["viewer@example.com"]

    # 비밀키 원문이 응답 JSON 및 raw_toml 어디에도 노출되지 않아야 함
    serialized = response.text
    assert "GOCSPX-super-secret-value-9876" not in serialized
    assert "state-hmac-secret-value-5432" not in serialized
    assert "mcp-raw-secret-token-1234" not in serialized


def test_update_auth_whitelist_preserves_toml_blocks_admin_self_lockout_and_revokes_removed_sessions(
    client: TestClient, db_session, isolated_settings_env: Path, monkeypatch: pytest.MonkeyPatch
):
    """화이트리스트 수정 시 기존 설정/주석 보존, 본인 삭제 400 차단, 제거된 이메일 세션 즉시 폐기를 검증합니다."""
    from src.backend.models import AuthSession
    from src.backend.services.auth_service import create_auth_session

    isolated_settings_env.write_text(
        SAMPLE_TOML_CONTENT + AUTH_TOML_ADDON, encoding="utf-8"
    )
    settings_obj = get_settings(str(isolated_settings_env), reload=True)
    monkeypatch.setenv("APP_ENV", "production")

    # 각 사용자별 활성 세션 생성
    admin_token, _ = create_auth_session(
        db_session, email="admin@example.com", name="Admin", picture=None
    )
    removed_admin_token, removed_admin_row = create_auth_session(
        db_session, email="owner@example.com", name="Owner", picture=None
    )
    removed_viewer_token, removed_viewer_row = create_auth_session(
        db_session, email="viewer@example.com", name="Viewer", picture=None
    )

    client.cookies.set(settings_obj.auth.session_cookie_name, admin_token)

    # 1. 본인(admin@example.com)을 admin_emails에서 제거 시도 -> 400 자가 잠금 방지
    lockout_res = client.put(
        "/api/v1/system/settings/auth-whitelist",
        json={
            "admin_emails": ["owner@example.com"],
            "viewer_emails": ["viewer@example.com"],
        },
    )
    assert lockout_res.status_code == 400
    assert "본인" in lockout_res.json()["detail"]

    # 2. owner@example.com과 viewer@example.com을 제거하고 new-viewer@example.com 추가 -> 200
    ok_res = client.put(
        "/api/v1/system/settings/auth-whitelist",
        json={
            "admin_emails": ["admin@example.com"],
            "viewer_emails": ["new-viewer@example.com"],
        },
    )
    assert ok_res.status_code == 200
    auth_info = ok_res.json()["settings"]["auth"]
    assert auth_info["admin_emails"] == ["admin@example.com"]
    assert auth_info["viewer_emails"] == ["new-viewer@example.com"]

    # 기존 settings.toml 주석, 타 섹션 및 [auth] 비밀키 원문 보존 확인
    saved_text = isolated_settings_env.read_text(encoding="utf-8")
    assert "# 키움증권 REST API 서비스 URL" in saved_text
    assert "# 데이터베이스 자동 백업 설정" in saved_text
    assert 'bot_token = "123456:SAMPLE_TELEGRAM_TOKEN"' in saved_text
    assert 'client_secret = "SAMPLE_NAVER_CLIENT_SECRET"' in saved_text
    assert 'google_client_secret = "GOCSPX-super-secret-value-9876"' in saved_text
    assert 'mcp_api_key = "mcp-raw-secret-token-1234"' in saved_text

    # 제거된 이메일의 활성 세션은 즉시 revoked_at이 설정되고, 본인 세션은 유지됨
    db_session.expire_all()
    assert db_session.get(AuthSession, removed_admin_row.id).revoked_at is not None
    assert db_session.get(AuthSession, removed_viewer_row.id).revoked_at is not None

    # 유지된 admin 세션으로 재요청 가능
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["authenticated"] is True

    # 폐기된 토큰으로는 인증 실패
    client.cookies.set(settings_obj.auth.session_cookie_name, removed_viewer_token)
    denied_res = client.get("/api/auth/me")
    assert denied_res.json()["authenticated"] is False


def test_rotate_mcp_api_key_persists_returns_once_and_invalidates_previous_key(
    client: TestClient, isolated_settings_env: Path
):
    """MCP API Key 발급/재발급 시 1회 원문 반환, settings.toml 저장, 기존 키 즉시 무효화를 검증합니다."""
    isolated_settings_env.write_text(
        SAMPLE_TOML_CONTENT + AUTH_TOML_ADDON, encoding="utf-8"
    )
    get_settings(str(isolated_settings_env), reload=True)

    def _post_mcp_initialize(mcp_client: TestClient, token: str):
        return mcp_client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0.0"},
                },
            },
        )

    # 1. 기존 키로 /mcp Bearer 인증 성공 확인
    old_key = "mcp-raw-secret-token-1234"
    with TestClient(app) as mcp_client:
        assert _post_mcp_initialize(mcp_client, old_key).status_code == 200

    # 2. Admin이 MCP API Key 재발급 호출
    rotate_res = client.post("/api/v1/system/settings/mcp-api-key")
    assert rotate_res.status_code == 200
    rotate_data = rotate_res.json()
    new_key = rotate_data["mcp_api_key"]
    assert isinstance(new_key, str) and len(new_key) >= 32
    assert new_key != old_key
    assert rotate_data["mcp_api_key_configured"] is True
    assert rotate_data["mcp_api_key_masked"] == f"****{new_key[-4:]}"

    # 3. 기존 키는 즉시 무효화되고 새 키는 /mcp에서 유효해야 함
    with TestClient(app) as mcp_client:
        assert _post_mcp_initialize(mcp_client, old_key).status_code == 401
        assert _post_mcp_initialize(mcp_client, new_key).status_code == 200

    # 4. settings.toml 기존 주석·섹션 보존 및 GET /settings에는 마스킹만 노출
    saved_text = isolated_settings_env.read_text(encoding="utf-8")
    assert "# 키움증권 REST API 서비스 URL" in saved_text
    assert f'mcp_api_key = "{new_key}"' in saved_text

    get_res = client.get("/api/v1/system/settings")
    assert get_res.status_code == 200
    assert new_key not in get_res.text
    assert get_res.json()["settings"]["auth"]["mcp_api_key_masked"] == f"****{new_key[-4:]}"




