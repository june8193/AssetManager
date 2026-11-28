import datetime
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from src.backend.market import MarketDataProvider
from src.backend.services.portfolio_valuation import PortfolioValuation


async def get_portfolio_status(
    db: Session,
    date_str: Optional[str] = None,
    provider: Optional[MarketDataProvider] = None,
) -> Dict[str, Any]:
    """지정된 과거/현재 일자의 자산 보유 현황(예수금 및 보유 주식 목록)을 조회합니다.

    Args:
        db (Session): 데이터베이스 세션
        date_str (Optional[str]): 조회 기준일 (Format: YYYY-MM-DD). 생략 시 오늘 날짜.
        provider (Optional[MarketDataProvider]): 주입된 마켓 데이터 프로바이더

    Returns:
        Dict[str, Any]: 포트폴리오 요약 및 보유 내역 데이터
    """
    target_date = datetime.date.fromisoformat(date_str) if date_str else datetime.date.today()
    valuation = PortfolioValuation(db, provider=provider)
    result = await valuation.evaluate(as_of=target_date, is_current=False)

    holdings_list = [
        {
            "ticker": tv.ticker,
            "name": tv.name,
            "major_category": tv.major_category,
            "sub_category": tv.sub_category,
            "country": tv.country,
            "quantity": tv.quantity,
            "current_price": tv.price,
            "valuation": tv.valuation,
            "valuation_krw": tv.valuation_krw,
        }
        for tv in result.by_ticker.values()
        if not tv.is_cash
    ]

    return {
        "total_valuation_krw": result.total_valuation_krw,
        "cash_balances": result.cash_balances,
        "exchange_rate": result.exchange_rate,
        "holdings": holdings_list,
    }
