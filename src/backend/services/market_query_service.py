# -*- coding: utf-8 -*-
"""시장 지수 조회, 국가별 타임존 휴장일 판정, 시계열+실시간 병합 및 시세 갱신 쿨다운 모듈입니다.

FastAPI 등 HTTP 계층에 의존하지 않고 타입화된 도메인 예외로 오류를 보고합니다.
"""

from collections.abc import Sequence
import datetime
import logging
from typing import Any
import zoneinfo

from sqlalchemy.orm import Session

from ..market import MarketCalendar, MarketDataProvider
from .benchmark_service import BenchmarkService

logger = logging.getLogger(__name__)

SUPPORTED_COUNTRIES = ("KR", "US")
DEFAULT_MANUAL_REFRESH_COOLDOWN = datetime.timedelta(minutes=1)
_DEFAULT_INDEX_NAMES: dict[str, tuple[str, ...]] = {
    "KR": ("KOSPI", "KOSDAQ"),
    "US": ("S&P 500", "NASDAQ", "DOW JONES"),
}


class MarketQueryError(ValueError):
    """시장 조회 도메인 모듈의 기본 예외 클래스입니다."""


class UnsupportedCountryError(MarketQueryError):
    """지원하지 않는 국가 코드 요청 시 발생하는 예외입니다."""


class InvalidMarketDateError(MarketQueryError):
    """YYYY-MM-DD 형식이 아닌 날짜 요청 시 발생하는 예외입니다."""


class EmptyTickersError(MarketQueryError):
    """조회할 티커 목록이 비어 있을 때 발생하는 예외입니다."""


def _normalize_country(country: str) -> str:
    """국가 코드를 대문자로 정규화하고 지원 여부를 검증합니다."""
    country_upper = country.upper()
    if country_upper not in SUPPORTED_COUNTRIES:
        raise UnsupportedCountryError("지원하지 않는 국가 코드입니다. KR 또는 US를 입력해 주세요.")
    return country_upper


def _parse_date(value: str | datetime.date | None, default: datetime.date) -> datetime.date:
    """날짜 문자열 또는 date 객체를 검증하여 반환합니다."""
    if not value:
        return default
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return value
    try:
        return datetime.datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError) as exc:
        raise InvalidMarketDateError(
            "날짜 형식이 잘못되었습니다. YYYY-MM-DD 형식을 사용해 주세요."
        ) from exc


async def get_market_indices(
    provider: MarketDataProvider,
    country: str = "KR",
) -> list[dict[str, Any]]:
    """지정된 국가의 주요 시장 지수와 등락률을 조회합니다.

    프로바이더 호출 실패 시 국가별 기본 0.0 지수 목록을 반환합니다.

    Args:
        provider: 마켓 데이터 프로바이더
        country: 국가 코드 ('KR' 또는 'US', 대소문자 무관)

    Returns:
        ``index_name``, ``current_price``, ``change_rate`` 딕셔너리 목록

    Raises:
        UnsupportedCountryError: 지원하지 않는 국가 코드인 경우
    """
    country_upper = _normalize_country(country)
    try:
        raw_indices = await provider.get_market_indices(country=country_upper)
        return [
            {
                "index_name": item.get("index_name", ""),
                "current_price": float(item.get("current_price", 0.0)),
                "change_rate": float(item.get("change_rate", 0.0)),
            }
            for item in raw_indices
        ]
    except Exception as exc:
        logger.warning("지수 데이터 가져오기 실패 (%s): %s", country_upper, exc)
        return [
            {"index_name": name, "current_price": 0.0, "change_rate": 0.0}
            for name in _DEFAULT_INDEX_NAMES[country_upper]
        ]


def check_market_holiday(
    date_str: str | None = None,
    country: str = "KR",
    *,
    now: datetime.datetime | None = None,
) -> dict[str, Any]:
    """특정 날짜(미지정 시 국가별 현지 당일)의 시장 휴장일 여부를 판정합니다.

    Args:
        date_str: 조회 대상 날짜 (YYYY-MM-DD, 현지 기준). 생략 시 현재 현지 날짜 사용
        country: 국가 코드 ('KR' 또는 'US', 대소문자 무관)
        now: 기준 시각 (생략 시 현재 시각). 타임존이 있으면 해당 국가 타임존으로 변환

    Returns:
        ``date``, ``country``, ``is_holiday``, ``description`` 딕셔너리

    Raises:
        UnsupportedCountryError: 지원하지 않는 국가 코드인 경우
        InvalidMarketDateError: 날짜 형식이 잘못된 경우
    """
    country_upper = _normalize_country(country)
    if not date_str:
        tz_name = MarketCalendar.COUNTRY_TIMEZONES.get(country_upper, "Asia/Seoul")
        try:
            local_tz = zoneinfo.ZoneInfo(tz_name)
        except Exception:
            local_tz = zoneinfo.ZoneInfo("Asia/Seoul")
        if now is not None:
            local_now = now.astimezone(local_tz) if now.tzinfo is not None else now
        else:
            local_now = datetime.datetime.now(local_tz)
        target_date = local_now.date()
    else:
        target_date = _parse_date(date_str, datetime.date.today())

    holiday_reason = MarketCalendar.get_market_holiday_info(target_date, country=country_upper)
    return {
        "date": target_date.strftime("%Y-%m-%d"),
        "country": country_upper,
        "is_holiday": bool(holiday_reason),
        "description": holiday_reason or "영업일",
    }


