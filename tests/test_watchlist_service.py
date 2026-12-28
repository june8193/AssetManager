# -*- coding: utf-8 -*-
"""관심종목 시세 조회 도메인 모듈(watchlist_service) 테스트입니다."""

import pytest
from sqlalchemy.orm import Session

from src.backend.market import MarketDataProvider
from src.backend.models import Watchlist
from src.backend.services.watchlist_service import get_watchlist_prices


@pytest.mark.asyncio
async def test_get_watchlist_prices_empty(
    db_session: Session, fake_market_provider: MarketDataProvider
):
    """관심종목이 없으면 빈 리스트를 반환해야 합니다."""
    assert await get_watchlist_prices(db_session, fake_market_provider, country="KR") == []


@pytest.mark.asyncio
async def test_get_watchlist_prices_merges_db_names_and_normalizes_country(
    db_session: Session, fake_market_provider: MarketDataProvider
):
    """국가 코드를 대문자로 정규화하고 DB 종목명과 프로바이더 시세를 병합해야 합니다."""
    db_session.add_all(
        [
            Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"),
            Watchlist(stock_code="AAPL", stock_name="Apple", country="US"),
        ]
    )
    db_session.commit()

    kr_prices = await get_watchlist_prices(db_session, fake_market_provider, country="kr")
    assert len(kr_prices) == 1
    assert kr_prices[0]["stock_code"] == "005930"
    assert kr_prices[0]["stock_name"] == "삼성전자"
    assert kr_prices[0]["current_price"] == 70000.0
    assert "change_rate" in kr_prices[0]

    us_prices = await get_watchlist_prices(db_session, fake_market_provider, country="us")
    assert len(us_prices) == 1
    assert us_prices[0]["stock_code"] == "AAPL"
    assert us_prices[0]["stock_name"] == "Apple"
    assert us_prices[0]["current_price"] == 180.0
    assert "change_rate" in us_prices[0]
