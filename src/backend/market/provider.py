# -*- coding: utf-8 -*-
"""통합 마켓 데이터 프로바이더 파사드 (MarketDataProvider) 모듈.

국내/해외 주식 시세, 과거 일별 종가, 종목명, 환율, 시장 지수 조회를 단일화하고,
캐시 우선 조회, 실시간/장외 종가 자동 분기, 어댑터 자동 라우팅 및 결측치 보정(Forward-fill)을 제공합니다.
"""

import datetime
import logging
import os
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
from fastapi import Depends
from sqlalchemy.orm import Session

from ..database import get_db

from .calendar import MarketCalendar
from .cache import HistoricalPriceCache
from .adapters.base import MarketAdapterBase
from .adapters.fake import FakeMarketAdapter

logger = logging.getLogger(__name__)


class MarketDataProvider:
    """통합 마켓 데이터 단일 진입점 파사드 클래스입니다."""

    CASH_TICKERS = {"KRW", "USD"}
    EXCHANGE_RATE_FETCH_START_HOUR = 9
    EXCHANGE_RATE_FETCH_START_MINUTE = 30

    @classmethod
    def is_cash_ticker(cls, ticker: str) -> bool:
        """현금 티커(KRW, USD) 여부를 반환합니다."""
        return (ticker or "").strip().upper() in cls.CASH_TICKERS

    @staticmethod
    def _cash_price_entry(ticker: str) -> Dict[str, Any]:
        """현금 티커의 고정 시세(1.0) 응답 딕셔너리를 생성합니다."""
        return {
            "stock_code": ticker,
            "current_price": 1.0,
            "change_rate": 0.0,
        }

    def __init__(
        self,
        db: Session,
        calendar: Optional[MarketCalendar] = None,
        cache: Optional[HistoricalPriceCache] = None,
        kr_adapter: Optional[MarketAdapterBase] = None,
        us_adapter: Optional[MarketAdapterBase] = None,
        adapters: Optional[Dict[str, MarketAdapterBase]] = None,
    ) -> None:
        """MarketDataProvider 초기화.

        Args:
            db (Session): SQLAlchemy 데이터베이스 세션
            calendar (Optional[MarketCalendar]): 시장 캘린더 (미지정 시 기본 생성)
            cache (Optional[HistoricalPriceCache]): 시세 캐시 관리자 (미지정 시 기본 생성)
            kr_adapter (Optional[MarketAdapterBase]): 국내 시장 어댑터
            us_adapter (Optional[MarketAdapterBase]): 미국 시장 어댑터
            adapters (Optional[Dict[str, MarketAdapterBase]]): 국가 코드별 어댑터 매핑 딕셔너리
        """
        self.db = db
        self.calendar = calendar or MarketCalendar()
        self.cache = cache or HistoricalPriceCache(db=db, calendar=self.calendar)
        self.adapters: Dict[str, MarketAdapterBase] = {}

        if adapters:
            for country_key, adapter_instance in adapters.items():
                self.adapters[country_key.upper()] = adapter_instance

        if kr_adapter:
            self.adapters["KR"] = kr_adapter
        if us_adapter:
            self.adapters["US"] = us_adapter

        # 미지정된 국가의 경우 기본 FakeMarketAdapter 설정
        if "KR" not in self.adapters:
            self.adapters["KR"] = FakeMarketAdapter()
        if "US" not in self.adapters:
            self.adapters["US"] = FakeMarketAdapter()

    def resolve_country(self, ticker: str, country: Optional[str] = None) -> str:
        """티커 형식 또는 명시적 인자를 기반으로 국가 코드('KR' 또는 'US')를 판정합니다.

        Args:
            ticker (str): 종목 코드 또는 티커
            country (Optional[str]): 명시적 국가 코드 (지정 시 최우선 적용)

        Returns:
            str: 'KR' 또는 'US'
        """
        if country and country.strip():
            return country.strip().upper()

        t = (ticker or "").strip().upper()
        if not t:
            return "KR"

        # 6자리 숫자인 경우 한국 주식 코드로 판정
        if len(t) == 6 and t.isdigit():
            return "KR"

        # 코스피/코스닥 야후 티커 접미사
        if t.endswith(".KS") or t.endswith(".KQ"):
            return "KR"

        # 국내 대표 시장 지수 심볼
        if t in ("^KS11", "^KQ11", "KOSPI", "KOSDAQ", "KRX100"):
            return "KR"

        # 미국 대표 시장 지수 심볼
        if t in ("^GSPC", "^IXIC", "^DJI", "^TNX", "^VIX", "SPX", "NDX", "DJI", "COMP", "VIX"):
            return "US"

        # 그 외 알파벳 티커는 미국 주식으로 판정
        return "US"

    def get_adapter(self, country: str = "KR") -> MarketAdapterBase:
        """지정된 국가의 마켓 어댑터 인스턴스를 반환합니다.

        Args:
            country (str): 국가 코드 ('KR' 또는 'US')

        Returns:
            MarketAdapterBase: 해당 국가 어댑터 인스턴스
        """
        country_upper = (country or "KR").strip().upper()
        if country_upper not in self.adapters:
            self.adapters[country_upper] = FakeMarketAdapter()
        return self.adapters[country_upper]

    def set_adapter(self, country: str, adapter: MarketAdapterBase) -> None:
        """특정 국가의 마켓 어댑터를 등록하거나 교체합니다.

        Args:
            country (str): 국가 코드 ('KR' 또는 'US')
            adapter (MarketAdapterBase): 등록할 마켓 어댑터 인스턴스
        """
        self.adapters[(country or "KR").strip().upper()] = adapter

    def get_adapter_for_ticker(self, ticker: str, country: Optional[str] = None) -> MarketAdapterBase:
        """티커의 특성에 맞는 적절한 마켓 어댑터를 반환합니다.

        지수 심볼('^'로 시작)은 국내 증권사 REST API에서 지원하지 않으므로
        Yahoo Finance가 연동된 'US' 어댑터로 즉시 직결 라우팅합니다.

        Args:
            ticker (str): 종목 코드 또는 티커
            country (Optional[str]): 국가 코드

        Returns:
            MarketAdapterBase: 해당 티커를 처리할 마켓 어댑터 인스턴스
        """
        t = (ticker or "").strip()
        if t.startswith("^"):
            return self.get_adapter("US")
        resolved_country = self.resolve_country(ticker, country)
        return self.get_adapter(resolved_country)

    async def get_current_price(
        self,
        ticker: str,
        country: Optional[str] = None,
        force_update: bool = False
    ) -> Dict[str, Any]:
        """단일 종목의 현재가 정보를 조회합니다.

        장외 시간이고 강제 갱신이 아니며 유효한 캐시가 있으면 DB 캐시를 반환하고,
        장중이거나 강제 갱신 또는 캐시 미스인 경우 어댑터에서 조회 후 DB 캐시를 갱신합니다.

        Args:
            ticker (str): 종목 코드 또는 티커
            country (Optional[str]): 국가 코드
            force_update (bool): 캐시 무시 및 강제 갱신 여부

        Returns:
            Dict[str, Any]: {"stock_code": str, "current_price": float, "change_rate": float}
        """
        if self.is_cash_ticker(ticker):
            return self._cash_price_entry(ticker)

        resolved_country = self.resolve_country(ticker, country)
        is_open = (
            self.calendar.is_kr_market_open()
            if resolved_country == "KR"
            else self.calendar.is_us_market_open()
        )

        # 장외 시간 & 캐시 우선 조회
        if not force_update and not is_open:
            last_price = self.cache.get_last_known_price(ticker, datetime.date.today())
            if last_price is not None and last_price > 0:
                return {
                    "stock_code": ticker,
                    "current_price": float(last_price),
                    "change_rate": 0.0,
                }

        # 어댑터 호출 및 캐싱
        adapter = self.get_adapter_for_ticker(ticker, country)
        res_list = await adapter.get_current_prices([ticker])

        if res_list:
            item = res_list[0]
            price = float(item.get("current_price", 0.0))
            change_rate = float(item.get("change_rate", 0.0))
            if price > 0:
                self.cache.upsert_prices(ticker, [{"price_date": datetime.date.today(), "close_price": price}])
            return {
                "stock_code": ticker,
                "current_price": price,
                "change_rate": change_rate,
            }

        return {
            "stock_code": ticker,
            "current_price": 0.0,
            "change_rate": 0.0,
        }

    async def get_current_prices_bulk(
        self,
        tickers: List[str],
        country: Optional[str] = None,
        force_update: bool = False,
        country_map: Optional[Dict[str, str]] = None,
        price_date: Optional[datetime.date] = None,
    ) -> List[Dict[str, Any]]:
        """복수 종목의 현재가를 일괄 조회하고 입력된 티커 순서를 보존하여 반환합니다.

        Args:
            tickers (List[str]): 종목 코드 또는 티커 리스트
            country (Optional[str]): 공통 국가 코드 (미지정 시 종목별 자동 판정)
            force_update (bool): 캐시 무시 및 강제 갱신 여부
            country_map (Optional[Dict[str, str]]): 티커별 명시적 국가 코드 매핑
            price_date (Optional[datetime.date]): 캐시 저장 기준일 (미지정 시 오늘 날짜)

        Returns:
            List[Dict[str, Any]]: 현재가 정보 목록
        """
        if not tickers:
            return []

        cache_date = price_date or datetime.date.today()
        result_map: Dict[str, Dict[str, Any]] = {}
        to_fetch: Dict[str, List[str]] = {}

        for ticker in tickers:
            if self.is_cash_ticker(ticker):
                result_map[ticker] = self._cash_price_entry(ticker)
                continue

            explicit_country = (country_map or {}).get(ticker) or country
            c = self.resolve_country(ticker, explicit_country)
            is_open = (
                self.calendar.is_kr_market_open()
                if c == "KR"
                else self.calendar.is_us_market_open()
            )

            hit_cache = False
            if not force_update and not is_open:
                last_price = self.cache.get_last_known_price(ticker, cache_date)
                if last_price is not None and last_price > 0:
                    result_map[ticker] = {
                        "stock_code": ticker,
                        "current_price": float(last_price),
                        "change_rate": 0.0,
                    }
                    hit_cache = True

            if not hit_cache:
                adapter_key = "US" if (ticker or "").strip().startswith("^") else c
                to_fetch.setdefault(adapter_key, []).append(ticker)

        # 국가/어댑터별 일괄 요청
        for adapter_key, t_list in to_fetch.items():
            if not t_list:
                continue
            adapter = self.get_adapter(adapter_key)
            res_list = await adapter.get_current_prices(t_list)
            for item in res_list:
                code = item.get("stock_code") or item.get("ticker")
                price = float(item.get("current_price", 0.0))
                change_rate = float(item.get("change_rate", 0.0))
                if code:
                    if price > 0:
                        self.cache.upsert_prices(code, [{"price_date": cache_date, "close_price": price}])
                    result_map[code] = {
                        "stock_code": code,
                        "current_price": price,
                        "change_rate": change_rate,
                    }

        # 원래 입력 순서대로 반환
        results: List[Dict[str, Any]] = []
        for t in tickers:
            if t in result_map:
                results.append(result_map[t])
            else:
                results.append({
                    "stock_code": t,
                    "current_price": 0.0,
                    "change_rate": 0.0,
                })
        return results

    async def get_historical_prices(
        self,
        ticker: str,
        start_date: datetime.date,
        end_date: datetime.date,
        country: Optional[str] = None,
        fill_missing: bool = True
    ) -> List[Dict[str, Any]]:
        """지정된 기간의 일별 종가 시계열 데이터를 조회합니다.

        캐시에 누락된 영업일 구간만 어댑터에 요청하여 DB에 적재한 뒤,
        요청 옵션에 따라 Forward-fill 보정을 거쳐 반환합니다.

        Args:
            ticker (str): 종목 코드 또는 티커
            start_date (datetime.date): 조회 시작일
            end_date (datetime.date): 조회 종료일
            country (Optional[str]): 국가 코드
            fill_missing (bool): 비영업일/결측치 직전 종가 보정 적용 여부

        Returns:
            List[Dict[str, Any]]: [{'price_date': date, 'close_price': float}] 형태의 정렬된 시계열 데이터
        """
        if start_date > end_date:
            return []

        resolved_country = self.resolve_country(ticker, country)

        # 1. 누락 구간 식별 및 어댑터 보충 요청
        missing_ranges = self.cache.find_missing_ranges(ticker, start_date, end_date, country=resolved_country)
        if missing_ranges:
            adapter = self.get_adapter_for_ticker(ticker, country)
            today = datetime.date.today()
            for r_start, r_end in missing_ranges:
                fetched = await adapter.get_historical_prices(ticker, r_start, r_end)
                if fetched:
                    self.cache.upsert_prices(ticker, fetched)
                else:
                    # 과거 거래일(오늘 이전)에 대해 외부 API 조회가 빈 결과인 경우 0.0으로 Negative Caching
                    past_days = [
                        d for d in self.calendar.get_trading_days(r_start, r_end, country=resolved_country)
                        if d < today
                    ]
                    if past_days:
                        negative_entries = [{"price_date": d, "close_price": 0.0} for d in past_days]
                        self.cache.upsert_prices(ticker, negative_entries)

        # 2. 캐시에서 전체 기간 시세 조회
        cached_models = self.cache.get_cached_prices(ticker, start_date, end_date)
        raw_prices = [
            {"price_date": m.price_date, "close_price": m.close_price}
            for m in cached_models
        ]

        if not fill_missing:
            return raw_prices

        # 3. Forward Fill 보정 적용
        trading_days = self.calendar.get_trading_days(start_date, end_date, country=resolved_country)
        fallback = self.cache.get_last_known_price(ticker, start_date - datetime.timedelta(days=1))
        return self.cache.apply_forward_fill(raw_prices, trading_days, fallback_price=fallback)

    async def get_historical_price_on_date(
        self,
        ticker: str,
        target_date: datetime.date,
        country: Optional[str] = None,
        fill_missing: bool = True,
    ) -> float:
        """특정 일자의 종가를 조회합니다.

        비영업일/휴일 요청 시 정책(fill_missing=True)에 따라 직전 영업일 종가로 보정하여 반환합니다.

        Args:
            ticker (str): 종목 코드 또는 티커
            target_date (datetime.date): 조회 대상 일자
            country (Optional[str]): 국가 코드
            fill_missing (bool): 결측치 직전 영업일 종가 보정 여부 (기본값: True)

        Returns:
            float: 종가 (조회 실패 시 0.0)
        """
        if self.is_cash_ticker(ticker):
            return 1.0

        # start_date를 target_date보다 여유 있게 설정하여 Forward-fill 기준점을 확보
        if fill_missing:
            # 7일 전부터 조회하여 직전 거래일 가격을 확보
            lookback_start = target_date - datetime.timedelta(days=7)
            prices = await self.get_historical_prices(
                ticker=ticker,
                start_date=lookback_start,
                end_date=target_date,
                country=country,
                fill_missing=True,
            )
            # target_date에 해당하는 데이터 또는 가장 최근 데이터 반환
            for p in reversed(prices):
                if p["price_date"] <= target_date:
                    return float(p.get("close_price", 0.0))
            return 0.0
        else:
            prices = await self.get_historical_prices(
                ticker=ticker,
                start_date=target_date,
                end_date=target_date,
                country=country,
                fill_missing=False,
            )
            if prices:
                return float(prices[0].get("close_price", 0.0))
            return 0.0

    async def get_stock_name(self, ticker: str, country: Optional[str] = None) -> Optional[str]:
        """종목명을 조회합니다.

        Args:
            ticker (str): 종목 코드 또는 티커
            country (Optional[str]): 국가 코드

        Returns:
            Optional[str]: 종목명 또는 None
        """
        resolved_country = self.resolve_country(ticker, country)
        adapter = self.get_adapter(resolved_country)
        return await adapter.get_stock_name(ticker)

    async def get_exchange_rate(
        self,
        sell_currency: str = "USD",
        buy_currency: str = "KRW",
        target_date: Optional[datetime.date] = None,
        force_update: bool = False,
    ) -> Optional[float]:
        """키움증권(KR 어댑터)을 통해 환율을 조회합니다. 기준 일자가 지정되면 DB 캐시를 우선 조회하고 캐싱합니다.

        외부 fallback(yfinance 등) 없이 키움 API 단일 소스로 조회하며, 실패 시 명확히 None을 반환합니다.

        Args:
            sell_currency (str): 매도 통화 (기본값: 'USD')
            buy_currency (str): 매수 통화 (기본값: 'KRW')
            target_date (Optional[datetime.date]): 환율 기준 일자 (None일 경우 실시간)
            force_update (bool): DB 캐시 무시 및 강제 갱신 여부

        Returns:
            Optional[float]: 환율 또는 None (조회 실패 시)
        """
        sell = sell_currency.upper()
        buy = buy_currency.upper()

        if sell == buy:
            return 1.0

        from src.backend.models import ExchangeRate

        # 1. 특정 일자 환율 조회 시 DB 캐시 확인 (force_update가 아닐 때)
        if not force_update and target_date is not None and self.db is not None:
            db_rate = (
                self.db.query(ExchangeRate)
                .filter(ExchangeRate.date == target_date, ExchangeRate.currency == sell)
                .first()
            )
            if db_rate and db_rate.rate > 0.0:
                return float(db_rate.rate)

        # 2. KR 어댑터(키움 API)에서 환율 단일 조회 (fallback 미사용)
        adapter = self.get_adapter("KR")
        rate = await adapter.get_exchange_rate(sell_currency=sell, buy_currency=buy, target_date=target_date)
        if rate is None or rate <= 0.0:
            logger.warning("키움 API 환율 조회 실패 (%s/%s, target_date=%s): fallback 없이 실패 처리", sell, buy, target_date)
            return None

        # 3. 조회 성공 시 DB 캐시 저장
        if rate is not None and rate > 0.0 and target_date is not None and self.db is not None:
            try:
                existing = (
                    self.db.query(ExchangeRate)
                    .filter(ExchangeRate.date == target_date, ExchangeRate.currency == sell)
                    .first()
                )
                if existing:
                    existing.rate = rate
                else:
                    self.db.add(ExchangeRate(date=target_date, currency=sell, rate=rate))
                self.db.commit()
            except Exception:
                self.db.rollback()

        return rate

    async def get_market_indices(self, country: str = "KR") -> List[Dict[str, Any]]:
        """국가별 주요 시장 지수 목록을 조회합니다.

        Args:
            country (str): 국가 코드 ('KR' 또는 'US')

        Returns:
            List[Dict[str, Any]]: 시장 지수 리스트
        """
        country_upper = (country or "KR").strip().upper()
        adapter = self.get_adapter(country_upper)
        indices = await adapter.get_market_indices(country=country_upper)

        # 어댑터에서 가격이 모두 0.0이거나 비어있을 경우 YahooFinance(us_adapter) fallback 시도
        if not indices or all(item.get("current_price", 0.0) == 0.0 for item in indices):
            us_adapter = self.get_adapter("US")
            if us_adapter != adapter:
                fallback_indices = await us_adapter.get_market_indices(country=country_upper)
                if fallback_indices and any(item.get("current_price", 0.0) > 0.0 for item in fallback_indices):
                    return fallback_indices

        return indices

    async def get_prices_on_date_bulk(
        self,
        tickers: List[str],
        target_date: Optional[datetime.date] = None,
        country: Optional[str] = None,
        country_map: Optional[Dict[str, str]] = None,
        force_update: bool = False,
    ) -> Dict[str, float]:
        """기준일(또는 현재)에 대한 복수 종목 시세를 현금 티커(KRW/USD=1.0)를 포함해 일괄 조회합니다.

        Args:
            tickers (List[str]): 종목 코드 또는 티커 리스트
            target_date (Optional[datetime.date]): 조회 기준일 (None 또는 오늘 이상이면 현재가 조회)
            country (Optional[str]): 공통 국가 코드
            country_map (Optional[Dict[str, str]]): 티커별 국가 코드 매핑
            force_update (bool): 현재가 조회 시 캐시 무시 여부

        Returns:
            Dict[str, float]: {ticker: price} 매핑 딕셔너리
        """
        if not tickers:
            return {}

        if target_date is None or target_date >= datetime.date.today():
            bulk_res = await self.get_current_prices_bulk(
                tickers,
                country=country,
                force_update=force_update,
                country_map=country_map,
            )
            return {
                item["stock_code"]: float(item.get("current_price", 0.0))
                for item in bulk_res
            }

        price_map: Dict[str, float] = {}
        for ticker in tickers:
            if self.is_cash_ticker(ticker):
                price_map[ticker] = 1.0
                continue
            explicit_country = (country_map or {}).get(ticker) or country
            price_map[ticker] = await self.get_historical_price_on_date(
                ticker,
                target_date,
                country=explicit_country,
                fill_missing=True,
            )
        return price_map

    def _query_latest_db_exchange_rate(
        self,
        currency: str,
        max_date: Optional[datetime.date] = None,
    ) -> Optional[float]:
        """DB에서 지정 통화의 최근 환율(선택적으로 max_date 이하)을 조회합니다."""
        if self.db is None:
            return None

        from src.backend.models import ExchangeRate

        query = self.db.query(ExchangeRate).filter(ExchangeRate.currency == currency)
        if max_date is not None:
            query = query.filter(ExchangeRate.date <= max_date)
        row = query.order_by(ExchangeRate.date.desc(), ExchangeRate.id.desc()).first()
        if row and row.rate > 0.0:
            return float(row.rate)
        return None

    async def get_effective_exchange_rate(
        self,
        sell_currency: str = "USD",
        buy_currency: str = "KRW",
        target_date: Optional[datetime.date] = None,
        default_rate: float = 1350.0,
        force_update: bool = False,
    ) -> float:
        """기준일 이하 최근 환율을 DB 캐시 및 어댑터에서 조회하고, 실패 시 기본값으로 폴백합니다.

        Args:
            sell_currency (str): 매도 통화 (기본값: 'USD')
            buy_currency (str): 매수 통화 (기본값: 'KRW')
            target_date (Optional[datetime.date]): 환율 기준 일자 (None일 경우 최신 환율)
            default_rate (float): 모든 조회 실패 시 반환할 기본 환율 (기본값: 1350.0)
            force_update (bool): DB 캐시 무시 및 강제 갱신 여부

        Returns:
            float: 유효 환율
        """
        sell = sell_currency.upper()
        buy = buy_currency.upper()
        if sell == buy:
            return 1.0

        if target_date is None and not force_update:
            cached = self._query_latest_db_exchange_rate(sell)
            if cached is not None:
                return cached

        rate = await self.get_exchange_rate(
            sell_currency=sell,
            buy_currency=buy,
            target_date=target_date,
            force_update=force_update,
        )
        if rate is not None and rate > 0.0:
            return float(rate)

        fallback_db = self._query_latest_db_exchange_rate(sell, max_date=target_date)
        if fallback_db is not None:
            return fallback_db

        return float(default_rate)

    async def search_stocks(
        self,
        query: str,
        country: str = "KR",
        limit: int = 20,
    ) -> List[Dict[str, str]]:
        """국가별 종목을 검색합니다. KR은 DB 마스터를 우선 조회하고 미존재 시 어댑터에 위임합니다.

        Args:
            query (str): 종목 코드 또는 종목명 검색어
            country (str): 국가 코드 ('KR' 또는 'US')
            limit (int): 최대 반환 건수

        Returns:
            List[Dict[str, str]]: [{"stock_code": str, "stock_name": str, "market": str}, ...]
        """
        country_upper = (country or "KR").strip().upper()
        if country_upper == "KR" and self.db is not None:
            from sqlalchemy import or_
            from src.backend.models import Stock

            pattern = f"%{query}%"
            rows = (
                self.db.query(Stock)
                .filter(
                    or_(
                        Stock.stock_code.ilike(pattern),
                        Stock.stock_name.ilike(pattern),
                    )
                )
                .limit(limit)
                .all()
            )
            if rows:
                return [
                    {
                        "stock_code": s.stock_code,
                        "stock_name": s.stock_name,
                        "market": s.market,
                    }
                    for s in rows
                ]

        adapter = self.get_adapter(country_upper)
        return await adapter.search_stocks(query, limit=limit)

    async def get_shares_outstanding(
        self,
        ticker: str,
        country: Optional[str] = None,
    ) -> float:
        """종목의 발행주식수를 국가 어댑터를 통해 조회합니다.

        Args:
            ticker (str): 종목 코드 또는 티커
            country (Optional[str]): 국가 코드

        Returns:
            float: 발행주식수 (실패 시 0.0)
        """
        resolved_country = self.resolve_country(ticker, country)
        adapter = self.get_adapter(resolved_country)
        return await adapter.get_shares_outstanding(ticker)

    async def refresh_all_market_prices(
        self,
        is_manual: bool = False,
        now: Optional[datetime.datetime] = None,
        task_manager: Any = None,
    ) -> Dict[str, Any]:
        """지수, 보유 자산, 관심 종목 시세 및 환율을 국가별 기준일에 맞춰 일괄 갱신합니다.

        Args:
            is_manual (bool): 수동 시세 새로고침 여부 (True일 경우 환율 자동 수집 제외)
            now (Optional[datetime.datetime]): 기준 일시 (미지정 시 현재 KST 시각)
            task_manager (Any): 환율 수집 상태 기록용 태스크 매니저 (선택)

        Returns:
            Dict[str, Any]: {"kr_updated": int, "us_updated": int, "skipped": bool}
        """
        from src.backend.models import Asset, ExchangeRate, Watchlist

        seoul_tz = ZoneInfo("Asia/Seoul")
        ny_tz = ZoneInfo("America/New_York")
        if now is None:
            now_kst = datetime.datetime.now(seoul_tz)
        elif now.tzinfo is None:
            now_kst = now.replace(tzinfo=seoul_tz)
        else:
            now_kst = now.astimezone(seoul_tz)
        now_est = now_kst.astimezone(ny_tz)

        today_kr = now_kst.date()
        today_us = now_est.date()

        is_kr_holiday = self.calendar.is_market_holiday(today_kr, "KR")
        is_us_holiday = self.calendar.is_market_holiday(today_us, "US")

        # 한국시간 오전 9시 30분 이후이며 수동 갱신이 아니고 한국 영업일일 때 당일 환율 자동 수집
        is_after_fetch_time = (
            now_kst.hour > self.EXCHANGE_RATE_FETCH_START_HOUR
            or (
                now_kst.hour == self.EXCHANGE_RATE_FETCH_START_HOUR
                and now_kst.minute >= self.EXCHANGE_RATE_FETCH_START_MINUTE
            )
        )
        if not is_manual and is_after_fetch_time and not is_kr_holiday:
            try:
                exists = (
                    self.db.query(ExchangeRate)
                    .filter(
                        ExchangeRate.date == today_kr,
                        ExchangeRate.currency == "USD",
                    )
                    .first()
                )
                if not exists:
                    rate_res = await self.get_exchange_rate(
                        sell_currency="USD",
                        buy_currency="KRW",
                        target_date=today_kr,
                        force_update=True,
                    )
                    if task_manager is not None:
                        if rate_res is not None and rate_res > 0.0:
                            task_manager.update_task_success("exchange_rate_update")
                        else:
                            err_msg = f"{today_kr} 자 키움 API 환율 자동 수집 실패 (오전 9시 30분 시도)"
                            task_manager.update_task_error("exchange_rate_update", err_msg)
            except Exception as e:
                logger.error("백그라운드 환율 업데이트 중 오류: %s", e)
                if task_manager is not None:
                    task_manager.update_task_error("exchange_rate_update", str(e))

        if is_kr_holiday and is_us_holiday:
            logger.info("한국(%s) 및 미국(%s) 모두 휴장일입니다. 백그라운드 시세 업데이트를 생략합니다.", today_kr, today_us)
            return {"kr_updated": 0, "us_updated": 0, "skipped": True}

        db_assets = self.db.query(Asset).filter(Asset.major_category != "현금").all()
        db_watchlist = self.db.query(Watchlist).all()

        kr_codes = set()
        us_symbols = set()

        if not is_kr_holiday:
            kr_codes.update(["^KS11", "^KQ11"])
        if not is_us_holiday:
            us_symbols.update(["^GSPC", "^IXIC"])

        for asset in db_assets:
            if asset.country == "KR" and not is_kr_holiday:
                kr_codes.add(asset.ticker)
            elif asset.country == "US" and not is_us_holiday:
                us_symbols.add(asset.ticker)

        for item in db_watchlist:
            if item.country == "KR" and not is_kr_holiday:
                kr_codes.add(item.stock_code)
            elif item.country == "US" and not is_us_holiday:
                us_symbols.add(item.stock_code)

        updated_counts = {"KR": 0, "US": 0}
        market_batches = (
            ("KR", kr_codes, today_kr, "한국"),
            ("US", us_symbols, today_us, "미국"),
        )
        for country_code, codes, ref_date, label in market_batches:
            if not codes:
                continue
            try:
                res = await self.get_current_prices_bulk(
                    sorted(codes),
                    country=country_code,
                    force_update=True,
                    price_date=ref_date,
                )
                updated_counts[country_code] = sum(
                    1 for item in res if item.get("current_price", 0.0) > 0.0
                )
            except Exception as e:
                logger.error("%s 주식/지수 백그라운드 시세 업데이트 실패: %s", label, e)

        return {
            "kr_updated": updated_counts["KR"],
            "us_updated": updated_counts["US"],
            "skipped": False,
        }


