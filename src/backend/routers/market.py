# -*- coding: utf-8 -*-
"""시장 지수 정보 및 거래소 휴장일 판정을 처리하는 라우터 모듈입니다.

코스피(KOSPI), 코스닥(KOSDAQ)의 현재 지수와 전일 대비 등락률을 조회하고,
한국거래소(KRX) 및 미국 뉴욕증시(NYSE)의 특정 일자 휴장일 여부를 판정합니다.
"""

import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..market import MarketCalendar, MarketDataProvider, get_market_provider
from ..schemas.settings import RebalancingAlertSettingSection
from ..services import market_query_service
from ..services.market_analysis_service import MarketAnalysisService
from ..services.market_query_service import MarketQueryError
from ..services.rebalancing_signal_service import (
    SignalEventType,
    SignalPhase,
    get_rebalancing_signal_status,
)

router = APIRouter(prefix="/api/market", tags=["market"])


class MarketHistoryItem(BaseModel):
    """시장 지수 일자별 가격 정보를 나타내는 Pydantic 모델입니다.

    Attributes:
        date: 날짜 (YYYY-MM-DD)
        close_price: 종가 또는 실시간 현재가
    """

    date: str = Field(..., description="날짜 (YYYY-MM-DD)")
    close_price: float = Field(..., description="종가 또는 실시간 현재가")


class MarketIndexItem(BaseModel):
    """시장 지수 정보를 나타내는 Pydantic 모델입니다.

    Attributes:
        index_name: 지수 명칭 (KOSPI, KOSDAQ, S&P 500, NASDAQ, DOW JONES 등)
        current_price: 현재 지수 값
        change_rate: 전일 대비 등락률 (%)
    """

    index_name: str = Field(..., description="지수 명칭 (KOSPI, KOSDAQ, S&P 500, NASDAQ, DOW JONES 등)")
    current_price: float = Field(..., description="현재 지수 값")
    change_rate: float = Field(..., description="전일 대비 등락률 (%)")


class MarketHolidayResponse(BaseModel):
    """시장 휴장일 여부 응답 정보를 나타내는 Pydantic 모델입니다.

    Attributes:
        date: 검증 대상 날짜 (YYYY-MM-DD)
        country: 국가 코드 (KR 또는 US)
        is_holiday: 휴장일 여부 (True인 경우 휴장일)
        description: 휴장 사유 또는 영업일 표시
    """

    date: str = Field(..., description="검증 대상 날짜 (YYYY-MM-DD)")
    country: str = Field(..., description="국가 코드 (KR 또는 US)")
    is_holiday: bool = Field(..., description="휴장일 여부")
    description: str = Field(..., description="휴장 사유 또는 영업일")


class RebalancingCycleStateResponse(BaseModel):
    """영속화된 동적 리밸런싱 알림 사이클 상태를 나타내는 Pydantic 모델입니다."""

    active_confirmed_stage: int = Field(..., description="현재 사이클 확정 최고 단계 (0~3)")
    notified_initial_stage: int = Field(..., description="최초 도달 알림 발송 최고 단계 (0~3)")
    notified_confirmed_stage: int = Field(..., description="확정 알림 발송 최고 단계 (0~3)")
    last_initial_alert_date: Optional[str] = Field(None, description="직전 1차 알림 기준 미국 거래일")
    last_checked_market_date: Optional[str] = Field(None, description="마지막 평가 완료 미국 거래일")
    last_event_type: Optional[SignalEventType] = Field(None, description="마지막 발생 이벤트 유형")
    last_event_at: Optional[str] = Field(None, description="마지막 발생 이벤트 시각 (ISO)")


class RebalancingSignalResponse(BaseModel):
    """동적 리밸런싱 현재 신호 현황 조회 응답 스키마입니다."""

    latest_market_date: Optional[str] = Field(None, description="최신 평가 기준 미국 거래일")
    sp500_close: Optional[float] = Field(None, description="S&P 500 최신 종가")
    sp500_ath: Optional[float] = Field(None, description="S&P 500 누적 사상 최고가(ATH)")
    mdd_pct: Optional[float] = Field(None, description="ATH 대비 낙폭 (%)")
    vix: Optional[float] = Field(None, description="최신 VIX 지수")
    recent_max_vix: Optional[float] = Field(None, description="최근 N거래일 최고 VIX 지수")
    vix_lookback_days: int = Field(..., description="VIX 터치 판정 기간 (거래일)")
    phase: SignalPhase = Field(..., description="현재 판정 국면 코드")
    phase_label: str = Field(..., description="현재 판정 국면 표시명")
    raw_stage: int = Field(..., description="당일 원시 공포 단계 (0~3)")
    confirmed_stage: int = Field(..., description="현재 확정 공포 단계 (0~3)")
    target_stock_ratio: float = Field(..., description="현재 국면 목표 주식 비중 (%)")
    consecutive_days: Dict[str, int] = Field(..., description="단계별 연속 유지 거래일수")
    recovery_consecutive_days: int = Field(..., description="환원 조건 연속 안착 거래일수")
    portfolio_stock_ratio: Optional[float] = Field(None, description="현재 포트폴리오 참고 주식 비중 (%)")
    cycle_state: RebalancingCycleStateResponse = Field(..., description="영속 사이클 상태")
    thresholds: RebalancingAlertSettingSection = Field(..., description="현재 적용 중인 알림 기준표")


