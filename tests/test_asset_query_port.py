# -*- coding: utf-8 -*-
"""AssetQueryPort 양대 어댑터(HttpAssetQueryAdapter, InProcessAssetQueryAdapter) 계약 통합 테스트입니다."""

import datetime
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.asset_query import (
    AssetQueryError,
    AssetQueryPort,
    HttpAssetQueryAdapter,
)
from src.backend.database import Base, get_db
from src.backend.main import app
from src.backend.market import FakeMarketAdapter, MarketDataProvider
from src.backend.models import (
    Account,
    AccountSnapshot,
    Expense,
    ExpenseCategory,
    PaymentMethod,
    User,
    Watchlist,
)


@pytest.fixture
def in_memory_session_factory():
    """격리된 인메모리 SQLite 세션 팩토리를 생성합니다."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        yield SessionFactory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def seeded_app(in_memory_session_factory):
    """테스트용 DB가 주입된 FastAPI app과 fake market provider를 반환합니다."""
    session = in_memory_session_factory()
    try:
        user = User(name="장준")
        session.add(user)
        session.flush()

        acc = Account(
            user_id=user.id,
            name="1234",
            provider="키움증권",
            account_type="BROKERAGE",
        )
        session.add(acc)
        session.flush()

        session.add(
            AccountSnapshot(
                account_id=acc.id,
                snapshot_date=datetime.date(2026, 9, 10),
                period_deposit=1000000.0,
                total_valuation=1200000.0,
                total_profit=200000.0,
            )
        )
        session.add(
            Watchlist(
                stock_code="005930",
                stock_name="삼성전자",
                country="KR",
            )
        )
        cat_food = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
        cat_trans = ExpenseCategory(name="교통", color="#33FF57", is_default=False)
        session.add_all([cat_food, cat_trans])
        session.flush()

        pm = PaymentMethod(owner="장준", institution="현대카드", alias="메인")
        session.add(pm)
        session.flush()

        for i in range(3):
            session.add(
                Expense(
                    payment_method_id=pm.id,
                    category_id=cat_food.id,
                    owner="장준",
                    institution="현대카드",
                    year_month="2026-09",
                    transaction_date=datetime.datetime(2026, 9, 1 + i, 12, 0),
                    merchant=f"식당{i}",
                    amount=10000.0 * (i + 1),
                )
            )
        session.add(
            Expense(
                payment_method_id=pm.id,
                category_id=cat_trans.id,
                owner="장준",
                institution="현대카드",
                year_month="2026-09",
                transaction_date=datetime.datetime(2026, 9, 5, 9, 0),
                merchant="지하철",
                amount=1500.0,
            )
        )
        session.commit()
    finally:
        session.close()

    def override_get_db():
        db = in_memory_session_factory()
        try:
            yield db
        finally:
            db.close()

    from src.backend.market import get_market_provider

    def override_market_provider():
        db = in_memory_session_factory()
        fake = FakeMarketAdapter()
        fake.set_current_price("005930", 75000.0, 1.5)
        return MarketDataProvider(db=db, kr_adapter=fake, us_adapter=fake)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_market_provider] = override_market_provider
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
async def test_in_process_adapter_no_http_loopback(in_memory_session_factory, monkeypatch):
    """InProcessAssetQueryAdapter가 HTTP 루프백 없이 인메모리 DB에서 도메인 서비스를 직접 호출하는지 검증합니다."""
    from src.backend.adapters.asset_query import InProcessAssetQueryAdapter

    session = in_memory_session_factory()
    try:
        user = User(name="장준")
        session.add(user)
        session.flush()
        acc = Account(
            user_id=user.id,
            name="1234",
            provider="키움증권",
            account_type="BROKERAGE",
        )
        session.add(acc)
        session.flush()
        session.add(
            AccountSnapshot(
                account_id=acc.id,
                snapshot_date=datetime.date(2026, 9, 10),
                period_deposit=1000000.0,
                total_valuation=1200000.0,
                total_profit=200000.0,
            )
        )
        session.add(Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"))
        session.commit()
    finally:
        session.close()

    def fail_if_http_called(*args, **kwargs):
        raise AssertionError("인프로세스 어댑터 실행 중 HTTP 요청이 발생해서는 안 됩니다.")

    monkeypatch.setattr(httpx.AsyncClient, "get", fail_if_http_called)
    monkeypatch.setattr(httpx.AsyncClient, "post", fail_if_http_called)

    fake = FakeMarketAdapter()
    fake.set_current_price("005930", 75000.0, 1.5)
    adapter = InProcessAssetQueryAdapter(
        session_factory=in_memory_session_factory,
        provider_factory=lambda db: MarketDataProvider(db=db, kr_adapter=fake, us_adapter=fake),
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
