import datetime
from typing import Dict, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..market import MarketDataProvider, get_market_provider
from ..services.kiwoom_service import KiwoomStockService
from ..services.stock_price_service import fetch_stock_prices_with_metadata

router = APIRouter(
    prefix="/api/stocks",
    tags=["stocks"]
)


@router.get("/search", response_model=List[Dict[str, str]])
async def search_stocks(
    q: str = Query(..., min_length=1, description="검색할 종목명 또는 종목코드"),
    country: str = Query("KR", description="국가 구분 (KR, US)"),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """데이터베이스 또는 마켓 데이터 프로바이더를 통해 종목 검색 결과를 반환합니다."""
    return await provider.search_stocks(query=q, country=country, limit=20)


@router.post("/sync")
async def sync_stocks(db: Session = Depends(get_db)):
    """키움 REST API를 통해 주식 종목 리스트를 수동으로 동기화합니다."""
    service = KiwoomStockService()
    try:
        count = await service.sync_all_stocks(db)
        return {
            "status": "success",
            "message": f"성공적으로 {count}개의 종목을 동기화했습니다.",
            "count": count
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/prices")
async def get_stock_prices(
    ticker: str = Query(..., description="종목코드 또는 티커"),
    start_date: str = Query(..., description="조회 시작일 (YYYY-MM-DD)"),
    end_date: str = Query(None, description="조회 종료일 (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """특정 종목의 현재 및 과거 주가 데이터를 MarketDataProvider를 통해 조회하고 반환합니다."""
    try:
        start_dt = datetime.datetime.strptime(start_date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="start_date 형식이 올바르지 않습니다 (YYYY-MM-DD).")

    if end_date:
        try:
            end_dt = datetime.datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="end_date 형식이 올바르지 않습니다 (YYYY-MM-DD).")
    else:
        end_dt = datetime.date.today()

    if start_dt > end_dt:
        raise HTTPException(status_code=400, detail="start_date가 end_date보다 늦을 수 없습니다.")

    return await fetch_stock_prices_with_metadata(
        db=db,
        provider=provider,
        ticker=ticker,
        start_date=start_dt,
        end_date=end_dt,
    )
