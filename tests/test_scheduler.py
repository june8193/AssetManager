import datetime
import pytest
from sqlalchemy.orm import Session

from src.backend.market import FakeMarketAdapter, MarketDataProvider
from src.backend.models import Asset, HistoricalPrice, Watchlist


@pytest.mark.asyncio
async def test_refresh_all_market_prices_normal_day_no_duplicate_writes(
    db_session: Session,
    spy_market_adapter,
):
    """영업일 일괄 갱신 시 KR/US 기준일별로 1회씩만 조회·적재되고 현금 티커는 제외되는지 검증합니다."""
    asset_kr = Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR")
    asset_us = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US")
    asset_cash = Asset(ticker="KRW", name="원화예수금", major_category="현금", sub_category="원화예수금", country="KR")

    watchlist_kr = Watchlist(stock_code="000660", stock_name="SK하이닉스", country="KR")
    watchlist_us = Watchlist(stock_code="MSFT", stock_name="마이크로소프트", country="US")

    db_session.add_all([asset_kr, asset_us, asset_cash, watchlist_kr, watchlist_us])
    db_session.commit()

    kr_adapter = spy_market_adapter()
    kr_adapter.set_current_price("005930", 75000.0, 1.2)
    kr_adapter.set_current_price("000660", 180000.0, -0.5)

    us_adapter = spy_market_adapter()
    us_adapter.set_current_price("^KS11", 2750.0, 0.5)
    us_adapter.set_current_price("^KQ11", 850.0, -0.2)
    us_adapter.set_current_price("^GSPC", 5400.0, 0.8)
    us_adapter.set_current_price("^IXIC", 17500.0, 1.1)
    us_adapter.set_current_price("AAPL", 185.0, 0.3)
    us_adapter.set_current_price("MSFT", 420.0, -0.4)

    provider = MarketDataProvider(
        db=db_session,
        kr_adapter=kr_adapter,
        us_adapter=us_adapter,
    )

    # KST 2026-06-24 10:00 -> 한국 기준일 2026-06-24, 미국(EDT) 기준일 2026-06-23
    now_kst = datetime.datetime(2026, 6, 24, 10, 0, 0)
    today_kr = datetime.date(2026, 6, 24)
    today_us = datetime.date(2026, 6, 23)

    await provider.refresh_all_market_prices(is_manual=True, now=now_kst)

    # 한국 주식/지수는 today_kr로, 미국 주식/지수는 today_us로만 1건씩 적재되어야 함 (중복 적재 없음)
    ks_rows = db_session.query(HistoricalPrice).filter_by(ticker="^KS11").all()
    assert len(ks_rows) == 1
    assert ks_rows[0].price_date == today_kr
    assert ks_rows[0].close_price == 2750.0

    samsung_rows = db_session.query(HistoricalPrice).filter_by(ticker="005930").all()
    assert len(samsung_rows) == 1
    assert samsung_rows[0].price_date == today_kr
    assert samsung_rows[0].close_price == 75000.0

    aapl_rows = db_session.query(HistoricalPrice).filter_by(ticker="AAPL").all()
    assert len(aapl_rows) == 1
    assert aapl_rows[0].price_date == today_us
    assert aapl_rows[0].close_price == 185.0

    gspc_rows = db_session.query(HistoricalPrice).filter_by(ticker="^GSPC").all()
    assert len(gspc_rows) == 1
    assert gspc_rows[0].price_date == today_us
    assert gspc_rows[0].close_price == 5400.0

    # 현금 티커는 적재되지 않아야 함
    assert db_session.query(HistoricalPrice).filter_by(ticker="KRW").first() is None

    # 어댑터 호출 횟수 검증: KR 1회(주식), US 2회(KR 지수 1회 + US 주식/지수 1회)
    assert len(kr_adapter.current_price_calls) == 1
    assert set(kr_adapter.current_price_calls[0]) == {"005930", "000660"}
    assert len(us_adapter.current_price_calls) == 2


@pytest.mark.asyncio
async def test_refresh_all_market_prices_kr_holiday(
    db_session: Session,
    spy_market_adapter,
):
    """한국 휴장일(근로자의 날)인 경우 한국 지수/자산은 생략하고 미국 지수/자산만 갱신되는지 검증합니다."""
    asset_kr = Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR")
    asset_us = Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US")
    db_session.add_all([asset_kr, asset_us])
    db_session.commit()

    kr_adapter = spy_market_adapter()
    us_adapter = spy_market_adapter()
    us_adapter.set_current_price("^GSPC", 5000.0, 0.5)
    us_adapter.set_current_price("^IXIC", 16000.0, 0.8)
    us_adapter.set_current_price("AAPL", 170.0, 0.2)

    provider = MarketDataProvider(
        db=db_session,
        kr_adapter=kr_adapter,
        us_adapter=us_adapter,
    )

    # KST 2026-05-01 23:00 (한국: 5/1 근로자의 날 휴장, 미국 EDT: 5/1 10:00 영업일)
    now_kst = datetime.datetime(2026, 5, 1, 23, 0, 0)
    today_us = datetime.date(2026, 5, 1)

    await provider.refresh_all_market_prices(is_manual=True, now=now_kst)

    assert len(kr_adapter.current_price_calls) == 0
    assert len(us_adapter.current_price_calls) == 1
    assert set(us_adapter.current_price_calls[0]) == {"^GSPC", "^IXIC", "AAPL"}

    aapl = db_session.query(HistoricalPrice).filter_by(ticker="AAPL", price_date=today_us).first()
    assert aapl is not None
    assert aapl.close_price == 170.0

    assert db_session.query(HistoricalPrice).filter_by(ticker="005930").first() is None
    assert db_session.query(HistoricalPrice).filter_by(ticker="^KS11").first() is None


@pytest.mark.asyncio
async def test_refresh_all_market_prices_both_holidays_skips_all(
    db_session: Session,
    spy_market_adapter,
):
    """한국과 미국 모두 주말 휴장일일 때 외부 어댑터 호출 없이 즉시 종료되는지 검증합니다."""
    db_session.add(Asset(ticker="005930", name="삼성전자", major_category="주식", sub_category="알파(성장)", country="KR"))
    db_session.add(Asset(ticker="AAPL", name="애플", major_category="주식", sub_category="코어(지수)", country="US"))
    db_session.commit()

    kr_adapter = spy_market_adapter()
    us_adapter = spy_market_adapter()
    provider = MarketDataProvider(db=db_session, kr_adapter=kr_adapter, us_adapter=us_adapter)

    # KST 2026-06-27 15:00 (토요일) -> NY 2026-06-27 02:00 (토요일)
    await provider.refresh_all_market_prices(
        is_manual=False,
        now=datetime.datetime(2026, 6, 27, 15, 0, 0),
    )

    assert len(kr_adapter.current_price_calls) == 0
    assert len(us_adapter.current_price_calls) == 0
