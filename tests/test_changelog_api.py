# -*- coding: utf-8 -*-
"""Changelog 조회 API 및 파서 통합 테스트 모듈입니다."""

from contextlib import contextmanager
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.services import changelog_service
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


def _use_changelog_file(monkeypatch, path: Path) -> None:
    """테스트용 CHANGELOG.md 경로를 지정하고 서비스 인메모리 캐시를 초기화합니다."""
    monkeypatch.setattr(changelog_service, "DEFAULT_CHANGELOG_PATH", path)
    changelog_service.clear_changelog_cache()


def test_get_changelog_requires_auth_and_allows_admin_and_viewer(
    db_session, monkeypatch, tmp_path
):
    """미인증 요청은 401로 차단하고, 로그인된 admin/viewer는 200 OK와 스키마를 반환합니다."""
    changelog_file = tmp_path / "CHANGELOG.md"
    changelog_file.write_text(
        "# Changelog\n\n## [2.16.0] - 2026-12-19\n\n### Added\n- **기능 추가**\n  - 상세 설명\n",
        encoding="utf-8",
    )
    _use_changelog_file(monkeypatch, changelog_file)

    auth_cfg = _build_prod_auth_config()
    admin_token, viewer_token = _create_admin_and_viewer_sessions(db_session)

    with _with_prod_auth(monkeypatch, auth_cfg) as client:
        unauth_resp = client.get("/api/changelog")
        assert unauth_resp.status_code == 401

        client.cookies.set("assetmanager_session", admin_token)
        admin_resp = client.get("/api/changelog")
        assert admin_resp.status_code == 200
        admin_data = admin_resp.json()
        assert admin_data["current_version"] == "2.16.0"
        assert isinstance(admin_data["releases"], list)

        client.cookies.set("assetmanager_session", viewer_token)
        viewer_resp = client.get("/api/changelog")
        assert viewer_resp.status_code == 200
        assert viewer_resp.json() == admin_data


def test_get_changelog_parses_sections_hierarchy_and_is_latest(
    db_session, monkeypatch, tmp_path
):
    """5개 섹션 타입, 상위 항목-하위 불릿 계층 및 최신 릴리즈 플래그를 정확히 파싱합니다."""
    changelog_file = tmp_path / "CHANGELOG.md"
    changelog_file.write_text(
        """# Changelog

---

## [2.17.0] - 2026-12-20

### Added
- **새 기능 A**
  - 세부 구현 1
  - 세부 구현 2

### Changed
- **기존 동작 변경**
  - 변경 내용

### Fixed
- **버그 수정**

### Improved
- **성능 개선**
  - 응답 속도 향상

### Removed
- **구버전 API 제거**
  - 레거시 엔드포인트 삭제

---

## [2.16.0] - 2026-12-19

### Added
- **이전 기능**
  - 이전 상세
""",
        encoding="utf-8",
    )
    _use_changelog_file(monkeypatch, changelog_file)

    auth_cfg = _build_prod_auth_config()
    admin_token, _ = _create_admin_and_viewer_sessions(db_session)

    with _with_prod_auth(monkeypatch, auth_cfg) as client:
        client.cookies.set("assetmanager_session", admin_token)
        resp = client.get("/api/changelog")
        assert resp.status_code == 200
        data = resp.json()

    assert data["current_version"] == "2.17.0"
    assert len(data["releases"]) == 2

    latest = data["releases"][0]
    assert latest["version"] == "2.17.0"
    assert latest["date"] == "2026-12-20"
    assert latest["is_latest"] is True
    assert [sec["type"] for sec in latest["sections"]] == [
        "Added",
        "Changed",
        "Fixed",
        "Improved",
        "Removed",
    ]
    assert latest["sections"][0]["items"] == [
        {"title": "**새 기능 A**", "details": ["세부 구현 1", "세부 구현 2"]}
    ]
    assert latest["sections"][2]["items"] == [
        {"title": "**버그 수정**", "details": []}
    ]

    older = data["releases"][1]
    assert older["version"] == "2.16.0"
    assert older["is_latest"] is False
    assert older["sections"][0]["items"] == [
        {"title": "**이전 기능**", "details": ["이전 상세"]}
    ]


