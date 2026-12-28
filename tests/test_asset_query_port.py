# -*- coding: utf-8 -*-
"""AssetQueryPort 양대 어댑터(HttpAssetQueryAdapter, InProcessAssetQueryAdapter) 계약 통합 테스트입니다."""

import datetime
import httpx
import pytest

from src.asset_query import (
    AssetQueryError,
    AssetQueryPort,
    HttpAssetQueryAdapter,
)
from src.backend.database import SessionLocal, get_db
from src.backend.main import app
from src.backend.market import MarketDataProvider, get_market_provider
from src.backend.models import (
    ExpenseCategory,
    Watchlist,
)


@pytest.fixture
def seeded_app(db_session, portfolio_builder, expense_builder, fake_market_adapter, fake_market_provider):
    """테스트용 DB가 주입된 FastAPI app과 fake market provider를 반환합니다."""
    portfolio_builder.with_user("장준")
    acc = portfolio_builder.with_account(name="1234", provider="키움증권", account_type="BROKERAGE")
    portfolio_builder.with_snapshot(
        account=acc,
        snapshot_date=datetime.date(2026, 9, 10),
        period_deposit=1000000.0,
        total_valuation=1200000.0,
        total_profit=200000.0,
    )
    db_session.add(
        Watchlist(
            stock_code="005930",
            stock_name="삼성전자",
            country="KR",
        )
    )
    cat_food = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
    cat_trans = ExpenseCategory(name="교통", color="#33FF57", is_default=False)
    db_session.add_all([cat_food, cat_trans])
    db_session.flush()

    pm = expense_builder.with_payment_method(owner="장준", institution="현대카드", alias="메인")
    for i in range(3):
        expense_builder.with_expense(
            merchant=f"식당{i}",
            amount=10000.0 * (i + 1),
            transaction_date=datetime.datetime(2026, 9, 1 + i, 12, 0),
            payment_method=pm,
            category=cat_food,
        )
    expense_builder.with_expense(
        merchant="지하철",
        amount=1500.0,
        transaction_date=datetime.datetime(2026, 9, 5, 9, 0),
        payment_method=pm,
        category=cat_trans,
    )
    db_session.commit()

    fake_market_adapter.set_current_price("005930", 75000.0, 1.5)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        yield app
    finally:
        app.dependency_overrides.clear()


def test_http_adapter_env_url_resolution(monkeypatch):
    """단일 원격 HTTP 어댑터가 중복 환경변수를 일관된 우선순위로 해소하는지 검증합니다."""
    monkeypatch.delenv("ASSET_MANAGER_API_URL", raising=False)
    monkeypatch.delenv("MCP_BACKEND_URL", raising=False)
    assert HttpAssetQueryAdapter().base_url == "http://localhost:8000"

    monkeypatch.setenv("MCP_BACKEND_URL", "http://legacy-host:8001/")
    assert HttpAssetQueryAdapter().base_url == "http://legacy-host:8001"

    monkeypatch.setenv("ASSET_MANAGER_API_URL", "http://primary-host:8002/")
    assert HttpAssetQueryAdapter().base_url == "http://primary-host:8002"


