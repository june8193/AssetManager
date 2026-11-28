import datetime
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict
from typing import List, Dict, Any, Optional

from ..database import get_db
from ..market import MarketDataProvider, get_market_provider
from ..services.sector_service import SectorService

router = APIRouter(
    prefix="/api/sector",
    tags=["sector"]
)


def get_sector_service(
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_market_provider),
) -> SectorService:
    """요청 스코프의 SectorService 의존성을 생성합니다."""
    return SectorService(db, provider=provider)

# --- Pydantic Schemas --- #

class ETFCreate(BaseModel):
    """ETF 등록 요청 스키마입니다.

    Attributes:
        ticker (str): ETF 티커
        name (Optional[str]): ETF 명칭
        country (str): 국가 코드 (KR, US)
    """
    ticker: str
    name: Optional[str] = None
    country: str = "KR"

class ETFResponse(BaseModel):
    """ETF 응답 스키마입니다.

    Attributes:
        id (int): ETF ID
        ticker (str): ETF 티커
        name (str): ETF 명칭
        country (str): 국가 코드
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticker: str
    name: str
    country: str

class SectorCreate(BaseModel):
    """커스텀 섹터 생성 요청 스키마입니다.

    Attributes:
        name (str): 섹터 이름
        country (str): 국가 코드
    """
    name: str
    country: str = "KR"

class SectorUpdate(BaseModel):
    """커스텀 섹터 수정 요청 스키마입니다.

    Attributes:
        name (str): 수정할 섹터 이름
    """
    name: str

class SectorStockCreate(BaseModel):
    """섹터 종목 추가 요청 스키마입니다.

    Attributes:
        stock_code (str): 종목 코드
        stock_name (Optional[str]): 종목명
        shares_outstanding (Optional[float]): 상장 주식 수
    """
    stock_code: str
    stock_name: Optional[str] = None
    shares_outstanding: Optional[float] = None

class SectorStockResponse(BaseModel):
    """섹터 종목 응답 스키마입니다.

    Attributes:
        stock_code (str): 종목 코드
        stock_name (str): 종목명
        shares_outstanding (float): 상장 주식 수
    """
    model_config = ConfigDict(from_attributes=True)

    stock_code: str
    stock_name: str
    shares_outstanding: float

class SectorResponse(BaseModel):
    """커스텀 섹터 응답 스키마입니다.

    Attributes:
        id (int): 섹터 ID
        name (str): 섹터 이름
        country (str): 국가 코드
        stocks (List[SectorStockResponse]): 구성 종목 목록
    """
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    country: str
    stocks: List[SectorStockResponse]

# --- API Endpoints --- #

@router.get("/etf", response_model=List[ETFResponse])
async def get_etf_list(country: str = "KR", svc: SectorService = Depends(get_sector_service)):
    """해당 국가의 대표 ETF 목록을 반환합니다."""
    return await svc.get_sector_etfs(country=country.upper())

@router.post("/etf", response_model=ETFResponse, status_code=status.HTTP_201_CREATED)
async def add_etf(item: ETFCreate, svc: SectorService = Depends(get_sector_service)):
    """새로운 대표 ETF를 등록합니다."""
    try:
        new_etf = await svc.add_sector_etf(
            ticker=item.ticker.strip(),
            name=item.name.strip() if item.name else None,
            country=item.country.upper()
        )
        return new_etf
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"ETF 등록에 실패했습니다: {e}"
        )

@router.delete("/etf/{ticker}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_etf(ticker: str, svc: SectorService = Depends(get_sector_service)):
    """등록된 대표 ETF를 삭제합니다."""
    success = await svc.delete_sector_etf(ticker=ticker)
    if not success:
        raise HTTPException(
            status_code=404,
            detail="해당 ETF를 찾을 수 없습니다."
        )
    return

@router.get("/custom", response_model=List[SectorResponse])
async def get_custom_sector_list(country: str = "KR", svc: SectorService = Depends(get_sector_service)):
    """해당 국가의 커스텀 섹터 목록(구성 종목 포함)을 반환합니다."""
    return await svc.get_custom_sectors(country=country.upper())

@router.post("/custom", response_model=SectorResponse, status_code=status.HTTP_201_CREATED)
async def create_sector(item: SectorCreate, svc: SectorService = Depends(get_sector_service)):
    """새로운 커스텀 섹터 마스터를 추가합니다."""
    try:
        new_sector = await svc.create_custom_sector(
            name=item.name.strip(),
            country=item.country.upper()
        )
        return new_sector
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"커스텀 섹터 생성에 실패했습니다: {e}"
        )

@router.delete("/custom/{sector_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_sector(sector_id: int, svc: SectorService = Depends(get_sector_service)):
    """커스텀 섹터를 삭제합니다. (소속 종목 일괄 자동 삭제)"""
    success = await svc.delete_custom_sector(sector_id=sector_id)
    if not success:
        raise HTTPException(
            status_code=404,
            detail="해당 커스텀 섹터를 찾을 수 없습니다."
        )
    return

@router.put("/custom/{sector_id}", response_model=SectorResponse)
async def update_sector_name(sector_id: int, item: SectorUpdate, svc: SectorService = Depends(get_sector_service)):
    """커스텀 섹터의 이름을 변경합니다."""
    updated_sector = await svc.update_custom_sector(sector_id=sector_id, name=item.name.strip())
    if not updated_sector:
        raise HTTPException(
            status_code=404,
            detail="해당 커스텀 섹터를 찾을 수 없습니다."
        )
    return updated_sector

@router.post("/custom/{sector_id}/stock", response_model=SectorStockResponse, status_code=status.HTTP_201_CREATED)
async def add_stock_to_sector(sector_id: int, item: SectorStockCreate, svc: SectorService = Depends(get_sector_service)):
    """커스텀 섹터 내에 종목을 추가합니다."""
    try:
        stock = await svc.add_stock_to_sector(
            sector_id=sector_id,
            stock_code=item.stock_code.strip(),
            stock_name=item.stock_name.strip() if item.stock_name else None,
            shares_outstanding=item.shares_outstanding
        )
        return stock
    except ValueError as ve:
        raise HTTPException(
            status_code=404,
            detail=str(ve)
        )
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"섹터 종목 등록에 실패했습니다: {e}"
        )

@router.delete("/custom/{sector_id}/stock/{stock_code}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_stock_from_sector(sector_id: int, stock_code: str, svc: SectorService = Depends(get_sector_service)):
    """섹터 내 소속 종목을 삭제합니다."""
    success = await svc.delete_stock_from_sector(sector_id=sector_id, stock_code=stock_code)
    if not success:
        raise HTTPException(
            status_code=404,
            detail="해당 섹터 종목을 찾을 수 없습니다."
        )
    return

@router.get("/dashboard")
async def get_sector_dashboard(
    country: str = Query("KR", pattern="^(KR|US)$"),
    period: str = Query("YTD", pattern="^(YTD|1W|1M|3M|6M|Custom)$"),
    compare_index: str = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    svc: SectorService = Depends(get_sector_service),
) -> Dict[str, Any]:
    """국가, 기간, 비교지수를 설정하여 섹터 분석 수익률 대시보드 데이터를 조회합니다."""
    # 기본 비교 지수 설정
    if not compare_index:
        compare_index = "^KS11" if country.upper() == "KR" else "^GSPC"

    # 날짜 파싱
    s_date = None
    e_date = None
    if period == "Custom":
        try:
            if start_date:
                s_date = datetime.datetime.strptime(start_date, "%Y-%m-%d").date()
            if end_date:
                e_date = datetime.datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="날짜 형식이 올바르지 않습니다. YYYY-MM-DD 형식을 사용해 주세요."
            )
            
    try:
        data = await svc.get_sector_dashboard_data(
            country=country.upper(),
            period=period,
            compare_index=compare_index,
            start_date=s_date,
            end_date=e_date
        )
        return data
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"대시보드 데이터를 가져오는 데 실패했습니다: {e}"
        )
