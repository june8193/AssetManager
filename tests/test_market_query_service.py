# -*- coding: utf-8 -*-
"""시장 조회·휴장일·시세 갱신 쿨다운 도메인 모듈(market_query_service) 테스트입니다."""

import datetime
from unittest.mock import AsyncMock
import zoneinfo

import pytest
from sqlalchemy.orm import Session

from src.backend.market import FakeMarketAdapter, MarketDataProvider
from src.backend.models import HistoricalPrice
from src.backend.services.market_query_service import (
    EmptyTickersError,
    InvalidMarketDateError,
    ManualRefreshCooldown,
    UnsupportedCountryError,
    check_market_holiday,
    get_market_history,
    get_market_indices,
)


@pytest.mark.asyncio
async def test_get_market_indices_normalizes_and_falls_back(
    db_session: Session, fake_market_adapter: FakeMarketAdapter, fake_market_provider: MarketDataProvider
):
    """KR/US 지수를 정규화하고 예외 시 국가별 기본 0.0 지수 목록을 반환하며 미지원 국가는 차단합니다."""
    fake_market_adapter.set_market_indices(
        [
            {"index_name": "KOSPI", "current_price": 2700.5, "change_rate": 1.25},
            {"index_name": "KOSDAQ", "current_price": 850.2, "change_rate": -0.45},
        ],
        country="KR",
    )
    kr_res = await get_market_indices(fake_market_provider, country="kr")
    assert kr_res == [
        {"index_name": "KOSPI", "current_price": 2700.5, "change_rate": 1.25},
        {"index_name": "KOSDAQ", "current_price": 850.2, "change_rate": -0.45},
    ]

    with pytest.raises(UnsupportedCountryError):
        await get_market_indices(fake_market_provider, country="JP")

    class _BoomAdapter(FakeMarketAdapter):
        async def get_market_indices(self, country: str = "KR"):
            raise RuntimeError("boom")

    boom_provider = MarketDataProvider(
        db=db_session, kr_adapter=_BoomAdapter(), us_adapter=_BoomAdapter()
    )
    assert [i["index_name"] for i in await get_market_indices(boom_provider, "KR")] == [
        "KOSPI",
        "KOSDAQ",
    ]
    us_fallback = await get_market_indices(boom_provider, "US")
    assert [i["index_name"] for i in us_fallback] == ["S&P 500", "NASDAQ", "DOW JONES"]
    assert all(i["current_price"] == 0.0 and i["change_rate"] == 0.0 for i in us_fallback)


def test_check_market_holiday_timezone_and_validation():
    """date_str 생략 시 국가별 타임존 기준 날짜를 산출하고 잘못된 입력은 타입화 예외를 발생시킵니다."""
    # UTC 2026-06-21 22:00 -> US(EDT) 2026-06-21(일요일, 주말), KR(KST) 2026-06-22(월요일, 영업일)
    base_utc = datetime.datetime(2026, 6, 21, 22, 0, 0, tzinfo=zoneinfo.ZoneInfo("UTC"))

    us_res = check_market_holiday(country="us", now=base_utc)
    assert us_res == {
        "date": "2026-06-21",
        "country": "US",
        "is_holiday": True,
        "description": "주말",
    }

    kr_res = check_market_holiday(country="kr", now=base_utc)
    assert kr_res == {
        "date": "2026-06-22",
        "country": "KR",
        "is_holiday": False,
        "description": "영업일",
    }

    # 명시적 공휴일
    hol_res = check_market_holiday(date_str="2026-10-09", country="KR")
    assert hol_res["is_holiday"] is True
    assert hol_res["description"] == "한글날"

    with pytest.raises(UnsupportedCountryError):
        check_market_holiday(country="JP")

    with pytest.raises(InvalidMarketDateError):
        check_market_holiday(date_str="2026/06/22", country="KR")


