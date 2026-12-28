# -*- coding: utf-8 -*-
"""관심종목 시세 조회 도메인 모듈입니다."""

from typing import Any

from sqlalchemy.orm import Session

from ..market import MarketDataProvider
from ..models import Watchlist


async def get_watchlist_prices(
    db: Session,
    provider: MarketDataProvider,
    country: str = "KR",
) -> list[dict[str, Any]]:
    """국가별 관심종목의 실시간 시세(종목명, 현재가, 등락률)를 조회해 반환합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션
        provider: 마켓 데이터 프로바이더
        country: 국가 코드 ('KR' 또는 'US', 대소문자 무관)

    Returns:
        ``stock_code``, ``stock_name``, ``current_price``, ``change_rate`` 딕셔너리 목록
    """
    country_upper = country.upper()
    items = db.query(Watchlist).filter(Watchlist.country == country_upper).all()
    if not items:
        return []

    name_map = {item.stock_code: item.stock_name for item in items}
    codes = [item.stock_code for item in items]
    prices = await provider.get_current_prices_bulk(codes, country=country_upper)
    return [
        {
            "stock_code": p["stock_code"],
            "stock_name": name_map.get(p["stock_code"], ""),
            "current_price": p["current_price"],
            "change_rate": p["change_rate"],
        }
        for p in prices
    ]
