# -*- coding: utf-8 -*-
"""시장 지수 및 휴장일 조회 API의 단위 테스트 모듈입니다."""

import datetime
import pytest
from unittest.mock import patch

from src.backend.main import app
from src.backend.market import FakeMarketAdapter, MarketDataProvider, get_market_provider


@pytest.fixture
def market_client(client, asgi_app):
    """FakeMarketAdapter 기반 MarketDataProvider가 주입된 TestClient를 제공합니다."""
    return client


def test_get_market_indices_kr_success(market_client, fake_market_adapter):
    """한국 지수가 FakeMarketAdapter에 설정된 값을 기준으로 정상적으로 반환되는지 확인합니다."""
    fake_market_adapter.set_market_indices([
        {"index_name": "KOSPI", "current_price": 2700.50, "change_rate": 1.25},
        {"index_name": "KOSDAQ", "current_price": 850.20, "change_rate": -0.45},
    ], country="KR")

    response = market_client.get("/api/market/indices")
    assert response.status_code == 200
    
    data = response.json()
    assert len(data) == 2
    
    # KOSPI 검증
    assert data[0]["index_name"] == "KOSPI"
    assert data[0]["current_price"] == 2700.50
    assert data[0]["change_rate"] == 1.25
    
    # KOSDAQ 검증
    assert data[1]["index_name"] == "KOSDAQ"
    assert data[1]["current_price"] == 850.20
    assert data[1]["change_rate"] == -0.45


def test_get_market_indices_us_success(market_client, fake_market_adapter):
    """미국 지수가 FakeMarketAdapter에 설정된 값을 기준으로 정상적으로 반환되는지 확인합니다."""
    fake_market_adapter.set_market_indices([
        {"index_name": "S&P 500", "current_price": 5000.00, "change_rate": 1.01},
        {"index_name": "NASDAQ", "current_price": 16000.00, "change_rate": -0.62},
        {"index_name": "DOW JONES", "current_price": 39000.00, "change_rate": 0.0},
    ], country="US")

    response = market_client.get("/api/market/indices?country=US")
    assert response.status_code == 200
    
    data = response.json()
    assert len(data) == 3
    
    # S&P 500 검증
    assert data[0]["index_name"] == "S&P 500"
    assert data[0]["current_price"] == 5000.00
    assert data[0]["change_rate"] == 1.01
    
    # NASDAQ 검증
    assert data[1]["index_name"] == "NASDAQ"
    assert data[1]["current_price"] == 16000.00
    assert data[1]["change_rate"] == -0.62
    
    # DOW JONES 검증
    assert data[2]["index_name"] == "DOW JONES"
    assert data[2]["current_price"] == 39000.00
    assert data[2]["change_rate"] == 0.0


class _FailingIndicesAdapter(FakeMarketAdapter):
    """지수 조회 시 예외를 발생시키는 테스트용 어댑터입니다."""

    async def get_market_indices(self, country: str = "KR"):
        raise RuntimeError("API Error")


def test_get_market_indices_failure_kr(client, db_session):
    """KR 지수 호출 실패 시 KOSPI/KOSDAQ 기본값이 정상적으로 반환되는지 확인합니다."""
    failing = _FailingIndicesAdapter()
    provider = MarketDataProvider(db=db_session, kr_adapter=failing, us_adapter=failing)
    app.dependency_overrides[get_market_provider] = lambda: provider
    try:
        response = client.get("/api/market/indices?country=KR")
        assert response.status_code == 200
        
        data = response.json()
        assert len(data) == 2
        assert data[0]["index_name"] == "KOSPI"
        assert data[0]["current_price"] == 0.0
        assert data[0]["change_rate"] == 0.0
        assert data[1]["index_name"] == "KOSDAQ"
        assert data[1]["current_price"] == 0.0
        assert data[1]["change_rate"] == 0.0
    finally:
        app.dependency_overrides.pop(get_market_provider, None)


def test_get_market_indices_failure_us(client, db_session):
    """US 지수 호출 실패 시 미국 3대 지수 기본값이 정상적으로 반환되는지 확인합니다."""
    failing = _FailingIndicesAdapter()
    provider = MarketDataProvider(db=db_session, kr_adapter=failing, us_adapter=failing)
    app.dependency_overrides[get_market_provider] = lambda: provider
    try:
        response = client.get("/api/market/indices?country=US")
        assert response.status_code == 200
        
        data = response.json()
        assert len(data) == 3
        assert data[0]["index_name"] == "S&P 500"
        assert data[0]["current_price"] == 0.0
        assert data[0]["change_rate"] == 0.0
        assert data[1]["index_name"] == "NASDAQ"
        assert data[1]["current_price"] == 0.0
        assert data[1]["change_rate"] == 0.0
        assert data[2]["index_name"] == "DOW JONES"
        assert data[2]["current_price"] == 0.0
        assert data[2]["change_rate"] == 0.0
    finally:
        app.dependency_overrides.pop(get_market_provider, None)

def test_get_market_indices_invalid_country(client):
    """지원하지 않는 국가 코드가 입력된 경우 400 에러를 반환하는지 확인합니다."""
    response = client.get("/api/market/indices?country=JP")
    assert response.status_code == 400
    assert "지원하지 않는 국가 코드" in response.json()["detail"]