def test_get_changelog_strips_internal_relative_links_and_keeps_external_links(
    db_session, monkeypatch, tmp_path
):
    """내부 상대 경로 링크는 제거/정제하고 외부 https:// 링크는 유지합니다."""
    changelog_file = tmp_path / "CHANGELOG.md"
    changelog_file.write_text(
        """# Changelog

## [2.16.0] - 2026-12-19

### Added
- **클라이언트 로그 수집** ([상세 스펙](.backlog/done/collect-client-pwa-logs/spec.md))
  - 자세한 내용은 [가이드](docs/guides/logging.md) 및 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/) 참조
""",
        encoding="utf-8",
    )
    _use_changelog_file(monkeypatch, changelog_file)

    auth_cfg = _build_prod_auth_config()
    admin_token, _ = _create_admin_and_viewer_sessions(db_session)

    with _with_prod_auth(monkeypatch, auth_cfg) as client:
        client.cookies.set("assetmanager_session", admin_token)
        resp = client.get("/api/changelog")
        assert resp.status_code == 200
        item = resp.json()["releases"][0]["sections"][0]["items"][0]

    assert item["title"] == "**클라이언트 로그 수집**"
    assert ".backlog" not in item["title"]
    assert item["details"] == [
        "자세한 내용은 가이드 및 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/) 참조"
    ]


def test_get_changelog_uses_mtime_cache_and_invalidates_on_change(
    db_session, monkeypatch, tmp_path
):
    """mtime이 동일하면 캐시를 재사용하고, mtime이 변경되면 최신 파일 내용으로 갱신합니다."""
    changelog_file = tmp_path / "CHANGELOG.md"
    changelog_file.write_text(
        "## [2.16.0] - 2026-12-19\n\n### Added\n- **초기 버전**\n",
        encoding="utf-8",
    )
    initial_stat = changelog_file.stat()
    _use_changelog_file(monkeypatch, changelog_file)

    auth_cfg = _build_prod_auth_config()
    admin_token, _ = _create_admin_and_viewer_sessions(db_session)

    with _with_prod_auth(monkeypatch, auth_cfg) as client:
        client.cookies.set("assetmanager_session", admin_token)

        first_resp = client.get("/api/changelog")
        assert first_resp.status_code == 200
        assert first_resp.json()["current_version"] == "2.16.0"

        # 파일 내용을 바꾸되 mtime을 동일하게 유지하면 캐시 히트
        changelog_file.write_text(
            "## [2.17.0] - 2026-12-20\n\n### Added\n- **수정 버전**\n",
            encoding="utf-8",
        )
        os.utime(changelog_file, ns=(initial_stat.st_atime_ns, initial_stat.st_mtime_ns))

        cached_resp = client.get("/api/changelog")
        assert cached_resp.status_code == 200
        assert cached_resp.json()["current_version"] == "2.16.0"

        # mtime을 변경하면 캐시 무효화 후 최신 내용 반영
        os.utime(
            changelog_file,
            ns=(initial_stat.st_atime_ns, initial_stat.st_mtime_ns + 1_000_000_000),
        )

        refreshed_resp = client.get("/api/changelog")
        assert refreshed_resp.status_code == 200
        assert refreshed_resp.json()["current_version"] == "2.17.0"


def test_get_changelog_returns_empty_releases_when_missing_or_empty(
    db_session, monkeypatch, tmp_path
):
    """CHANGELOG.md 파일이 없거나 비어 있어도 500 오류 없이 releases: []를 반환합니다."""
    missing_file = tmp_path / "NON_EXISTENT_CHANGELOG.md"
    _use_changelog_file(monkeypatch, missing_file)

    auth_cfg = _build_prod_auth_config()
    admin_token, _ = _create_admin_and_viewer_sessions(db_session)

    with _with_prod_auth(monkeypatch, auth_cfg) as client:
        client.cookies.set("assetmanager_session", admin_token)

        missing_resp = client.get("/api/changelog")
        assert missing_resp.status_code == 200
        assert missing_resp.json() == {"current_version": "", "releases": []}

        empty_file = tmp_path / "EMPTY_CHANGELOG.md"
        empty_file.write_text("", encoding="utf-8")
        monkeypatch.setattr(changelog_service, "DEFAULT_CHANGELOG_PATH", empty_file)

        empty_resp = client.get("/api/changelog")
        assert empty_resp.status_code == 200
        assert empty_resp.json() == {"current_version": "", "releases": []}