async def get_market_history(
    db: Session,
    provider: MarketDataProvider,
    tickers: str | Sequence[str],
    start_date: str | datetime.date | None = None,
    end_date: str | datetime.date | None = None,
    *,
    today: datetime.date | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """시장 지수 티커들의 기간별 종가 시계열과 당일 실시간 현재가를 병합해 반환합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션
        provider: 마켓 데이터 프로바이더
        tickers: 콤마 구분 문자열 또는 티커 시퀀스
        start_date: 조회 시작일 (생략 시 오늘 기준 30일 전)
        end_date: 조회 종료일 (생략 시 오늘)
        today: 기준 오늘 날짜 (테스트/재현용, 생략 시 datetime.date.today())

    Returns:
        티커별 ``[{"date": "YYYY-MM-DD", "close_price": float}, ...]`` 매핑

    Raises:
        InvalidMarketDateError: 날짜 형식이 잘못된 경우
        EmptyTickersError: 유효한 티커가 없는 경우
    """
    current_today = today if today is not None else datetime.date.today()
    s_date = _parse_date(start_date, current_today - datetime.timedelta(days=30))
    e_date = _parse_date(end_date, current_today)

    raw_tickers = tickers.split(",") if isinstance(tickers, str) else tickers
    ticker_list = [t.strip() for t in raw_tickers if t.strip()]
    if not ticker_list:
        raise EmptyTickersError("유효한 티커가 입력되지 않았습니다.")

    benchmark_service = BenchmarkService(db, provider=provider)
    results: dict[str, list[dict[str, Any]]] = {}

    for ticker in ticker_list:
        db_prices = await benchmark_service.get_historical_prices(ticker, s_date, e_date)
        valid_prices = [p for p in db_prices if p.close_price > 0.0]
        history_items = [
            {
                "date": p.price_date.strftime("%Y-%m-%d"),
                "close_price": float(p.close_price),
            }
            for p in valid_prices
        ]

        has_today_data = any(p.price_date == current_today for p in valid_prices)
        if s_date <= current_today <= e_date and not has_today_data:
            try:
                live_price_data = await provider.get_current_price(ticker, force_update=True)
                last_price = float(live_price_data.get("current_price", 0.0))
                if last_price > 0.0:
                    history_items.append(
                        {
                            "date": current_today.strftime("%Y-%m-%d"),
                            "close_price": last_price,
                        }
                    )
            except Exception as exc:
                logger.warning("%s 실시간 가격 조회 실패: %s", ticker, exc)

        results[ticker] = history_items

    return results


class ManualRefreshCooldown:
    """수동 시세 일괄 갱신 요청에 쿨다운(Rate Limit) 정책을 적용합니다."""

    def __init__(self, cooldown: datetime.timedelta = DEFAULT_MANUAL_REFRESH_COOLDOWN) -> None:
        """ManualRefreshCooldown을 초기화합니다.

        Args:
            cooldown: 연속 수동 갱신을 차단할 최소 간격 (기본 1분)
        """
        self.cooldown = cooldown
        self.last_refresh_time: datetime.datetime | None = None

    def reset(self) -> None:
        """저장된 마지막 갱신 시각을 초기화합니다."""
        self.last_refresh_time = None

    async def refresh(
        self,
        provider: MarketDataProvider,
        *,
        now: datetime.datetime | None = None,
    ) -> dict[str, str]:
        """쿨다운 기간이 지났을 때만 모든 시세를 수동 갱신합니다.

        갱신 중 예외가 발생하면 마지막 갱신 시각을 기록하지 않아 즉시 재시도할 수 있습니다.

        Args:
            provider: 마켓 데이터 프로바이더
            now: 기준 시각 (생략 시 현재 시각)

        Returns:
            ``status``('success' 또는 'skipped')와 ``message``를 포함한 딕셔너리
        """
        current_time = now if now is not None else datetime.datetime.now()
        if (
            self.last_refresh_time is not None
            and (current_time - self.last_refresh_time) < self.cooldown
        ):
            return {
                "status": "skipped",
                "message": "최근 1분 이내에 시세를 업데이트했습니다. 잠시 후 다시 시도해 주세요.",
            }

        await provider.refresh_all_market_prices(is_manual=True)
        self.last_refresh_time = current_time
        return {
            "status": "success",
            "message": "모든 지수, 보유 자산, 관심 종목의 시세가 최신화되었습니다.",
        }


manual_refresh_cooldown = ManualRefreshCooldown()