# 국가별 시장 기준 시간대 및 공휴일 매핑 (MarketCalendar 참조)
COUNTRY_TIMEZONES = MarketCalendar.COUNTRY_TIMEZONES
HOLIDAY_NAME_MAP = MarketCalendar.HOLIDAY_NAME_MAP


@router.get("/indices", response_model=List[MarketIndexItem])
async def get_market_indices(
    country: str = Query("KR", description="국가 코드 (KR 또는 US)"),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """지정된 국가의 주요 시장 지수와 전일 대비 등락률을 조회합니다."""
    try:
        items = await market_query_service.get_market_indices(provider=provider, country=country)
        return [MarketIndexItem(**item) for item in items]
    except MarketQueryError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.get("/holiday", response_model=MarketHolidayResponse)
async def check_market_holiday(
    date: Optional[str] = Query(None, description="조회 대상 날짜 (YYYY-MM-DD, 조회 대상 국가 기준의 현지 날짜)"),
    country: str = Query("KR", description="국가 코드 (KR 또는 US)"),
):
    """특정 날짜의 주식 시장 휴장일 여부를 판정합니다."""
    try:
        now_utc = datetime.datetime.now(datetime.timezone.utc) if not date else None
        result = market_query_service.check_market_holiday(
            date_str=date,
            country=country,
            now=now_utc,
        )
        return MarketHolidayResponse(**result)
    except MarketQueryError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.get("/analysis/historical")
async def get_market_analysis_historical(
    ticker: str = Query(..., description="조회할 지수 티커"),
    start_date: Optional[str] = Query(None, description="시작일 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="종료일 (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """특정 지수의 역사적 시계열 데이터 및 MDD 추이를 조회합니다."""
    try:
        today = datetime.date.today()
        s_date = datetime.datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else datetime.date(2020, 1, 1)
        e_date = datetime.datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else today

        service = MarketAnalysisService(db, provider=provider)
        return await service.get_historical_data(ticker, s_date, e_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="날짜 형식이 잘못되었습니다. YYYY-MM-DD 형식을 사용해 주세요.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"데이터 조회 중 오류가 발생했습니다: {str(e)}")


@router.get("/analysis/stats")
async def get_market_analysis_stats(
    ticker: str = Query(..., description="조회할 지수 티커"),
    start_date: Optional[str] = Query(None, description="시작일 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="종료일 (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """특정 지수의 연도별/월별 성과 통계(수익률, 지수, MDD)를 조회합니다."""
    try:
        today = datetime.date.today()
        s_date = datetime.datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else datetime.date(2020, 1, 1)
        e_date = datetime.datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else today

        service = MarketAnalysisService(db, provider=provider)
        return await service.get_monthly_and_yearly_stats(ticker, s_date, e_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="날짜 형식이 잘못되었습니다. YYYY-MM-DD 형식을 사용해 주세요.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"통계 조회 중 오류가 발생했습니다: {str(e)}")


@router.get("/analysis/comparison")
async def get_market_analysis_comparison(
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """4대 지수의 연도별 수익률 비교 데이터를 조회합니다."""
    try:
        service = MarketAnalysisService(db, provider=provider)
        return await service.get_index_comparison_table()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"지수 비교 테이블 조회 중 오류가 발생했습니다: {str(e)}")


@router.get("/analysis/exchange-rate")
async def get_market_analysis_exchange_rate(
    start_date: Optional[str] = Query(None, description="시작일 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="종료일 (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """원/달러(USD/KRW) 환율 및 달러인덱스(DXY) 시계열과 고점/저점 대비 통계를 조회합니다."""
    try:
        today = datetime.date.today()
        e_date = datetime.datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else today
        if start_date:
            s_date = datetime.datetime.strptime(start_date, "%Y-%m-%d").date()
        else:
            try:
                s_date = e_date.replace(year=e_date.year - 3)
            except ValueError:
                s_date = e_date - datetime.timedelta(days=365 * 3)

        service = MarketAnalysisService(db, provider=provider)
        return await service.get_exchange_rate_analysis(s_date, e_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="날짜 형식이 잘못되었습니다. YYYY-MM-DD 형식을 사용해 주세요.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"환율 분석 데이터 조회 중 오류가 발생했습니다: {str(e)}")


@router.get("/history", response_model=Dict[str, List[MarketHistoryItem]])
async def get_market_history(
    tickers: str = Query(..., description="조회할 지수 티커 (콤마로 구분, 예: ^KS11,^GSPC)"),
    start_date: Optional[str] = Query(None, description="시작일 (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="종료일 (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """지정된 지수 티커들의 기간별 역사적 가격 및 실시간 현재가를 통합하여 조회합니다."""
    try:
        raw_results = await market_query_service.get_market_history(
            db=db,
            provider=provider,
            tickers=tickers,
            start_date=start_date,
            end_date=end_date,
        )
        return {
            ticker: [MarketHistoryItem(**item) for item in items]
            for ticker, items in raw_results.items()
        }
    except MarketQueryError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.get("/rebalancing-signal", response_model=RebalancingSignalResponse)
async def get_rebalancing_signal(
    db: Session = Depends(get_db),
    provider: MarketDataProvider = Depends(get_market_provider),
):
    """동적 리밸런싱 현재 시장 신호, 사이클 상태, 기준표 및 포트폴리오 참고 주식 비중을 조회합니다."""
    return await get_rebalancing_signal_status(db=db, provider=provider)
