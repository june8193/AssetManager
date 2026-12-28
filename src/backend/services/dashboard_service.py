from sqlalchemy.orm import Session
from sqlalchemy import func
from ..models import Account, Asset, Transaction, ExchangeRate, AccountSnapshot, HistoricalPrice
from ..market import MarketDataProvider, create_default_market_provider
from .ledger_engine import LedgerEngine
from .portfolio_valuation import PortfolioValuation
from .timeseries_metrics import aggregate_snapshot_stats
from typing import Dict, List, Any, Optional
import datetime

class DashboardService:
    """자산 현황 및 대시보드 데이터를 계산하는 서비스 클래스입니다."""

    def __init__(self, db: Session, provider: Optional[MarketDataProvider] = None):
        """DashboardService를 초기화합니다.

        Args:
            db (Session): SQLAlchemy 데이터베이스 세션
            provider (Optional[MarketDataProvider]): 주입된 마켓 데이터 프로바이더
        """
        self.db = db
        self.provider = provider or create_default_market_provider(db)

    def get_yearly_stats(self) -> List[Dict[str, Any]]:
        """연도별 자산 현황 통계를 계산하여 최신순으로 반환합니다.

        역사적 통계 데이터이므로 현재 계좌의 활성 여부와 관계없이 모든 데이터를 포함합니다.
        결과는 최신 연도가 가장 앞에 오도록(내림차순) 정렬되어 반환됩니다.
        순 추가액(Contribution)은 해당 연도의 모든 스냅샷에 기록된 period_deposit의 합계로 계산합니다.
        """
        snapshots = (
            self.db.query(AccountSnapshot)
            .order_by(AccountSnapshot.snapshot_date.asc())
            .all()
        )
        return aggregate_snapshot_stats(snapshots, "yearly")

    def get_monthly_stats(self) -> List[Dict[str, Any]]:
        """월별 자산 현황 통계를 계산하여 최신순으로 반환합니다.

        역사적 통계 데이터이므로 현재 계좌의 활성 여부와 관계없이 모든 데이터를 포함합니다.
        결과는 최신 연월이 가장 앞에 오도록(내림차순) 정렬되어 반환됩니다.
        순 추가액(Contribution)은 해당 월의 모든 스냅샷에 기록된 period_deposit의 합계로 계산합니다.
        기초자산은 직전 월의 기말 자산(마지막 스냅샷 평가액)이며, 최초 기록 월은 첫 스냅샷의 (평가액 - 입금액)을 사용합니다.

        Returns:
            List[Dict[str, Any]]: 연월별 통계 목록 (month, assets, contribution, increase, profit, roi)
        """
        snapshots = (
            self.db.query(AccountSnapshot)
            .order_by(AccountSnapshot.snapshot_date.asc())
            .all()
        )
        return aggregate_snapshot_stats(snapshots, "monthly")

    def get_daily_stats(self, start_date: datetime.date | None = None, end_date: datetime.date | None = None, all_data: bool = False) -> List[Dict[str, Any]]:
        """일자별 자산 현황 통계를 계산하여 최신순으로 반환합니다.

        역사적 통계 데이터이므로 현재 계좌의 활성 여부와 관계없이 모든 데이터를 포함합니다.
        결과는 최신 일자가 가장 앞에 오도록(내림차순) 정렬되어 반환됩니다.
        """
        query = self.db.query(AccountSnapshot)

        if not all_data:
            if not end_date:
                end_date = datetime.date.today()
            if not start_date:
                start_date = end_date - datetime.timedelta(days=30)

            query = query.filter(
                AccountSnapshot.snapshot_date >= start_date,
                AccountSnapshot.snapshot_date <= end_date
            )

        snapshots = query.order_by(AccountSnapshot.snapshot_date.asc()).all()
        return aggregate_snapshot_stats(snapshots, "daily")

    def get_holdings(self) -> List[Dict[str, Any]]:
        """모든 활성 계좌의 자산별 보유량을 계산합니다.
        
        대시보드의 '계좌별 현황' 등 현재 보유 자산을 보여주는 기능에서 사용되며,
        비활성(is_active=False) 계좌는 제외됩니다.
        """
        active_accounts = self.db.query(Account).filter(Account.is_active == True).all()
        if not active_accounts:
            return []

        states_by_account = LedgerEngine.get_positions_by_account(
            self.db,
            account_ids=[acc.id for acc in active_accounts],
        )
        assets = self.db.query(Asset).all()
        ticker_map = {asset.ticker: asset for asset in assets}
        krw_asset = ticker_map.get("KRW")
        usd_asset = ticker_map.get("USD")

        results = []
        for account in active_accounts:
            state = states_by_account.get(account.id)
            if state is None:
                continue
            # 1. 현금 잔액 (KRW, USD)
            if abs(state.cash_krw) > 0.000001 and krw_asset:
                results.append({
                    "account": account,
                    "asset": krw_asset,
                    "quantity": state.cash_krw,
                })
            if abs(state.cash_usd) > 0.000001 and usd_asset:
                results.append({
                    "account": account,
                    "asset": usd_asset,
                    "quantity": state.cash_usd,
                })
            # 2. 주식 등 보유 자산
            for ticker, qty in state.holdings.items():
                asset = ticker_map.get(ticker)
                if asset and qty > 0.000001:
                    results.append({
                        "account": account,
                        "asset": asset,
                        "quantity": qty,
                    })

        return results

    def get_latest_exchange_rate(self) -> Dict[str, Any]:
        """최신 환율 정보를 가져옵니다."""
        rate_obj = self.db.query(ExchangeRate).order_by(ExchangeRate.date.desc(), ExchangeRate.created_at.desc()).first()
        if rate_obj:
            return {
                "rate": rate_obj.rate,
                "date": rate_obj.date,
                "created_at": rate_obj.created_at,
                "currency": rate_obj.currency
            }
        return {
            "rate": 1350.0, # 기본값
            "date": datetime.date.today(),
            "created_at": datetime.datetime.now(),
            "currency": "USD",
            "_is_fallback": True,
        }

    async def get_current_prices(self, tickers: List[str], force_update: bool = False) -> Dict[str, float]:
        """주어진 티커 리스트의 현재가를 MarketDataProvider를 통해 일괄 조회합니다."""
        if not tickers:
            return {}

        assets = self.db.query(Asset).filter(Asset.ticker.in_(tickers)).all()
        country_map = {a.ticker: a.country for a in assets if a.country}

        return await self.provider.get_prices_on_date_bulk(
            tickers=tickers,
            target_date=None,
            country_map=country_map,
            force_update=force_update,
        )


    def get_pending_deposits_krw(self, usd_rate: float) -> float:
        """각 활성 계좌의 마지막 스냅샷 이후 발생한 미반영 입출금(DEPOSIT, WITHDRAW) 순변동액(KRW)을 계산합니다.

        Args:
            usd_rate (float): 외화 환산에 사용할 현재 USD 환율

        Returns:
            float: 원화 환산 순입출금 합계 (입금: +, 출금: -)
        """
        active_accounts = self.db.query(Account).filter(Account.is_active == True).all()
        if not active_accounts:
            return 0.0

        pending_total_krw = 0.0
        for acc in active_accounts:
            last_snapshot = (
                self.db.query(AccountSnapshot)
                .filter(AccountSnapshot.account_id == acc.id)
                .order_by(AccountSnapshot.snapshot_date.desc())
                .first()
            )

            last_date = last_snapshot.snapshot_date if last_snapshot else datetime.date(1970, 1, 1)

            txs = (
                self.db.query(Transaction)
                .filter(
                    Transaction.account_id == acc.id,
                    Transaction.transaction_date > last_date,
                    Transaction.type.in_(["DEPOSIT", "WITHDRAW", "TRANSFER"])
                )
                .all()
            )

            pending_total_krw += LedgerEngine.calculate_net_deposits(
                transactions=txs,
                start_date=last_date,
                usd_rate=usd_rate
            )

        return pending_total_krw

    async def get_dashboard_summary(self, force_update: bool = False) -> Dict[str, Any]:
        """대시보드 요약 데이터를 생성합니다.

        모든 활성 계좌의 보유 자산을 합산하고, 실시간 가격 및 환율을 적용하여
        계좌별, 카테고리별 자산 현황을 계산합니다.

        Returns:
            Dict[str, Any]: 대시보드 데이터 딕셔너리
                - accounts (List[Dict]): 계좌별 요약 리스트 (평가액 내림차순)
                    - id, name, provider, alias, total_valuation_krw
                    - assets (List[Dict]): 해당 계좌의 보유 자산 목록
                        - name, ticker, quantity, price, valuation_krw, country, category, sub_category
                - categories (List[Dict]): 카테고리별 합계 리스트
                    - category, value_krw
                - total_valuation_krw (float): 총 평가액
                - exchange_rate (Dict): 적용 환율 정보
        """
        valuation_result = await PortfolioValuation(self.db, provider=self.provider).evaluate(
            is_current=True,
            force_update=force_update,
            require_cash_asset=True,
            allow_fx_fallback=True,
        )
        usd_rate = valuation_result.exchange_rate
        fx_info = valuation_result.exchange_rate_info
        exchange_info = {
            "rate": usd_rate,
            "date": fx_info.date if fx_info else valuation_result.as_of,
            "created_at": fx_info.created_at if fx_info else datetime.datetime.now(),
            "currency": fx_info.currency if fx_info else "USD",
        }

        account_summaries = []
        for acc_val in valuation_result.by_account.values():
            if not acc_val.positions:
                continue
            formatted_assets = [
                {
                    "name": pos.name,
                    "ticker": pos.ticker,
                    "quantity": pos.quantity,
                    "price": pos.price,
                    "valuation_krw": pos.valuation_krw,
                    "country": pos.country,
                    "category": pos.major_category,
                    "sub_category": pos.sub_category,
                }
                for pos in acc_val.positions
            ]
            # 계좌별 보유 종목 사전 정렬 (1차: 평가금액 내림차순, 2차: 종목명 오름차순)
            formatted_assets.sort(key=lambda asset: (-asset["valuation_krw"], asset["name"]))
            account_summaries.append({
                "id": acc_val.account_id,
                "name": acc_val.account_name,
                "provider": acc_val.provider,
                "alias": acc_val.alias,
                "total_valuation_krw": acc_val.total_valuation_krw,
                "assets": formatted_assets,
            })

        formatted_categories = []
        for cat_val in valuation_result.by_category.values():
            sub_list = [
                {"category": sk, "value_krw": sv}
                for sk, sv in cat_val.sub_categories.items()
            ]
            # 중분류 평가액 순 정렬
            sub_list.sort(key=lambda x: x["value_krw"], reverse=True)
            formatted_categories.append({
                "category": cat_val.category,
                "value_krw": cat_val.value_krw,
                "sub_categories": sub_list,
            })

        # 대분류 평가액 순 정렬
        formatted_categories.sort(key=lambda x: x["value_krw"], reverse=True)
        total_valuation_krw = valuation_result.total_valuation_krw

        # 누적 성과 통계 계산
        yearly_stats = self.get_yearly_stats()
        pending_deposits_krw = self.get_pending_deposits_krw(usd_rate=usd_rate)
        
        total_contribution = 0.0
        initial_base_asset = 0.0
        total_profit = 0.0
        cumulative_roi = 0.0
        contribution_ratio = 100.0
        profit_ratio = 0.0
        
        if yearly_stats or pending_deposits_krw != 0.0:
            # 1) 총 추가액 (스냅샷 상의 입금 합계 + 미반영 입출금)
            snapshot_contribution = sum(y['contribution'] for y in yearly_stats) if yearly_stats else 0.0
            total_contribution = snapshot_contribution + pending_deposits_krw
            
            # 2) 최초 기초 자산 (가장 과거 연도의 prev_assets)
            # prev_assets = assets - contribution - profit
            if yearly_stats:
                oldest_year_stat = yearly_stats[-1] # 내림차순 정렬이므로 마지막 요소가 가장 과거
                initial_base_asset = oldest_year_stat['assets'] - oldest_year_stat['contribution'] - oldest_year_stat['profit']
            else:
                initial_base_asset = 0.0
            
            # 3) 실시간 누적 수익금 = 실시간 평가자산 - 누적 추가액 - 최초 기초 자산
            total_profit = total_valuation_krw - total_contribution - initial_base_asset
            
            # 4) 누적 수익률 = (누적 수익금 / (최초 기초 자산 + 누적 추가액) * 100)
            denominator = initial_base_asset + total_contribution
            if denominator != 0:
                cumulative_roi = (total_profit / denominator) * 100
                
            # 5) 원금 비율 / 수익 비율 계산 (손실 시 방어 로직 적용)
            if total_valuation_krw > 0:
                if total_profit >= 0:
                    contribution_ratio = (initial_base_asset + total_contribution) / total_valuation_krw * 100
                    profit_ratio = total_profit / total_valuation_krw * 100
                else:
                    contribution_ratio = 100.0
                    profit_ratio = 0.0
            else:
                contribution_ratio = 100.0
                profit_ratio = 0.0

        # 최신 주가 업데이트 날짜/시간 조회
        latest_price_date_val = None
        try:
            latest_price_date_val = self.db.query(func.max(HistoricalPrice.updated_at)).scalar()
        except Exception:
            self.db.rollback()

        if not latest_price_date_val:
            try:
                latest_price_date_val = self.db.query(func.max(HistoricalPrice.price_date)).scalar()
            except Exception:
                self.db.rollback()
                latest_price_date_val = None
        
        if latest_price_date_val:
            if isinstance(latest_price_date_val, datetime.datetime):
                latest_price_date_str = latest_price_date_val.strftime("%Y-%m-%d %H:%M")
            else:
                latest_price_date_str = latest_price_date_val.isoformat()
        else:
            latest_price_date_str = "최근 데이터 없음"

        return {
            "accounts": sorted(account_summaries, key=lambda x: x['total_valuation_krw'], reverse=True),
            "categories": formatted_categories,
            "total_valuation_krw": total_valuation_krw,
            "exchange_rate": exchange_info,
            "total_contribution": total_contribution,
            "pending_deposits_krw": pending_deposits_krw,
            "initial_base_asset": initial_base_asset,
            "total_profit": total_profit,
            "cumulative_roi": round(cumulative_roi, 2),
            "contribution_ratio": round(contribution_ratio, 2),
            "profit_ratio": round(profit_ratio, 2),
            "latest_price_date": latest_price_date_str
        }

    def get_snapshots(self, start_date: datetime.date | None = None, end_date: datetime.date | None = None, all_data: bool = False) -> Dict[str, Any]:
        """시계열 자산 추이 데이터를 가져옵니다.
        
        Returns:
            Dict[str, Any]: {
                "history": [
                    {
                        "date": "2024-01-01",
                        "total": 1000.0,
                        "period_deposit": 1000.0,
                        "index": 1000.0,
                        "index_change_pct": 0.0,
                        "index_cum_return_pct": 0.0,
                        "acc_1": 500.0,
                        ...
                    },
                    ...
                ],
                "accounts": [{"id": 1, "name": "계좌1"}, ...]
            }
        """
        query = self.db.query(AccountSnapshot)
        
        if not all_data:
            if not end_date:
                end_date = datetime.date.today()
            if not start_date:
                start_date = end_date - datetime.timedelta(days=30)
            
            query = query.filter(
                AccountSnapshot.snapshot_date >= start_date,
                AccountSnapshot.snapshot_date <= end_date
            )
            
        snapshots = query.order_by(AccountSnapshot.snapshot_date.asc()).all()
        
        accounts = self.db.query(Account).all()
        
        # 날짜별로 그룹화
        history_map = {}  # date_str -> { "date": date_str, "total": 0.0, "period_deposit": 0.0, "acc_1": val, ... }
        
        for s in snapshots:
            date_str = s.snapshot_date.isoformat()
            if date_str not in history_map:
                history_map[date_str] = {
                    "date": date_str,
                    "total": 0.0,
                    "period_deposit": 0.0,
                }
            
            history_map[date_str]["total"] += s.total_valuation
            history_map[date_str]["period_deposit"] += (s.period_deposit or 0.0)
            history_map[date_str][f"acc_{s.account_id}"] = s.total_valuation

        sorted_history = sorted(list(history_map.values()), key=lambda x: x["date"])

        # 시간가중수익률(TWR) 연쇄 지수(1,000.00 pt 시작) 산출
        prev_raw_index = 1000.0
        prev_total = 0.0

        for i, item in enumerate(sorted_history):
            curr_total = item["total"]
            curr_deposit = item["period_deposit"]

            if i == 0:
                raw_index = 1000.0
                r_t = 0.0
            else:
                increase = curr_total - prev_total
                profit = increase - curr_deposit
                base = prev_total + curr_deposit
                r_t = (profit / base) if base != 0 else 0.0
                raw_index = prev_raw_index * (1.0 + r_t)

            item["index"] = round(raw_index, 2)
            item["index_change_pct"] = round(r_t * 100.0, 2)
            item["index_cum_return_pct"] = round(((raw_index - 1000.0) / 1000.0) * 100.0, 2)

            prev_raw_index = raw_index
            prev_total = curr_total
            
        return {
            "history": sorted_history,
            "accounts": [{"id": acc.id, "name": acc.name} for acc in accounts]
        }

    def calculate_theoretical_cash(self, account_id: int, snapshot_date: datetime.date) -> Dict[str, float]:
        """지정된 계좌의 특정 일자까지의 이론상 현금 잔액(KRW, USD)을 계산합니다.
        
        공식: SUM(입금/초기잔액/배당/이자) - SUM(출금/수수료) - SUM(주식매수) + SUM(주식매도)
        단, 해당 통화의 INITIAL_BALANCE 트랜잭션이 존재하는 경우 그 날짜 이전(미만)의 거래는 계산에서 제외합니다.

        Args:
            account_id (int): 계좌 식별자
            snapshot_date (datetime.date): 기준 일자

        Returns:
            Dict[str, float]: 통화별(KRW, USD) 이론상 잔액 딕셔너리
        """
        state = LedgerEngine.get_positions(self.db, account_id=account_id, as_of=snapshot_date)
        return state.cash_balances


