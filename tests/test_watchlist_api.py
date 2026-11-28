import pytest
from fastapi.testclient import TestClient

from src.backend.main import app
from src.backend.market import get_market_provider
from src.backend.models import Watchlist

client = TestClient(app)


def test_get_watchlist_empty(db_session):
    """관심종목이 없을 때 빈 리스트를 반환하는지 확인합니다."""
    response = client.get("/api/watchlist?country=KR")
    assert response.status_code == 200
    assert response.json() == []


def test_add_to_watchlist(db_session):
    """관심종목 추가 기능이 정상 동작하는지 확인합니다."""
    data = {
        "stock_code": "005930",
        "stock_name": "삼성전자",
        "country": "KR"
    }
    response = client.post("/api/watchlist", json=data)
    assert response.status_code == 201
    assert response.json()["stock_code"] == "005930"


@pytest.mark.asyncio
async def test_get_watchlist_prices_kr(db_session, fake_market_provider):
    """국내 주식 시세 조회 API가 MarketDataProvider를 통해 정상 동작하는지 확인합니다."""
    db_session.add(Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"))
    db_session.commit()

    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        response = client.get("/api/watchlist/prices?country=KR")
    finally:
        app.dependency_overrides.pop(get_market_provider, None)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["stock_code"] == "005930"
    assert data[0]["stock_name"] == "삼성전자"
    assert data[0]["current_price"] == 70000.0


@pytest.mark.asyncio
async def test_get_watchlist_prices_us(db_session, fake_market_provider):
    """미국 주식 시세 조회 API가 MarketDataProvider를 통해 정상 동작하는지 확인합니다."""
    db_session.add(Watchlist(stock_code="AAPL", stock_name="Apple", country="US"))
    db_session.commit()

    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        response = client.get("/api/watchlist/prices?country=US")
    finally:
        app.dependency_overrides.pop(get_market_provider, None)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["stock_code"] == "AAPL"
    assert data[0]["stock_name"] == "Apple"
    assert data[0]["current_price"] == 180.0


def test_remove_from_watchlist(db_session):
    """관심종목 삭제 기능이 정상 동작하는지 확인합니다."""
    db_session.add(Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"))
    db_session.commit()

    response = client.delete("/api/watchlist/005930")
    assert response.status_code == 204

    check_res = client.get("/api/watchlist?country=KR")
    assert len(check_res.json()) == 0
