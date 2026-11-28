# -*- coding: utf-8 -*-
"""백그라운드 유지보수 루프의 시장 지표(^VIX, DX-Y.NYB) 1일 1회 동기화 테스트입니다."""

import datetime
import pytest

from src.backend.market import FakeMarketAdapter, MarketDataProvider
from src.backend.models import HistoricalPrice
from src.backend.tasks import BackgroundTaskManager


class _SpyHistoricalAdapter(FakeMarketAdapter):
    """get_historical_prices 호출 이력을 기록하는 테스트용 FakeMarketAdapter입니다."""

    def __init__(self) -> None:
        super().__init__()
        self.historical_calls: list[tuple[str, datetime.date, datetime.date]] = []

    async def get_historical_prices(
        self,
        ticker: str,
        start_date: datetime.date,
        end_date: datetime.date,
    ):
        self.historical_calls.append((ticker, start_date, end_date))
        return await super().get_historical_prices(ticker, start_date, end_date)


class _FailingHistoricalAdapter(FakeMarketAdapter):
    """과거 시세 조회 시 예외를 발생시키는 테스트용 FakeMarketAdapter입니다."""

    async def get_historical_prices(
        self,
        ticker: str,
        start_date: datetime.date,
        end_date: datetime.date,
    ):
        raise RuntimeError("yfinance network error")


@pytest.mark.asyncio
async def test_sync_market_indicators_backfill_and_skip_same_day(db_session):
    """최초 실행 시 ^VIX와 DX-Y.NYB를 백필 수집하고, 동일 날짜 재호출 시 스킵되는지 검증합니다."""
    manager = BackgroundTaskManager()
    # 2026-11-20은 금요일(미국 시장 영업일)
    today = datetime.date(2026, 11, 20)
    adapter = _SpyHistoricalAdapter()
    adapter.set_historical_price("^VIX", today, 15.2)
    adapter.set_historical_price("DX-Y.NYB", today, 104.5)
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)

    synced = await manager.sync_market_indicators(db_session, today=today, provider=provider)
    assert synced is True
    assert len(adapter.historical_calls) == 2

    called_tickers = [call[0] for call in adapter.historical_calls]
    assert "^VIX" in called_tickers
    assert "DX-Y.NYB" in called_tickers

    # 최초 백필이므로 약 20년 전부터 오늘(영업일)까지 요청
    for _, start_dt, end_dt in adapter.historical_calls:
        assert end_dt == today
        assert (today - start_dt).days >= 365 * 19

    # 실제 DB에 적재되었는지 검증
    assert db_session.query(HistoricalPrice).filter_by(ticker="^VIX", price_date=today).first() is not None
    assert db_session.query(HistoricalPrice).filter_by(ticker="DX-Y.NYB", price_date=today).first() is not None

    status = manager.get_task_status()["market_indicator_sync"]
    assert status["status"] == "success"
    assert status["last_error"] is None

    # 동일 날짜 재호출 시 스킵
    adapter.historical_calls.clear()
    synced_again = await manager.sync_market_indicators(db_session, today=today, provider=provider)
    assert synced_again is False
    assert adapter.historical_calls == []


@pytest.mark.asyncio
async def test_sync_market_indicators_incremental_when_cached(db_session):
    """DB에 100건 이상 캐시가 있으면 캐시된 최신일 이후 미수집 구간만 증분 동기화하는지 검증합니다."""
    manager = BackgroundTaskManager()
    # 2026-11-20은 금요일(미국 시장 영업일)
    today = datetime.date(2026, 11, 20)
    base_date = datetime.date(2026, 6, 1)

    for ticker in ("^VIX", "DX-Y.NYB"):
        for i in range(120):
            db_session.add(
                HistoricalPrice(
                    ticker=ticker,
                    price_date=base_date + datetime.timedelta(days=i),
                    close_price=100.0 + i * 0.1,
                )
            )
    db_session.commit()

    cached_max = base_date + datetime.timedelta(days=119)  # 2026-09-28

    adapter = _SpyHistoricalAdapter()
    adapter.set_historical_price("^VIX", today, 14.9)
    adapter.set_historical_price("DX-Y.NYB", today, 105.1)
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)

    synced = await manager.sync_market_indicators(db_session, today=today, provider=provider)
    assert synced is True
    assert len(adapter.historical_calls) == 2
    for _, start_dt, end_dt in adapter.historical_calls:
        # 20년 백필이 아니라 캐시 이후 구간만 증분 조회해야 함
        assert start_dt > cached_max
        assert end_dt == today


@pytest.mark.asyncio
async def test_sync_market_indicators_error_records_failed_status(db_session):
    """지표 동기화 중 예외 발생 시 market_indicator_sync 상태가 failed로 기록되는지 검증합니다."""
    manager = BackgroundTaskManager()
    today = datetime.date(2026, 11, 22)
    adapter = _FailingHistoricalAdapter()
    provider = MarketDataProvider(db=db_session, kr_adapter=adapter, us_adapter=adapter)

    synced = await manager.sync_market_indicators(db_session, today=today, provider=provider)
    assert synced is False

    status = manager.get_task_status()["market_indicator_sync"]
    assert status["status"] == "failed"
    assert "yfinance network error" in status["last_error"]