def serialize_asset_summary(data: Dict[str, Any]) -> Dict[str, Any]:
    """대시보드 요약 딕셔너리를 MCP·텔레그램 공용 JSON 직렬화 요약 스키마로 정리합니다.

    ``exchange_rate`` 내부 날짜·시각 객체를 ISO 문자열로 변환하고
    ``total_principal``(기초 자산 + 누적 추가액)을 포함해 반환합니다.

    Args:
        data: ``DashboardService.get_dashboard_summary`` 반환 딕셔너리

    Returns:
        직렬화된 자산 요약 딕셔너리
    """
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
    return {
        "total_valuation_krw": float(data.get("total_valuation_krw", 0.0) or 0.0),
        "total_principal": total_principal,
        "total_profit": float(data.get("total_profit", 0.0) or 0.0),
        "cumulative_roi": float(data.get("cumulative_roi", 0.0) or 0.0),
        "contribution_ratio": float(data.get("contribution_ratio", 100.0) or 0.0),
        "profit_ratio": float(data.get("profit_ratio", 0.0) or 0.0),
        "exchange_rate": exchange_rate,
        "latest_price_date": str(data.get("latest_price_date") or "최근 데이터 없음"),
        "total_contribution": total_contribution,
        "initial_base_asset": initial_base,
    }


def serialize_daily_stats(raw_stats: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """일자별 통계 항목의 ``date`` 필드를 ISO 문자열로 정규화해 반환합니다.

    Args:
        raw_stats: ``DashboardService.get_daily_stats`` 반환 리스트

    Returns:
        ``date``가 ``YYYY-MM-DD`` 문자열로 직렬화된 일별 통계 딕셔너리 리스트
    """
    normalized: List[Dict[str, Any]] = []
    for item in raw_stats:
        raw_date = item.get("date", "")
        date_str = (
            raw_date.isoformat()
            if isinstance(raw_date, (datetime.date, datetime.datetime))
            else str(raw_date)
        )
        normalized.append(
            {
                "date": date_str,
                "contribution": float(item.get("contribution", 0.0) or 0.0),
                "profit": float(item.get("profit", 0.0) or 0.0),
                "roi": float(item.get("roi", 0.0) or 0.0),
                "assets": float(item.get("assets", 0.0) or 0.0),
                "increase": float(item.get("increase", 0.0) or 0.0),
            }
        )
    return normalized
