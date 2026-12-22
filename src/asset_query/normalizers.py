# -*- coding: utf-8 -*-
"""원격 HTTP 어댑터와 인프로세스 어댑터가 공유하는 응답 정규화 헬퍼 모듈입니다."""

import datetime
from typing import Any

from .models import (
    AssetRatioItem,
    AssetRatiosResponse,
    AssetSummaryResponse,
    DailyStatItem,
    DailyStatsResponse,
    PortfolioHoldingItem,
    PortfolioStatusResponse,
    TransactionItem,
    TransactionsResponse,
    WatchlistItemPrice,
    WatchlistPricesResponse,
    YearlyStatItem,
    YearlyStatsResponse,
)


def normalize_asset_summary(data: dict[str, Any]) -> AssetSummaryResponse:
    """대시보드 요약 딕셔너리를 AssetSummaryResponse 모델로 정규화합니다."""
    total_contribution = float(data.get("total_contribution", 0.0) or 0.0)
    initial_base = float(data.get("initial_base_asset", 0.0) or 0.0)
    total_principal = float(
        data.get("total_principal", initial_base + total_contribution) or 0.0
    )
    raw_exchange_rate = data.get("exchange_rate") or {}
    exchange_rate = (
        {
            k: v.isoformat() if isinstance(v, (datetime.date, datetime.datetime)) else v
            for k, v in raw_exchange_rate.items()
        }
        if isinstance(raw_exchange_rate, dict)
        else {}
    )
    return AssetSummaryResponse(
        total_valuation_krw=float(data.get("total_valuation_krw", 0.0) or 0.0),
        total_principal=total_principal,
        total_profit=float(data.get("total_profit", 0.0) or 0.0),
        cumulative_roi=float(data.get("cumulative_roi", 0.0) or 0.0),
        contribution_ratio=float(data.get("contribution_ratio", 100.0) or 0.0),
        profit_ratio=float(data.get("profit_ratio", 0.0) or 0.0),
        exchange_rate=exchange_rate,
        latest_price_date=str(data.get("latest_price_date") or "최근 데이터 없음"),
        total_contribution=total_contribution,
        initial_base_asset=initial_base,
    )


def normalize_asset_ratios(data: dict[str, Any]) -> AssetRatiosResponse:
    """리밸런싱 비중 딕셔너리를 AssetRatiosResponse 모델로 정규화합니다."""
    major_results = [
        AssetRatioItem(
            category=item.get("category", "미분류"),
            parent_category=None,
            current_amt=float(item.get("current_amt", 0.0) or 0.0),
            current_ratio=float(item.get("current_ratio", 0.0) or 0.0),
            target_percentage=float(item.get("target_percentage", 0.0) or 0.0),
            target_amt=float(item.get("target_amt", 0.0) or 0.0),
            diff_amt=float(item.get("diff_amt", 0.0) or 0.0),
        )
        for item in data.get("major_results", [])
    ]
    sub_results = [
        AssetRatioItem(
            category=item.get("category", "미분류"),
            parent_category=item.get("parent_category"),
            current_amt=float(item.get("current_amt", 0.0) or 0.0),
            current_ratio=float(item.get("current_ratio", 0.0) or 0.0),
            target_percentage=float(item.get("target_percentage", 0.0) or 0.0),
            target_amt=float(item.get("target_amt", 0.0) or 0.0),
            diff_amt=float(item.get("diff_amt", 0.0) or 0.0),
        )
        for item in data.get("sub_results", [])
    ]
    return AssetRatiosResponse(
        total_valuation=float(data.get("total_valuation", 0.0) or 0.0),
        total_target=float(data.get("total_target", 0.0) or 0.0),
        additional_cash=float(data.get("additional_cash", 0.0) or 0.0),
        major_results=major_results,
        sub_results=sub_results,
    )


def normalize_portfolio_status(data: dict[str, Any]) -> PortfolioStatusResponse:
    """포트폴리오 상태 딕셔너리를 PortfolioStatusResponse 모델로 정규화합니다."""
    holdings = [
        PortfolioHoldingItem(
            ticker=item.get("ticker", ""),
            name=item.get("name", ""),
            major_category=item.get("major_category", ""),
            sub_category=item.get("sub_category", ""),
            country=item.get("country", "KR"),
            quantity=float(item.get("quantity", 0.0) or 0.0),
            current_price=float(item.get("current_price", 0.0) or 0.0),
            valuation=float(item.get("valuation", 0.0) or 0.0),
            valuation_krw=float(item.get("valuation_krw", 0.0) or 0.0),
        )
        for item in data.get("holdings", [])
    ]
    return PortfolioStatusResponse(
        total_valuation_krw=float(data.get("total_valuation_krw", 0.0) or 0.0),
        cash_balances=data.get("cash_balances", {}),
        exchange_rate=float(data.get("exchange_rate", 1.0) or 1.0),
        holdings=holdings,
    )


