# -*- coding: utf-8 -*-
"""통합 설정(Settings) 로더 및 키움/백업 설정 주입 테스트 모듈입니다."""

import pytest

from src.backend.config import (
    AccountConfig,
    BackupConfig,
    DatabaseConfig,
    Settings,
    get_settings,
)
from src.kiwoom.auth import KiwoomAuthManager


def test_settings_load_from_toml_parses_all_sections_including_accounts(tmp_path, monkeypatch):
    """Settings.load_from_toml이 accounts 섹션을 포함해 settings.toml 전체를 파싱하는지 검증합니다."""
    settings_file = tmp_path / "custom_settings.toml"
    settings_file.write_text(
        """
base_url = "https://mock.kiwoom.com"
ws_url = "wss://mock.kiwoom.com"

[database]
url = "sqlite:///./data/custom.db"

[[accounts]]
broker = "키움증권"
account = "1234-5678"
app_key = "key_1"
secret_key = "secret_1"

[[accounts]]
broker = "키움증권"
account = "9999-0000"
app_key = "key_2"
secret_key = "secret_2"

[backup]
interval_hours = 12
path = "/tmp/my_backups"
max_files = 5

[telegram]
bot_token = "tg_token"
allowed_user_ids = [101, 202]
enabled = true
storage_dir = "./tg_store"

[naver]
client_id = "naver_id"
client_secret = "naver_secret"
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("SETTINGS_PATH", str(settings_file))

    loaded = Settings.load_from_toml()

    assert loaded.base_url == "https://mock.kiwoom.com"
    assert loaded.ws_url == "wss://mock.kiwoom.com"
    assert loaded.database.url == "sqlite:///./data/custom.db"
    assert len(loaded.accounts) == 2
    assert loaded.accounts[0] == AccountConfig(
        broker="키움증권",
        account="1234-5678",
        app_key="key_1",
        secret_key="secret_1",
    )
    assert loaded.accounts[1].account == "9999-0000"
    assert loaded.backup == BackupConfig(
        interval_hours=12,
        path="/tmp/my_backups",
        max_files=5,
    )
    assert loaded.telegram.bot_token == "tg_token"
    assert loaded.telegram.allowed_user_ids == [101, 202]
    assert loaded.telegram.enabled is True
    assert loaded.naver.client_id == "naver_id"


def test_settings_missing_file_returns_defaults_without_error(tmp_path, monkeypatch):
    """settings.toml 파일이 없어도 예외 없이 기본 Settings를 반환하는지 검증합니다."""
    missing_file = tmp_path / "nonexistent_settings.toml"
    monkeypatch.setenv("SETTINGS_PATH", str(missing_file))

    loaded = Settings.load_from_toml()

    assert loaded.base_url == "https://api.kiwoom.com"
    assert loaded.database.url == "sqlite:///./src/assets.db"
    assert loaded.accounts == []
    assert loaded.backup.path == "./backups"


def test_database_config_resolves_sqlite_path(tmp_path):
    """DatabaseConfig.get_sqlite_path가 상대/절대 SQLite URL을 Path로 해석하는지 검증합니다."""
    rel_cfg = DatabaseConfig(url="sqlite:///./src/custom_assets.db")
    rel_path = rel_cfg.get_sqlite_path(project_root=tmp_path)
    assert rel_path == (tmp_path / "src" / "custom_assets.db").resolve()

    abs_db = tmp_path / "abs_assets.db"
    abs_cfg = DatabaseConfig(url=f"sqlite:///{abs_db}")
    assert abs_cfg.get_sqlite_path(project_root=tmp_path) == abs_db

    mem_cfg = DatabaseConfig(url="sqlite:///:memory:")
    assert mem_cfg.get_sqlite_path(project_root=tmp_path) is None


def test_auth_manager_raises_value_error_if_urls_missing(tmp_path, monkeypatch):
    """KiwoomAuthManager에 base_url이 빈 Settings가 주입되면 ValueError를 발생하는지 확인합니다."""
    monkeypatch.setenv("SETTINGS_PATH", str(tmp_path / "missing.toml"))
    KiwoomAuthManager.reset()
    try:
        invalid_settings = Settings(
            base_url="",
            accounts=[AccountConfig(broker="키움증권", account="1234", app_key="k", secret_key="s")],
        )
        with pytest.raises(ValueError) as excinfo:
            manager = KiwoomAuthManager(settings=invalid_settings)
            _ = manager.base_url

        assert "base_url" in str(excinfo.value)
    finally:
        KiwoomAuthManager.reset()


def test_kiwoom_auth_manager_constructor_has_no_file_io_and_uses_injected_settings(tmp_path, monkeypatch):
    """settings.toml이 없는 환경에서도 KiwoomAuthManager가 생성자 파일 I/O 없이 주입된 Settings로 동작하는지 검증합니다."""
    missing_path = tmp_path / "does_not_exist.toml"
    monkeypatch.setenv("SETTINGS_PATH", str(missing_path))
    KiwoomAuthManager.reset()
    try:
        # 1. 인자 없이 생성해도 파일 I/O 예외가 발생하지 않아야 함
        bare_manager = KiwoomAuthManager()
        assert bare_manager is not None

        # 2. 주입된 Settings로 초기화 시 파일 없이도 계좌/URL 설정이 동작해야 함
        KiwoomAuthManager.reset()
        injected = Settings(
            base_url="https://injected.kiwoom.com",
            accounts=[
                AccountConfig(
                    broker="키움증권",
                    account="7777-8888",
                    app_key="inj_key",
                    secret_key="inj_secret",
                )
            ],
        )
        manager = KiwoomAuthManager(settings=injected)
        assert manager.base_url == "https://injected.kiwoom.com"
        assert manager.accounts_config == {
            "7777-8888": {"app_key": "inj_key", "secret_key": "inj_secret"}
        }
    finally:
        KiwoomAuthManager.reset()


def test_async_client_uses_injected_settings_without_file_io(tmp_path, monkeypatch):
    """settings.toml이 없어도 AsyncKiwoomClient가 생성자 I/O 없이 주입된 Settings로 동작하는지 검증합니다."""
    from src.kiwoom.client import AsyncKiwoomClient

    missing_path = tmp_path / "does_not_exist.toml"
    monkeypatch.setenv("SETTINGS_PATH", str(missing_path))

    injected = Settings(
        base_url="https://custom.kiwoom.com",
        accounts=[
            AccountConfig(
                broker="키움증권",
                account="1111-2222",
                app_key="k",
                secret_key="s",
            )
        ],
    )
    client = AsyncKiwoomClient(settings=injected)
    assert client.base_url == "https://custom.kiwoom.com"


def test_resolve_app_env_and_is_testing_env(monkeypatch):
    """단일 실행 환경 판별(is_testing_env, resolve_app_env)이 우선순위와 Fail-Closed 기본값을 준수하는지 검증합니다."""
    from src.backend import config

    # 명시적 APP_ENV는 최우선 적용
    for env_name in ("production", "development", "e2e"):
        monkeypatch.setenv("APP_ENV", f"  {env_name.upper()} ")
        assert config.resolve_app_env() == env_name

    # APP_ENV 미지정 시 pytest 환경이면 'pytest'
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setattr(config, "is_testing_env", lambda: True)
    assert config.resolve_app_env() == "pytest"

    # APP_ENV 미지정 및 비테스트 환경이면 Fail-Closed 'production'
    monkeypatch.setattr(config, "is_testing_env", lambda: False)
    assert config.resolve_app_env() == "production"

    # 알 수 없는 APP_ENV 값도 비테스트 환경에서는 'production'으로 수렴
    monkeypatch.setenv("APP_ENV", "staging")
    assert config.resolve_app_env() == "production"