@pytest.mark.asyncio
async def test_http_adapter_asgi_seam_watchlist_expenses_and_snapshots(seeded_app):
    """HttpAssetQueryAdapter가 ASGITransport를 통해 관심종목명, 지출 total_count, 스냅샷 이음새를 정확히 통과시키는지 검증합니다."""
    transport = httpx.ASGITransport(app=seeded_app)
    adapter = HttpAssetQueryAdapter(base_url="http://testserver", transport=transport)
    assert isinstance(adapter, AssetQueryPort)

    try:
        # 1. 관심종목 시세: 종목명("") 증발 없이 반환
        watchlist = await adapter.get_watchlist_prices(country="KR")
        assert watchlist.country == "KR"
        assert len(watchlist.prices) == 1
        assert watchlist.prices[0].stock_code == "005930"
        assert watchlist.prices[0].stock_name == "삼성전자"
        assert watchlist.prices[0].current_price == 75000.0

        # 2. 지출 조회: category_name 필터 및 limit=1에서도 실제 total_count=3 반환
        expenses = await adapter.get_expenses(
            year_month="2026-09",
            category_name="식비",
            limit=1,
            offset=0,
        )
        assert expenses["total_count"] == 3
        assert len(expenses["expenses"]) == 1

        # 3. 스냅샷 조회 이름 분리: 원시 스냅샷 목록 vs 시계열 스냅샷 히스토리
        account_snaps = await adapter.get_account_snapshots()
        assert len(account_snaps.snapshots) == 1
        assert account_snaps.snapshots[0].total_valuation == 1200000.0

        snap_history = await adapter.get_snapshot_history(all_data=True)
        assert "history" in snap_history
        assert len(snap_history["history"]) == 1
        assert snap_history["history"][0]["total"] == 1200000.0
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_in_process_adapter_no_http_loopback(
    db_session, portfolio_builder, fake_market_adapter, monkeypatch
):
    """InProcessAssetQueryAdapter가 HTTP 루프백 없이 인메모리 DB에서 도메인 서비스를 직접 호출하는지 검증합니다."""
    from src.backend.adapters.asset_query import InProcessAssetQueryAdapter

    portfolio_builder.with_user("장준")
    acc = portfolio_builder.with_account(name="1234", provider="키움증권", account_type="BROKERAGE")
    portfolio_builder.with_snapshot(
        account=acc,
        snapshot_date=datetime.date(2026, 9, 10),
        period_deposit=1000000.0,
        total_valuation=1200000.0,
        total_profit=200000.0,
    )
    db_session.add(Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"))
    db_session.commit()

    def fail_if_http_called(*args, **kwargs):
        raise AssertionError("인프로세스 어댑터 실행 중 HTTP 요청이 발생해서는 안 됩니다.")

    monkeypatch.setattr(httpx.AsyncClient, "get", fail_if_http_called)
    monkeypatch.setattr(httpx.AsyncClient, "post", fail_if_http_called)

    fake_market_adapter.set_current_price("005930", 75000.0, 1.5)
    adapter = InProcessAssetQueryAdapter(
        session_factory=SessionLocal,
        provider_factory=lambda db: MarketDataProvider(
            db=db, kr_adapter=fake_market_adapter, us_adapter=fake_market_adapter
        ),
    )
    assert isinstance(adapter, AssetQueryPort)

    try:
        snaps = await adapter.get_account_snapshots()
        assert len(snaps.snapshots) == 1
        assert snaps.snapshots[0].total_valuation == 1200000.0

        hist = await adapter.get_snapshot_history(all_data=True)
        assert len(hist["history"]) == 1
        assert hist["history"][0]["total"] == 1200000.0

        watchlist = await adapter.get_watchlist_prices(country="KR")
        assert len(watchlist.prices) == 1
        assert watchlist.prices[0].stock_name == "삼성전자"
        assert watchlist.prices[0].current_price == 75000.0

        yearly = await adapter.get_yearly_stats()
        assert isinstance(yearly.stats, list)

        daily = await adapter.get_daily_stats(all_data=True)
        assert isinstance(daily.stats, list)
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_in_process_check_market_holiday_uses_country_timezone_when_date_omitted(monkeypatch):
    """date 생략 시 KR은 Asia/Seoul, US는 America/New_York 현지 날짜를 기준으로 판정합니다."""
    import zoneinfo
    from src.backend.services import market_query_service
    from src.backend.adapters.asset_query import InProcessAssetQueryAdapter

    # KST 2026-09-11 08:00 (금) == EDT 2026-09-10 19:00 (목)
    fixed_utc = datetime.datetime(2026, 9, 10, 23, 0, tzinfo=zoneinfo.ZoneInfo("UTC"))

    class _FixedDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is not None:
                return fixed_utc.astimezone(tz)
            return fixed_utc.replace(tzinfo=None)

    class _FixedDate(datetime.date):
        @classmethod
        def today(cls):
            return datetime.date(2026, 9, 11)

    _orig_timedelta = datetime.timedelta

    class _FakeDatetimeModule:
        date = _FixedDate
        datetime = _FixedDatetime
        timedelta = _orig_timedelta

    monkeypatch.setattr(market_query_service, "datetime", _FakeDatetimeModule)

    adapter = InProcessAssetQueryAdapter(session_factory=SessionLocal)
    try:
        kr_res = await adapter.check_market_holiday(date_str="", country="KR")
        us_res = await adapter.check_market_holiday(date_str="", country="US")
        assert kr_res.date == "2026-09-11"
        assert us_res.date == "2026-09-10"
        assert us_res.country == "US"
        assert us_res.is_holiday is False
        assert us_res.description == "영업일"

        with pytest.raises(AssetQueryError):
            await adapter.check_market_holiday(date_str="2026-09-10", country="JP")
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_in_process_get_asset_ratios_uses_provider_factory(
    db_session, portfolio_builder, fake_market_adapter
):
    """InProcessAssetQueryAdapter.get_asset_ratios가 RatioService에 세션 스코프 provider를 주입하는지 검증합니다."""
    from src.backend.adapters.asset_query import InProcessAssetQueryAdapter

    portfolio_builder.with_user("비중테스터")
    acc = portfolio_builder.with_account(name="1234", provider="키움증권", account_type="BROKERAGE")
    krw = portfolio_builder.with_cash_asset("KRW")
    samsung = portfolio_builder.with_asset("005930", "삼성전자", major_category="주식", sub_category="코어(지수)", country="KR")
    portfolio_builder.with_transaction(
        account=acc,
        asset=krw,
        transaction_date=datetime.date(2026, 9, 1),
        tx_type="DEPOSIT",
        quantity=1_000_000.0,
        price=1.0,
        currency="KRW",
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=samsung,
        transaction_date=datetime.date(2026, 9, 2),
        tx_type="BUY",
        quantity=10.0,
        price=70_000.0,
        currency="KRW",
    )
    db_session.commit()

    fake_market_adapter.set_current_price("005930", 75_000.0, 1.5)
    provider_calls = 0

    def counting_provider_factory(db):
        nonlocal provider_calls
        provider_calls += 1
        return MarketDataProvider(
            db=db, kr_adapter=fake_market_adapter, us_adapter=fake_market_adapter
        )

    adapter = InProcessAssetQueryAdapter(
        session_factory=SessionLocal,
        provider_factory=counting_provider_factory,
    )
    try:
        ratios = await adapter.get_asset_ratios(additional_cash=0.0)
        assert provider_calls == 1
        assert ratios.total_valuation == 1_050_000.0
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_in_process_get_expenses_serializes_dates_as_iso_strings(seeded_app):
    """InProcessAssetQueryAdapter.get_expenses가 HttpAssetQueryAdapter와 동일하게 날짜·시각을 ISO 문자열로 직렬화하는지 검증합니다."""
    from src.backend.adapters.asset_query import InProcessAssetQueryAdapter

    http_adapter = HttpAssetQueryAdapter(
        base_url="http://testserver",
        transport=httpx.ASGITransport(app=seeded_app),
    )
    in_process_adapter = InProcessAssetQueryAdapter(session_factory=SessionLocal)
    try:
        http_res = await http_adapter.get_expenses(year_month="2026-09", limit=10, offset=0)
        in_proc_res = await in_process_adapter.get_expenses(year_month="2026-09", limit=10, offset=0)

        assert in_proc_res["total_count"] == http_res["total_count"] == 4
        assert len(in_proc_res["expenses"]) == len(http_res["expenses"]) == 4

        first_in_proc = in_proc_res["expenses"][0]
        first_http = http_res["expenses"][0]
        assert isinstance(first_in_proc["transaction_date"], str)
        assert isinstance(first_in_proc["created_at"], str)
        assert first_in_proc["transaction_date"] == first_http["transaction_date"]
        assert first_in_proc["created_at"] == first_http["created_at"]
    finally:
        await http_adapter.aclose()
        await in_process_adapter.aclose()


def _assert_contract_parity(in_proc_val, http_val, path: str = "root") -> None:
    """InProcessAssetQueryAdapter와 HttpAssetQueryAdapter 반환값의 스키마와 필드 타입 동등성을 재귀 검증합니다."""
    from pydantic import BaseModel

    assert not isinstance(in_proc_val, (datetime.date, datetime.datetime)), (
        f"{path}: 인프로세스 응답에 직렬화되지 않은 날짜/시각 객체가 포함됨: {type(in_proc_val)}"
    )
    if isinstance(http_val, BaseModel):
        assert type(in_proc_val) is type(http_val), f"{path}: 모델 타입 불일치"
        _assert_contract_parity(in_proc_val.model_dump(), http_val.model_dump(), path=path)
        return
    if isinstance(http_val, dict):
        assert isinstance(in_proc_val, dict), f"{path}: dict 예상, 실제={type(in_proc_val)}"
        assert set(in_proc_val.keys()) == set(http_val.keys()), (
            f"{path}: 키 불일치 in_proc={sorted(in_proc_val.keys())} vs http={sorted(http_val.keys())}"
        )
        for key in http_val:
            _assert_contract_parity(in_proc_val[key], http_val[key], path=f"{path}.{key}")
        return
    if isinstance(http_val, list):
        assert isinstance(in_proc_val, list), f"{path}: list 예상, 실제={type(in_proc_val)}"
        assert len(in_proc_val) == len(http_val), (
            f"{path}: 길이 불일치 {len(in_proc_val)} vs {len(http_val)}"
        )
        for idx, (ip_item, http_item) in enumerate(zip(in_proc_val, http_val)):
            _assert_contract_parity(ip_item, http_item, path=f"{path}[{idx}]")
        return
    if http_val is None:
        assert in_proc_val is None, f"{path}: None 예상, 실제={in_proc_val!r}"
        return
    assert type(in_proc_val) is type(http_val), (
        f"{path}: 타입 불일치 {type(in_proc_val).__name__} vs {type(http_val).__name__}"
    )


@pytest.mark.asyncio
async def test_in_process_and_http_adapters_contract_parity(
    db_session,
    portfolio_builder,
    expense_builder,
    fake_market_adapter,
    fake_market_provider,
    monkeypatch,
):
    """AssetQueryPort 양대 어댑터가 핵심 도메인 메서드에서 동일한 스키마·필드 타입을 반환하는지 대조 검증합니다."""
    from src.backend.adapters.asset_query import InProcessAssetQueryAdapter
    from src.backend.models import ExpenseCategory, Stock, Watchlist

    today = datetime.date.today()
    d_start = today - datetime.timedelta(days=14)
    portfolio_builder.with_user("계약테스터")
    acc = portfolio_builder.with_account(name="1234", provider="키움증권", account_type="BROKERAGE")
    krw = portfolio_builder.with_cash_asset("KRW")
    samsung = portfolio_builder.with_asset(
        "005930", "삼성전자", major_category="주식", sub_category="코어(지수)", country="KR"
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=krw,
        transaction_date=today - datetime.timedelta(days=20),
        tx_type="DEPOSIT",
        quantity=1_000_000.0,
        price=1.0,
        currency="KRW",
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=samsung,
        transaction_date=today - datetime.timedelta(days=15),
        tx_type="BUY",
        quantity=10.0,
        price=70_000.0,
        currency="KRW",
    )
    portfolio_builder.with_snapshot(
        account=acc,
        snapshot_date=today - datetime.timedelta(days=1),
        period_deposit=1_000_000.0,
        total_valuation=1_025_000.0,
        total_profit=25_000.0,
    )
    db_session.add(Stock(stock_code="005930", stock_name="삼성전자", market="KOSPI"))
    db_session.add(Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"))

    cat_food = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
    db_session.add(cat_food)
    db_session.flush()
    pm = expense_builder.with_payment_method(owner="계약테스터", institution="현대카드", alias="메인")
    expense_builder.with_expense(
        merchant="계약식당",
        amount=12000.0,
        transaction_date=datetime.datetime(today.year, today.month, 1, 12, 0),
        payment_method=pm,
        category=cat_food,
    )
    db_session.commit()

    prices = [70000.0, 70700.0, 70350.0, 71050.0, 71400.0, 71000.0, 71800.0, 72100.0, 71900.0, 72500.0]
    dates: list[datetime.date] = []
    cur = today
    while len(dates) < len(prices):
        if cur.weekday() < 5:
            dates.append(cur)
        cur -= datetime.timedelta(days=1)
    dates.reverse()

    fake_market_adapter.set_historical_prices("005930", dict(zip(dates, prices)))
    fake_market_adapter.set_historical_prices("^GSPC", {d: 5500.0 + i * 10.0 for i, d in enumerate(dates)})
    fake_market_adapter.set_historical_prices("^IXIC", {d: 17000.0 + i * 20.0 for i, d in enumerate(dates)})
    fake_market_adapter.set_historical_prices("^KS11", {d: 2600.0 + i * 5.0 for i, d in enumerate(dates)})
    fake_market_adapter.set_current_price("005930", 72500.0, 0.8)
    fake_market_adapter.set_current_price("^KS11", 2645.0, 0.5)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider

    start_str = dates[0].isoformat()
    end_str = today.isoformat()
    ym_str = today.strftime("%Y-%m")

    async def _collect_results(adapter: AssetQueryPort) -> dict[str, object]:
        return {
            "asset_summary": await adapter.get_asset_summary(force_update=False),
            "asset_ratios": await adapter.get_asset_ratios(additional_cash=0.0),
            "portfolio_status": await adapter.get_portfolio_status(),
            "transactions": await adapter.get_transactions(),
            "yearly_stats": await adapter.get_yearly_stats(),
            "monthly_stats": await adapter.get_monthly_stats(),
            "daily_stats": await adapter.get_daily_stats(all_data=True),
            "account_snapshots": await adapter.get_account_snapshots(),
            "snapshot_history": await adapter.get_snapshot_history(all_data=True),
            "watchlist_prices": await adapter.get_watchlist_prices(country="KR"),
            "market_history": await adapter.get_market_history(
                tickers="^KS11", start_date=start_str, end_date=end_str
            ),
            "stock_prices": await adapter.get_stock_prices(
                ticker="005930", start_date=start_str, end_date=end_str
            ),
            "check_market_holiday": await adapter.check_market_holiday(date_str="2026-09-10", country="KR"),
            "portfolio_volatility": await adapter.get_portfolio_volatility(period="1M", top_n=3),
            "benchmark_attribution": await adapter.get_benchmark_attribution(as_of_date=end_str),
            "expense_categories": await adapter.get_expense_categories(),
            "expense_summary": await adapter.get_expense_summary(year_month=ym_str),
            "expenses": await adapter.get_expenses(year_month=ym_str, limit=10, offset=0),
            "refresh_market_prices": await adapter.refresh_market_prices(),
        }

    http_adapter = HttpAssetQueryAdapter(
        base_url="http://testserver",
        transport=httpx.ASGITransport(app=app),
    )
    in_process_adapter = InProcessAssetQueryAdapter(
        session_factory=SessionLocal,
        provider_factory=lambda db: MarketDataProvider(
            db=db, kr_adapter=fake_market_adapter, us_adapter=fake_market_adapter
        ),
    )
    from src.backend.services.market_query_service import manual_refresh_cooldown

    try:
        manual_refresh_cooldown.reset()
        http_results = await _collect_results(http_adapter)
        manual_refresh_cooldown.reset()

        async def fail_if_http_loopback(*args, **kwargs):
            raise AssertionError("인프로세스 어댑터 실행 중 HTTP 루프백 요청이 발생해서는 안 됩니다.")

        monkeypatch.setattr(httpx.AsyncClient, "get", fail_if_http_loopback)
        monkeypatch.setattr(httpx.AsyncClient, "post", fail_if_http_loopback)
        monkeypatch.setattr(httpx.AsyncClient, "request", fail_if_http_loopback)

        in_proc_results = await _collect_results(in_process_adapter)

        for method_name, http_val in http_results.items():
            _assert_contract_parity(in_proc_results[method_name], http_val, path=method_name)
    finally:
        manual_refresh_cooldown.reset()
        await http_adapter.aclose()
        await in_process_adapter.aclose()
        app.dependency_overrides.clear()
