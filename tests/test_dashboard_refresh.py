from unittest.mock import AsyncMock
import pytest
from fastapi.testclient import TestClient

from src.backend.main import app
from src.backend.market import get_market_provider
from src.backend.routers import dashboard as dashboard_router

client = TestClient(app)


@pytest.mark.asyncio
async def test_dashboard_refresh_success(fake_market_provider):
    """최초 대시보드 시세 새로고침 요청 시 성공적으로 가격 업데이트가 수행되는지 검증합니다."""
    dashboard_router._last_manual_refresh_time = None
    mock_refresh = AsyncMock(return_value={"kr_updated": 1, "us_updated": 1, "skipped": False})
    fake_market_provider.refresh_all_market_prices = mock_refresh

    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        response = client.post("/api/dashboard/refresh")
    finally:
        app.dependency_overrides.pop(get_market_provider, None)

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "최신화되었습니다" in data["message"]
    mock_refresh.assert_called_once_with(is_manual=True)


@pytest.mark.asyncio
async def test_dashboard_refresh_rate_limit(fake_market_provider):
    """1분 이내에 대시보드 시세 새로고침을 연속으로 요청할 경우, 두 번째 요청은 생략되는지 검증합니다."""
    dashboard_router._last_manual_refresh_time = None
    mock_refresh = AsyncMock(return_value={"kr_updated": 1, "us_updated": 1, "skipped": False})
    fake_market_provider.refresh_all_market_prices = mock_refresh

    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        response1 = client.post("/api/dashboard/refresh")
        assert response1.status_code == 200
        assert response1.json()["status"] == "success"

        response2 = client.post("/api/dashboard/refresh")
        assert response2.status_code == 200
        data2 = response2.json()

        assert data2["status"] == "skipped"
        assert "1분 이내" in data2["message"]

        mock_refresh.assert_called_once_with(is_manual=True)
    finally:
        app.dependency_overrides.pop(get_market_provider, None)