@pytest.mark.parametrize(
    "date_str, country, expected_holiday, expected_desc",
    [
        # 1. 주말 판정 (2026-06-14 일요일)
        ("2026-06-14", "KR", True, "주말"),
        ("2026-06-14", "US", True, "주말"),
        
        # 2. 한국 근로자의 날 (2026-05-01 금요일)
        ("2026-05-01", "KR", True, "근로자의 날"),
        
        # 3. 한국 연말 휴장일 (2026-12-31 목요일 -> 당일 연말 휴장일)
        ("2026-12-31", "KR", True, "연말 휴장일"),
        
        # 4. 한국 연말 휴장일 보정 (2023-12-31 일요일 -> 직전 금요일인 12-29가 연말 휴장일)
        ("2023-12-29", "KR", True, "연말 휴장일"),
        ("2023-12-31", "KR", True, "주말"),  # 주말 판정이 우선됨
        
        # 5. 한국 일반 공휴일 (2026-08-15 광복절은 토요일이라 주말로 걸리므로 평일인 2026-10-09 한글날 금요일)
        ("2026-10-09", "KR", True, "한글날"),
        
        # 6. 한국 제헌절 (7월 17일 - 영업일이어야 함)
        ("2026-07-17", "KR", False, "영업일"),
        
        # 7. 미국 성금요일 (2026-04-03 금요일)
        ("2026-04-03", "US", True, "성금요일"),
        
        # 8. 미국 추수감사절 (2026-11-26 목요일)
        ("2026-11-26", "US", True, "추수감사절"),
        
        # 9. 일반 영업일 (2026-06-16 화요일)
        ("2026-06-16", "KR", False, "영업일"),
        ("2026-06-16", "US", False, "영업일"),
    ]
)
def test_check_market_holiday(date_str, country, expected_holiday, expected_desc, client):
    """지정된 날짜와 국가에 대해 휴장일 여부 및 사유가 정확히 반환되는지 검증합니다."""
    response = client.get(f"/api/market/holiday?date={date_str}&country={country}")
    assert response.status_code == 200

    data = response.json()
    assert data["date"] == date_str
    assert data["country"] == country.upper()
    assert data["is_holiday"] == expected_holiday
    assert data["description"] == expected_desc

def test_check_market_holiday_invalid_date(client):
    """날짜 형식이 올바르지 않은 경우 400 에러를 반환하는지 확인합니다."""
    response = client.get("/api/market/holiday?date=2026/06/14")
    assert response.status_code == 400
    assert "날짜 형식" in response.json()["detail"]

def test_check_market_holiday_invalid_country(client):
    """지원하지 않는 국가 코드가 입력된 경우 400 에러를 반환하는지 확인합니다."""
    response = client.get("/api/market/holiday?country=JP")
    assert response.status_code == 400
    assert "국가 코드" in response.json()["detail"]


def test_check_market_holiday_no_date_timezone(client):
    """date 파라미터가 없을 때 국가별 타임존을 적용하여 당일 날짜를 계산하는지 테스트합니다."""
    from datetime import datetime as real_datetime, timezone
    from zoneinfo import ZoneInfo
    
    # 기준 시각: KST 2026-06-22 07:00:00 (월요일)
    # UTC 시각: 2026-06-21 22:00:00
    # EST 시각: 2026-06-21 18:00:00 (일요일, 주말)
    base_utc = real_datetime(2026, 6, 21, 22, 0, 0, tzinfo=timezone.utc)
    
    class MockDatetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is not None:
                return base_utc.astimezone(tz)
            return base_utc.astimezone(ZoneInfo("Asia/Seoul"))
            
    with patch("src.backend.routers.market.datetime.datetime", MockDatetime):
        # US 시간으로 조회 (EST 2026-06-21 18:00 이므로 일요일, 즉 주말)
        response_us = client.get("/api/market/holiday?country=US")
        assert response_us.status_code == 200
        data_us = response_us.json()
        assert data_us["date"] == "2026-06-21"
        assert data_us["is_holiday"] is True
        assert data_us["description"] == "주말"
        
        # KR 시간으로 조회 (KST 2026-06-22 07:00 이므로 월요일, 영업일)
        response_kr = client.get("/api/market/holiday?country=KR")
        assert response_kr.status_code == 200
        data_kr = response_kr.json()
        assert data_kr["date"] == "2026-06-22"
        assert data_kr["is_holiday"] is False
        assert data_kr["description"] == "영업일"


def test_get_market_history_success_multi_tickers_with_vix(market_client, fake_market_adapter):
    """/api/market/history가 다중 티커 및 ^VIX 조회를 정상 처리하는지 검증합니다."""
    d1 = datetime.date(2026, 7, 16)
    d2 = datetime.date(2026, 7, 17)
    fake_market_adapter.set_historical_prices("^VIX", {d1: 15.5, d2: 14.8})
    fake_market_adapter.set_historical_prices("^GSPC", {d1: 5500.0, d2: 5550.0})
    fake_market_adapter.set_historical_prices("^IXIC", {d1: 18000.0, d2: 18200.0})
    fake_market_adapter.set_historical_prices("^DJI", {d1: 40000.0, d2: 40200.0})

    response = market_client.get(
        "/api/market/history?tickers=^GSPC,^IXIC,^DJI,^VIX&start_date=2026-07-14&end_date=2026-07-17"
    )
    assert response.status_code == 200
    data = response.json()
    assert "^GSPC" in data
    assert "^IXIC" in data
    assert "^DJI" in data
    assert "^VIX" in data
    assert len(data["^VIX"]) == 2
    assert data["^VIX"][-1]["close_price"] == 14.8
    assert data["^GSPC"][-1]["close_price"] == 5550.0


def test_get_market_history_invalid_date(client):
    """날짜 형식이 잘못된 경우 400 에러를 반환하는지 확인합니다."""
    response = client.get("/api/market/history?tickers=^VIX&start_date=2026/07/14")
    assert response.status_code == 400
    assert "날짜 형식" in response.json()["detail"]


def test_get_market_history_empty_tickers(client):
    """티커가 비어있는 경우 400 에러를 반환하는지 확인합니다."""
    response = client.get("/api/market/history?tickers=")
    assert response.status_code == 400