@pytest.mark.asyncio
async def test_get_market_history_merges_live_price_and_filters_zeros(
    db_session: Session, fake_market_adapter: FakeMarketAdapter, fake_market_provider: MarketDataProvider
):
    """0 이하 종가를 제외하고 오늘 종가가 없을 때 실시간가를 병합하며 오늘 종가가 있으면 중복 추가하지 않습니다."""
    today = datetime.date(2026, 7, 10)
    yesterday = today - datetime.timedelta(days=1)

    db_session.add_all(
        [
            HistoricalPrice(ticker="^KS11", price_date=yesterday, close_price=2700.0),
            HistoricalPrice(ticker="^KS11", price_date=today, close_price=0.0),
            HistoricalPrice(ticker="^GSPC", price_date=yesterday, close_price=5500.0),
            HistoricalPrice(ticker="^GSPC", price_date=today, close_price=5520.0),
        ]
    )
    db_session.commit()

    fake_market_adapter.set_current_price("^KS11", 2750.0, 1.85)
    fake_market_adapter.set_current_price("^GSPC", 5600.0, 1.45)

    res = await get_market_history(
        db=db_session,
        provider=fake_market_provider,
        tickers="^KS11, ^GSPC",
        start_date=yesterday,
        end_date=today,
        today=today,
    )

    assert res["^KS11"] == [
        {"date": yesterday.isoformat(), "close_price": 2700.0},
        {"date": today.isoformat(), "close_price": 2750.0},
    ]
    # DB에 이미 오늘 유효 종가(5520.0)가 있으면 실시간가(5600.0)를 중복 병합하지 않음
    assert res["^GSPC"] == [
        {"date": yesterday.isoformat(), "close_price": 5500.0},
        {"date": today.isoformat(), "close_price": 5520.0},
    ]


@pytest.mark.asyncio
async def test_get_market_history_ignores_live_error_and_validates_inputs(
    db_session: Session, fake_market_provider: MarketDataProvider
):
    """실시간가 조회 실패 시 기존 이력을 유지하고 빈 티커/잘못된 날짜를 차단합니다."""
    today = datetime.date(2026, 7, 10)
    yesterday = today - datetime.timedelta(days=1)
    db_session.add(HistoricalPrice(ticker="^KS11", price_date=yesterday, close_price=2700.0))
    db_session.commit()

    fake_market_provider.get_current_price = AsyncMock(side_effect=RuntimeError("live fail"))
    res = await get_market_history(
        db=db_session,
        provider=fake_market_provider,
        tickers=["^KS11"],
        start_date=yesterday.isoformat(),
        end_date=today.isoformat(),
        today=today,
    )
    assert res["^KS11"] == [{"date": yesterday.isoformat(), "close_price": 2700.0}]

    # 빈 문자열 날짜 파라미터는 기본값(30일 전 ~ 오늘)으로 폴백해야 함 (기존 라우터 계약)
    empty_date_res = await get_market_history(
        db=db_session,
        provider=fake_market_provider,
        tickers="^KS11",
        start_date="",
        end_date="",
        today=today,
    )
    assert empty_date_res["^KS11"] == [{"date": yesterday.isoformat(), "close_price": 2700.0}]

    with pytest.raises(EmptyTickersError):
        await get_market_history(db=db_session, provider=fake_market_provider, tickers=" , ")

    with pytest.raises(InvalidMarketDateError):
        await get_market_history(
            db=db_session,
            provider=fake_market_provider,
            tickers="^KS11",
            start_date="2026/07/01",
        )


@pytest.mark.asyncio
async def test_manual_refresh_cooldown_lifecycle(fake_market_provider: MarketDataProvider):
    """쿨다운 기간 내 재요청은 스킵하고 경과 후 재실행하며 실패 시 갱신 시각을 기록하지 않습니다."""
    cooldown = ManualRefreshCooldown(cooldown=datetime.timedelta(minutes=1))
    mock_refresh = AsyncMock(return_value={"kr_updated": 1, "us_updated": 1})
    fake_market_provider.refresh_all_market_prices = mock_refresh

    t0 = datetime.datetime(2026, 7, 10, 12, 0, 0)
    # 실패 시 last_refresh_time 미기록
    mock_refresh.side_effect = RuntimeError("temp fail")
    with pytest.raises(RuntimeError, match="temp fail"):
        await cooldown.refresh(fake_market_provider, now=t0)
    assert cooldown.last_refresh_time is None

    # 정상 최초 호출
    mock_refresh.side_effect = None
    mock_refresh.reset_mock()
    res1 = await cooldown.refresh(fake_market_provider, now=t0)
    assert res1["status"] == "success"
    mock_refresh.assert_called_once_with(is_manual=True)

    # 30초 후 재호출 -> skipped
    res2 = await cooldown.refresh(fake_market_provider, now=t0 + datetime.timedelta(seconds=30))
    assert res2["status"] == "skipped"
    assert mock_refresh.call_count == 1

    # 60초 후 재호출 -> success
    res3 = await cooldown.refresh(fake_market_provider, now=t0 + datetime.timedelta(seconds=60))
    assert res3["status"] == "success"
    assert mock_refresh.call_count == 2

    # reset 후 즉시 재호출 -> success
    cooldown.reset()
    res4 = await cooldown.refresh(fake_market_provider, now=t0 + datetime.timedelta(seconds=65))
    assert res4["status"] == "success"
    assert mock_refresh.call_count == 3
