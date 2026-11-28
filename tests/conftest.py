import pytest
import pytest_asyncio
import httpx
import os
from fastapi.testclient import TestClient
from src.backend.database import Base, engine, SessionLocal, get_db
from src.backend.main import app
from src.backend.market import get_market_provider

@pytest.fixture
def client():
    """FastAPI TestClient 픽스처를 제공합니다."""
    return TestClient(app)

@pytest.fixture(scope="session", autouse=True)
def setup_database():
    """모든 테스트 실행 전 테이블을 생성하고 종료 후 삭제합니다.
    
    안전장치: 엔진 URL에 'assets.db'가 포함되어 있으면 실행을 중단합니다.
    """
    db_url = str(engine.url)
    if "assets.db" in db_url:
        raise RuntimeError(f"⚠️ CRITICAL: 테스트 엔진이 운영 DB(assets.db)를 바라보고 있습니다 ({db_url}). 작업을 중단합니다.")

    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()

@pytest.fixture(autouse=True)
def db_session():
    """테스트마다 In-memory DB 테이블을 새로 생성하고 종료 후 닫습니다.
    
    In-memory SQLite 환경에서는 create_all/drop_all이 수 밀리초 만에 수행되어 극도로 빠르고 격리가 완벽합니다.
    """
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)

@pytest.fixture(autouse=True)
def override_get_db(db_session):
    """FastAPI의 get_db 의존성을 테스트용 세션으로 교체합니다."""
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass
            
    app.dependency_overrides[get_db] = _override_get_db
    yield
    app.dependency_overrides.clear()

@pytest.fixture
def fake_market_adapter():
    """테스트용 FakeMarketAdapter 인스턴스를 기본 시세/환율/지수 데이터와 함께 제공합니다."""
    from src.backend.market.adapters.fake import FakeMarketAdapter

    adapter = FakeMarketAdapter()
    # 기본 환율 설정
    adapter.set_exchange_rate(1350.0, "USD", "KRW")
    # 기본 국내/해외 종목 시세 설정
    adapter.set_current_price("005930", 70000.0, 1.5)
    adapter.set_stock_name("005930", "삼성전자")
    adapter.set_current_price("AAPL", 180.0, -0.5)
    adapter.set_stock_name("AAPL", "Apple Inc.")
    # 기본 시장 지수 설정
    adapter.set_market_indices([
        {"index_name": "KOSPI", "current_price": 2600.0, "change_rate": 0.5},
        {"index_name": "KOSDAQ", "current_price": 850.0, "change_rate": -0.2},
    ], country="KR")
    adapter.set_market_indices([
        {"index_name": "S&P 500", "current_price": 5000.0, "change_rate": 0.3},
        {"index_name": "NASDAQ", "current_price": 16000.0, "change_rate": 0.7},
        {"index_name": "DOW JONES", "current_price": 39000.0, "change_rate": -0.1},
    ], country="US")
    return adapter

@pytest.fixture
def fake_market_provider(db_session, fake_market_adapter):
    """db_session 및 fake_market_adapter를 주입받은 격리된 MarketDataProvider 인스턴스를 제공합니다."""
    from src.backend.market.provider import MarketDataProvider

    provider = MarketDataProvider(
        db=db_session,
        kr_adapter=fake_market_adapter,
        us_adapter=fake_market_adapter,
    )
    return provider


@pytest.fixture
def spy_market_adapter():
    """get_current_prices 호출 이력을 기록하는 테스트용 FakeMarketAdapter 팩토리를 반환합니다."""
    from src.backend.market.adapters.fake import FakeMarketAdapter

    class SpyFakeMarketAdapter(FakeMarketAdapter):
        def __init__(self) -> None:
            super().__init__()
            self.current_price_calls: list[list[str]] = []

        async def get_current_prices(self, tickers: list[str]):
            self.current_price_calls.append(list(tickers))
            return await super().get_current_prices(tickers)

    return SpyFakeMarketAdapter


@pytest.fixture
def portfolio_builder(db_session):
    """포트폴리오(계좌·자산·환율·거래·스냅샷) 시나리오 빌더 픽스처를 제공합니다."""
    from tests.builders import PortfolioScenarioBuilder

    return PortfolioScenarioBuilder(db_session)


@pytest.fixture
def expense_builder(db_session):
    """지출(기본 카테고리·결제수단·규칙·지출 내역) 시나리오 빌더 픽스처를 제공합니다."""
    from tests.builders import ExpenseScenarioBuilder

    return ExpenseScenarioBuilder(db_session)


@pytest.fixture
def seeded_expense_categories(db_session):
    """10개 기본 지출 카테고리가 시드된 DB 상태와 이름별 매핑을 제공합니다."""
    from tests.builders import seed_expense_categories

    return seed_expense_categories(db_session)


@pytest.fixture
def asgi_app(fake_market_provider):
    """FakeMarketAdapter 기반 프로바이더가 주입된 FastAPI 앱 인스턴스를 제공합니다."""
    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        yield app
    finally:
        app.dependency_overrides.pop(get_market_provider, None)


@pytest_asyncio.fixture
async def asgi_query_adapter(asgi_app):
    """실제 FastAPI 앱 + 인메모리 SQLite를 ASGITransport로 관통하는 HttpAssetQueryAdapter를 제공합니다."""
    from src.asset_query import HttpAssetQueryAdapter

    adapter = HttpAssetQueryAdapter(
        base_url="http://testserver",
        transport=httpx.ASGITransport(app=asgi_app),
    )
    try:
        yield adapter
    finally:
        await adapter.aclose()


@pytest_asyncio.fixture
async def asgi_mcp_client(asgi_app):
    """MCP 공용 싱글톤 query_adapter를 인메모리 ASGITransport 어댑터로 전환합니다."""
    from src.mcp.client import query_adapter

    orig_base_url = query_adapter._base_url
    orig_transport = query_adapter._transport
    await query_adapter.aclose()
    query_adapter._base_url = "http://testserver"
    query_adapter._transport = httpx.ASGITransport(app=asgi_app)
    try:
        yield query_adapter
    finally:
        await query_adapter.aclose()
        query_adapter._base_url = orig_base_url
        query_adapter._transport = orig_transport