def normalize_transactions(
    raw_txs: list[dict[str, Any]],
    limit: int | None = None,
) -> TransactionsResponse:
    """거래 내역 리스트를 TransactionsResponse 모델로 정규화합니다."""
    transactions: list[TransactionItem] = []
    for item in raw_txs:
        asset = item.get("asset") or {}
        asset_name = item.get("asset_name") or (
            asset.get("name") if isinstance(asset, dict) else None
        )
        asset_ticker = item.get("asset_ticker") or (
            asset.get("ticker") if isinstance(asset, dict) else None
        )
        transactions.append(
            TransactionItem(
                id=item.get("id"),
                account_id=int(item.get("account_id", 0) or 0),
                asset_id=int(item.get("asset_id", 0) or 0),
                transaction_date=str(item.get("transaction_date", "")),
                type=str(item.get("type", "")),
                quantity=float(item.get("quantity", 0.0) or 0.0),
                price=float(item.get("price", 0.0) or 0.0),
                total_amount=float(item.get("total_amount", 0.0) or 0.0),
                currency=str(item.get("currency", "KRW") or "KRW"),
                exchange_rate=item.get("exchange_rate"),
                memo=item.get("memo"),
                asset_name=asset_name,
                asset_ticker=asset_ticker,
                account_display_name=item.get("account_display_name"),
            )
        )
    if limit is not None and limit > 0:
        transactions = transactions[:limit]
    return TransactionsResponse(transactions=transactions)


def normalize_yearly_stats(raw_stats: list[dict[str, Any]]) -> YearlyStatsResponse:
    """연도별 통계 리스트를 YearlyStatsResponse 모델로 정규화합니다."""
    stats = [
        YearlyStatItem(
            year=item.get("year", 0),
            contribution=float(item.get("contribution", 0.0) or 0.0),
            profit=float(item.get("profit", 0.0) or 0.0),
            roi=float(item.get("roi", 0.0) or 0.0),
            assets=float(item.get("assets", 0.0) or 0.0),
            increase=float(item.get("increase", 0.0) or 0.0),
        )
        for item in raw_stats
    ]
    return YearlyStatsResponse(stats=stats)


def normalize_daily_stats(
    raw_stats: list[dict[str, Any]],
    days: int | None = None,
) -> DailyStatsResponse:
    """일자별 통계 리스트를 DailyStatsResponse 모델로 정규화합니다."""
    stats = [
        DailyStatItem(
            date=str(item.get("date", "")),
            contribution=float(item.get("contribution", 0.0) or 0.0),
            profit=float(item.get("profit", 0.0) or 0.0),
            roi=float(item.get("roi", 0.0) or 0.0),
            assets=float(item.get("assets", 0.0) or 0.0),
            increase=float(item.get("increase", 0.0) or 0.0),
        )
        for item in raw_stats
    ]
    if days is not None and days > 0:
        stats = stats[:days]
    return DailyStatsResponse(stats=stats)


def normalize_portfolio_volatility(
    raw: dict[str, Any],
    period: str = "1Y",
    top_n: int = 5,
) -> dict[str, Any]:
    """포트폴리오 변동성 응답 딕셔너리를 표준 요약 구조로 정규화합니다."""
    safe_top_n = max(1, int(top_n))
    return {
        "period": raw.get("period", period),
        "as_of_date": raw.get("as_of_date"),
        "total_valuation_krw": raw.get("total_valuation_krw", 0.0),
        "portfolio": raw.get("portfolio") or {},
        "benchmarks": raw.get("benchmarks") or {},
        "top_risk_contributors": (raw.get("top_risk_contributors") or [])[:safe_top_n],
        "assets": raw.get("assets") or [],
    }


def normalize_watchlist_prices(
    raw_prices: list[dict[str, Any]],
    country: str,
    name_map: dict[str, str] | None = None,
) -> WatchlistPricesResponse:
    """관심종목 시세 목록을 WatchlistPricesResponse 모델로 정규화합니다."""
    upper_country = country.upper()
    prices = [
        WatchlistItemPrice(
            stock_name=(
                name_map.get(item.get("stock_code", ""), "")
                if name_map is not None
                else item.get("stock_name", "")
            ),
            stock_code=item.get("stock_code", ""),
            current_price=float(item.get("current_price", 0.0) or 0.0),
            change_rate=float(item.get("change_rate", 0.0) or 0.0),
        )
        for item in raw_prices
    ]
    return WatchlistPricesResponse(country=upper_country, prices=prices)
