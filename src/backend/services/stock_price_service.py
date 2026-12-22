# -*- coding: utf-8 -*-
"""개별 종목의 국가·종목명·시장 판별 및 주가 이력 조회를 담당하는 서비스 모듈입니다."""

import datetime
import re
from typing import Any

from sqlalchemy.orm import Session

from ..market import MarketDataProvider
from ..models import Stock


async def fetch_stock_prices_with_metadata(
    db: Session,
    provider: MarketDataProvider,
    ticker: str,
    start_date: datetime.date,
    end_date: datetime.date,
) -> dict[str, Any]:
    """종목 마스터·프로바이더를 통해 종목 정보와 일별 주가 이력을 조회합니다.

    Args:
        db (Session): SQLAlchemy 데이터베이스 세션
        provider (MarketDataProvider): 마켓 데이터 프로바이더
        ticker (str): 종목코드 또는 티커
        start_date (datetime.date): 조회 시작일
        end_date (datetime.date): 조회 종료일

    Returns:
        dict[str, Any]: ticker, name, market, prices를 포함한 주가 응답 딕셔너리
    """
    db_stock = db.query(Stock).filter(Stock.stock_code == ticker).first()
    if re.match(r"^\d{6}$", ticker) or db_stock is not None:
        country = "KR"
    else:
        country = provider.resolve_country(ticker)

    stock_name = ticker
    market = "US" if country == "US" else "KR"

    if country == "KR":
        if db_stock:
            stock_name = db_stock.stock_name
            market = db_stock.market
        else:
            fetched_name = await provider.get_stock_name(ticker, "KR")
            if fetched_name:
                stock_name = fetched_name
                db.add(Stock(stock_code=ticker, stock_name=fetched_name, market="KOSPI"))
                db.commit()
                market = "KOSPI"
    else:
        fetched_name = await provider.get_stock_name(ticker, "US")
        if fetched_name:
            stock_name = fetched_name
            market = "US"

    prices_list = await provider.get_historical_prices(
        ticker=ticker,
        start_date=start_date,
        end_date=end_date,
        country=country,
        fill_missing=False,
    )

    formatted_prices = [
        {
            "date": p["price_date"].strftime("%Y-%m-%d"),
            "close_price": float(p["close_price"]),
        }
        for p in prices_list
    ]

    return {
        "ticker": ticker,
        "name": stock_name,
        "market": market,
        "prices": formatted_prices,
    }
