# -*- coding: utf-8 -*-
"""E2E 격리 환경 심(DB URL, FakeMarketAdapter, 백그라운드 가드) 단위 테스트."""

from sqlalchemy.orm import Session

from src.backend import database, main
from src.backend.market.adapters.fake import FakeMarketAdapter
from src.backend.market.provider import create_default_market_provider


def test_load_database_url_respects_custom_env_when_not_pytest(monkeypatch):
    """pytest 모드가 아닐 때 ASSET_MANAGER_DB_URL이 최우선 적용되는지 검증합니다."""
    monkeypatch.setattr(database, "IS_TESTING", False)
    monkeypatch.setenv("APP_ENV", "e2e")
    monkeypatch.setenv("ASSET_MANAGER_DB_URL", "sqlite:///tmp/e2e_assets.db")

    assert database.load_database_url() == "sqlite:///tmp/e2e_assets.db"


def test_create_default_market_provider_uses_fake_adapter_when_env_set(
    db_session: Session,
    monkeypatch,
):
    """ASSET_MANAGER_MARKET_ADAPTER=fake일 때 FakeMarketAdapter가 주입되는지 검증합니다."""
    monkeypatch.setenv("ASSET_MANAGER_MARKET_ADAPTER", "fake")

    provider = create_default_market_provider(db_session)

    assert isinstance(provider.get_adapter("KR"), FakeMarketAdapter)
    assert isinstance(provider.get_adapter("US"), FakeMarketAdapter)


def test_e2e_env_disables_telegram_and_background_tasks(monkeypatch):
    """APP_ENV=e2e일 때 텔레그램 및 백그라운드 태스크 기동이 차단되는지 검증합니다."""
    from src.backend import config

    monkeypatch.setattr(config, "is_testing_env", lambda: False)
    monkeypatch.setenv("APP_ENV", "e2e")

    assert main.should_start_telegram() is False
    assert main.should_start_background_tasks() is False