def create_default_market_provider(db: Session) -> MarketDataProvider:
    """기본 어댑터(KiwoomAdapter, YahooFinanceAdapter 또는 FakeMarketAdapter)가 연결된 MarketDataProvider를 생성합니다.

    Args:
        db (Session): SQLAlchemy 데이터베이스 세션

    Returns:
        MarketDataProvider: 기본 프로바이더 인스턴스
    """
    if os.getenv("ASSET_MANAGER_MARKET_ADAPTER", "").lower() == "fake":
        from .adapters.fake import create_default_fake_adapter

        fake_adapter = create_default_fake_adapter()
        return MarketDataProvider(
            db=db,
            kr_adapter=fake_adapter,
            us_adapter=fake_adapter,
        )

    from .adapters.kiwoom import KiwoomAdapter
    from .adapters.yfinance import YahooFinanceAdapter

    return MarketDataProvider(
        db=db,
        kr_adapter=KiwoomAdapter(),
        us_adapter=YahooFinanceAdapter(),
    )


def get_market_provider(db: Session = Depends(get_db)) -> MarketDataProvider:
    """FastAPI DI(Depends)용 MarketDataProvider 팩토리입니다.

    Args:
        db (Session): Depends(get_db)로 주입되는 데이터베이스 세션

    Returns:
        MarketDataProvider: 요청 스코프 마켓 데이터 프로바이더
    """
    return create_default_market_provider(db)

