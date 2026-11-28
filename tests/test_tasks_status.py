# -*- coding: utf-8 -*-
"""BackgroundTaskManager 상태 관리 및 /api/v1/system/tasks/status 라우터 단위 테스트입니다."""

import datetime
from unittest.mock import AsyncMock, patch
import pytest
from fastapi.testclient import TestClient

from src.backend.main import app
from src.backend.market import FakeMarketAdapter, MarketDataProvider
from src.backend.tasks import BackgroundTaskManager


@pytest.fixture
def manager():
    return BackgroundTaskManager()


def test_task_manager_initial_status(manager):
    """기본 초기 상태가 정상적으로 구성되어 있는지 검증합니다."""
    status = manager.get_task_status()
    assert "price_update" in status
    assert "db_backup" in status
    assert "stock_sync" in status
    assert "exchange_rate_update" in status
    assert status["exchange_rate_update"]["status"] == "pending"


@pytest.mark.asyncio
async def test_price_update_loop_records_success(db_session, fake_market_provider):
    """시세 업데이트 성공 시 상태 레지스트리에 성공 상태가 기록되는지 검증합니다."""
    manager = BackgroundTaskManager(provider_factory=lambda db: fake_market_provider)
    manager._running = True
    sleep_calls = 0

    async def mock_sleep(seconds):
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls >= 2:
            manager._running = False

    with patch("src.backend.tasks.SessionLocal", return_value=db_session), \
         patch.object(db_session, "close"), \
         patch("asyncio.sleep", side_effect=mock_sleep):
        await manager._price_update_loop()

    status = manager.get_task_status()
    assert status["price_update"]["status"] == "success"
    assert status["price_update"]["last_success"] is not None
    assert status["price_update"]["last_error"] is None


@pytest.mark.asyncio
async def test_price_update_loop_records_error(db_session):
    """시세 업데이트 중 예외 발생 시 상태 레지스트리에 에러가 기록되는지 검증합니다."""
    failing_provider = MarketDataProvider(db=db_session)
    failing_provider.refresh_all_market_prices = AsyncMock(side_effect=ValueError("시세 업데이트 실패"))
    manager = BackgroundTaskManager(provider_factory=lambda db: failing_provider)
    manager._running = True
    sleep_calls = 0

    async def mock_sleep(seconds):
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls >= 2:
            manager._running = False

    with patch("src.backend.tasks.SessionLocal", return_value=db_session), \
         patch.object(db_session, "close"), \
         patch("asyncio.sleep", side_effect=mock_sleep):
        await manager._price_update_loop()

    status = manager.get_task_status()
    assert status["price_update"]["status"] == "failed"
    assert status["price_update"]["last_error"] == "시세 업데이트 실패"
    assert status["price_update"]["last_error_time"] is not None


@pytest.mark.asyncio
async def test_exchange_rate_update_records_status_on_fetch(db_session):
    """환율 수집 성공 및 실패 시 BackgroundTaskManager에 상태가 기록되는지 검증합니다."""
    now_kst_930am = datetime.datetime(2026, 7, 20, 9, 30, 0)

    # 1. 환율 수집 성공 시
    kr_adapter_ok = FakeMarketAdapter()
    kr_adapter_ok.set_exchange_rate(1380.0, sell_currency="USD", buy_currency="KRW")
    provider_ok = MarketDataProvider(db=db_session, kr_adapter=kr_adapter_ok)
    mgr_ok = BackgroundTaskManager()

    await provider_ok.refresh_all_market_prices(
        is_manual=False,
        now=now_kst_930am,
        task_manager=mgr_ok,
    )
    assert mgr_ok.get_task_status()["exchange_rate_update"]["status"] == "success"

    # 2. 환율 수집 실패(None) 시 -> error 상태 기록
    kr_adapter_fail = FakeMarketAdapter()
    kr_adapter_fail.get_exchange_rate = AsyncMock(return_value=None)
    provider_fail = MarketDataProvider(db=db_session, kr_adapter=kr_adapter_fail)
    mgr_fail = BackgroundTaskManager()

    await provider_fail.refresh_all_market_prices(
        is_manual=False,
        now=datetime.datetime(2026, 7, 21, 9, 30, 0),
        task_manager=mgr_fail,
    )
    status_fail = mgr_fail.get_task_status()["exchange_rate_update"]
    assert status_fail["status"] == "failed"
    assert status_fail["last_error"] is not None


def test_task_status_api_endpoint():
    """GET /api/v1/system/tasks/status 엔드포인트가 200 OK와 상태 정보를 반환하는지 검증합니다."""
    client = TestClient(app)
    response = client.get("/api/v1/system/tasks/status")
    assert response.status_code == 200
    data = response.json()
    assert "price_update" in data
    assert "db_backup" in data
    assert "stock_sync" in data
    assert "exchange_rate_update" in data
