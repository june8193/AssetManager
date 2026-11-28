import datetime
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from src.backend.models import Asset
from src.backend.market import MarketDataProvider, create_default_market_provider
from src.backend.services.ledger_engine import LedgerEngine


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
    market_provider = provider or create_default_market_provider(db)

    state = LedgerEngine.get_positions(db, as_of=target_date)
    active_holdings = state.holdings
    cash_balances = state.cash_balances

    assets = db.query(Asset).all()
    asset_map = {a.ticker: a for a in assets}

    exchange_rate = await market_provider.get_effective_exchange_rate(
        sell_currency="USD",
        buy_currency="KRW",
        target_date=target_date,
        default_rate=1350.0,
    )

    holding_tickers = [t for t in active_holdings.keys() if t in asset_map]
    country_map = {t: asset_map[t].country for t in holding_tickers if asset_map[t].country}
    price_map = await market_provider.get_prices_on_date_bulk(
        tickers=holding_tickers,
        target_date=target_date,
        country_map=country_map,
    )

    holdings_list = []
    for ticker, qty in active_holdings.items():
        asset = asset_map.get(ticker)
        if not asset:
            continue

        price = float(price_map.get(ticker, 0.0))
        valuation = qty * price
        valuation_krw = valuation * exchange_rate if asset.country == "US" else valuation

        holdings_list.append({
            "ticker": ticker,
            "name": asset.name,
            "major_category": asset.major_category,
            "sub_category": asset.sub_category,
            "country": asset.country,
            "quantity": qty,
            "current_price": price,
            "valuation": valuation,
            "valuation_krw": valuation_krw,
        })

    total_valuation_krw = (
        cash_balances["KRW"]
        + (cash_balances["USD"] * exchange_rate)
        + sum(h["valuation_krw"] for h in holdings_list)
    )

    return {
        "total_valuation_krw": total_valuation_krw,
        "cash_balances": cash_balances,
        "exchange_rate": exchange_rate,
        "holdings": holdings_list,
    }
