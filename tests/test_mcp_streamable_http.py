# -*- coding: utf-8 -*-
"""원격 Streamable HTTP /mcp 엔드포인트 및 인프로세스 전체 도구 통합 테스트 모듈입니다."""

from contextlib import contextmanager
import json
from typing import Any

from fastapi.testclient import TestClient
import pytest

from src.backend.config import AuthConfig
from src.backend.main import app
from src.backend.market import get_market_provider
from src.backend.services import system_inspection_service
from src.backend.services.auth_service import get_auth_settings
from src.backend.services.rate_limiter import SlidingWindowRateLimiter, get_mcp_rate_limiter


EXPECTED_MCP_TOOLS: set[str] = {
    "get_asset_summary",
    "get_asset_ratios",
    "get_portfolio_status",
    "get_yearly_stats",
    "get_monthly_stats",
    "get_daily_stats",
    "get_snapshots",
    "get_watchlist_prices",
    "get_market_history",
    "get_stock_history",
    "refresh_market_prices",
    "get_transactions",
    "check_market_holiday",
    "get_db_tables",
    "get_db_schema",
    "execute_db_query",
    "get_system_logs",
    "get_expense_categories",
    "get_expense_summary",
    "get_expenses",
    "get_benchmark_attribution",
    "get_portfolio_volatility",
    "search_kr_news",
    "search_us_news",
    "get_stock_fundamentals",
}


def _build_auth_config(*, mcp_api_key: str = "test-mcp-bearer-key") -> AuthConfig:
    """테스트용 AuthConfig를 생성합니다."""
    return AuthConfig(
        google_client_id="google-client-123",
        google_client_secret="google-secret-456",
        google_redirect_uri="https://asset.example.com/api/auth/google/callback",
        oauth_state_secret="super-secret-hmac-key",
        session_cookie_secure=False,
        session_ttl_days=180,
        admin_emails=["admin@example.com"],
        viewer_emails=["viewer@example.com"],
        mcp_api_key=mcp_api_key,
    )


@contextmanager
def _mcp_client(auth_config: AuthConfig | None = None):
    """lifespan이 활성화된 TestClient와 AuthConfig·격리된 RateLimiter 오버라이드를 제공합니다."""
    cfg = auth_config or _build_auth_config()
    app.dependency_overrides[get_auth_settings] = lambda: cfg
    added_rate_limiter = get_mcp_rate_limiter not in app.dependency_overrides
    if added_rate_limiter:
        isolated_limiter = SlidingWindowRateLimiter(max_requests=1000, window_seconds=60.0)
        app.dependency_overrides[get_mcp_rate_limiter] = lambda: isolated_limiter
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_auth_settings, None)
        if added_rate_limiter:
            app.dependency_overrides.pop(get_mcp_rate_limiter, None)


def _parse_mcp_response(resp) -> dict[str, Any]:
    """Streamable HTTP(JSON 또는 SSE) 응답 본문에서 JSON-RPC 메시지를 파싱합니다."""
    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        return resp.json()
    for line in resp.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    raise AssertionError(f"예상치 못한 MCP 응답 형식: status={resp.status_code}, body={resp.text}")


def _build_initialize_payload() -> dict[str, Any]:
    """Streamable HTTP /mcp initialize JSON-RPC 요청 본문을 생성합니다."""
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest-client", "version": "1.0.0"},
        },
    }


def _initialize_mcp_session(client: TestClient, token: str) -> str:
    """Streamable HTTP /mcp 세션을 초기화하고 mcp-session-id를 반환합니다."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
    }
    init_resp = client.post(
        "/mcp",
        headers=headers,
        json=_build_initialize_payload(),
        follow_redirects=False,
    )
    assert init_resp.status_code == 200, init_resp.text
    session_id = init_resp.headers.get("mcp-session-id")
    assert session_id

    notif_resp = client.post(
        "/mcp",
        headers={**headers, "mcp-session-id": session_id},
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        follow_redirects=False,
    )
    assert notif_resp.status_code in (200, 202), notif_resp.text
    return session_id


def test_mcp_streamable_http_initialize_and_list_all_tools():
    """/mcp Streamable HTTP 엔드포인트가 초기화되고 등록된 전체 도구를 모두 반환하는지 검증합니다."""
    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        list_resp = client.post(
            "/mcp",
            headers={
                "Authorization": "Bearer test-mcp-bearer-key",
                "Accept": "application/json, text/event-stream",
                "mcp-session-id": session_id,
            },
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            follow_redirects=False,
        )
        assert list_resp.status_code == 200, list_resp.text
        payload = _parse_mcp_response(list_resp)
        tool_names = {tool["name"] for tool in payload["result"]["tools"]}
        assert tool_names == EXPECTED_MCP_TOOLS


def _call_mcp_tool(
    client: TestClient,
    session_id: str,
    token: str,
    name: str,
    arguments: dict[str, Any] | None = None,
    req_id: int = 10,
) -> dict[str, Any]:
    """Streamable HTTP /mcp 엔드포인트를 통해 MCP 도구를 호출하고 결과 JSON을 반환합니다."""
    resp = client.post(
        "/mcp",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
            "mcp-session-id": session_id,
        },
        json={
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        },
        follow_redirects=False,
    )
    assert resp.status_code == 200, resp.text
    payload = _parse_mcp_response(resp)
    assert "error" not in payload, payload
    result = payload["result"]
    assert not result.get("isError"), result
    text_content = result["content"][0]["text"]
    return json.loads(text_content)


def test_mcp_streamable_http_calls_domain_and_system_tools_in_process(
    portfolio_builder,
    seeded_expense_categories,
    fake_market_provider,
    tmp_path,
    monkeypatch,
):
    """/mcp 도구 호출이 루프백 HTTP 없이 인프로세스 어댑터로 도메인·시스템 4종 도구를 처리하는지 검증합니다."""
    portfolio_builder.with_account(name="Main", provider="키움증권")
    portfolio_builder.db.commit()

    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    (log_dir / "pm2-err.log").write_text("2026-12-21 [ERROR] Test error line\n", encoding="utf-8")
    monkeypatch.setattr(system_inspection_service, "LOGS_DIR", log_dir)
    monkeypatch.setattr(system_inspection_service, "ALLOWED_LOG_DIRS", [log_dir.resolve()])

    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        with _mcp_client() as client:
            session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")

            summary = _call_mcp_tool(client, session_id, "test-mcp-bearer-key", "get_asset_summary", req_id=10)
            assert "cumulative_roi" in summary

            categories = _call_mcp_tool(client, session_id, "test-mcp-bearer-key", "get_expense_categories", req_id=11)
            assert len(categories["categories"]) > 0

            tables = _call_mcp_tool(client, session_id, "test-mcp-bearer-key", "get_db_tables", req_id=12)
            assert any(t["name"] == "accounts" and t["row_count"] == 1 for t in tables)

            schema = _call_mcp_tool(
                client,
                session_id,
                "test-mcp-bearer-key",
                "get_db_schema",
                {"table_name": "accounts"},
                req_id=13,
            )
            assert schema["table_name"] == "accounts"

            query_res = _call_mcp_tool(
                client,
                session_id,
                "test-mcp-bearer-key",
                "execute_db_query",
                {"query": "SELECT id, name FROM accounts", "limit": 10},
                req_id=14,
            )
            assert query_res["columns"] == ["id", "name"]
            assert query_res["rows"][0][1] == "Main"

            logs_res = _call_mcp_tool(
                client,
                session_id,
                "test-mcp-bearer-key",
                "get_system_logs",
                {"log_type": "error"},
                req_id=15,
            )
            assert logs_res["filename"] == "pm2-err.log"
            assert logs_res["lines"] == ["2026-12-21 [ERROR] Test error line"]
    finally:
        app.dependency_overrides.pop(get_market_provider, None)


def test_mcp_bearer_auth_rejects_missing_invalid_and_unconfigured():
    """/mcp 요청 시 Bearer 토큰 누락·형식 오류·불일치·서버 키 미설정이면 401을 반환합니다."""
    init_body = _build_initialize_payload()
    headers_base = {"Accept": "application/json, text/event-stream"}

    with _mcp_client(_build_auth_config(mcp_api_key="test-mcp-bearer-key")) as client:
        assert client.post("/mcp", headers=headers_base, json=init_body).status_code == 401
        assert client.get("/mcp", headers=headers_base).status_code == 401
        assert client.delete("/mcp", headers=headers_base).status_code == 401
        assert (
            client.post(
                "/mcp",
                headers={**headers_base, "Authorization": "Basic dGVzdDp0ZXN0"},
                json=init_body,
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/mcp",
                headers={**headers_base, "Authorization": "Bearer "},
                json=init_body,
            ).status_code
            == 401
        )
        resp_wrong = client.post(
            "/mcp",
            headers={**headers_base, "Authorization": "Bearer wrong-key"},
            json=init_body,
        )
        assert resp_wrong.status_code == 401
        assert resp_wrong.headers.get("x-content-type-options") == "nosniff"

    with _mcp_client(_build_auth_config(mcp_api_key="")) as client:
        resp_unconfigured = client.post(
            "/mcp",
            headers={**headers_base, "Authorization": "Bearer any-token"},
            json=init_body,
        )
        assert resp_unconfigured.status_code == 401


def test_mcp_ip_sliding_window_rate_limit():
    """/mcp 엔드포인트에 IP 기반 슬라이딩 윈도우 Rate Limit(429)이 적용되는지 검증합니다."""
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)
    app.dependency_overrides[get_mcp_rate_limiter] = lambda: limiter
    init_body = _build_initialize_payload()
    headers = {
        "Authorization": "Bearer test-mcp-bearer-key",
        "Accept": "application/json, text/event-stream",
        "X-Forwarded-For": "203.0.113.10",
    }

    try:
        with _mcp_client() as client:
            assert client.post("/mcp", headers=headers, json=init_body).status_code == 200
            assert client.post("/mcp", headers=headers, json=init_body).status_code == 200
            blocked = client.post("/mcp", headers=headers, json=init_body)
            assert blocked.status_code == 429

            other_ip_resp = client.post(
                "/mcp",
                headers={**headers, "X-Forwarded-For": "203.0.113.11"},
                json=init_body,
            )
            assert other_ip_resp.status_code == 200
    finally:
        app.dependency_overrides.pop(get_mcp_rate_limiter, None)


def test_mcp_does_not_interfere_with_spa_fallback_and_excludes_mcp_subpaths(tmp_path, monkeypatch):
    """SPA fallback이 /mcp를 가로채지 않고, /mcp/* 미매칭 경로도 index.html 대신 404 JSON을 반환합니다."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>AssetManager SPA</body></html>", encoding="utf-8")
    monkeypatch.setenv("ASSET_MANAGER_FRONTEND_DIST", str(dist_dir))

    with _mcp_client() as client:
        spa_resp = client.get("/dashboard")
        assert spa_resp.status_code == 200
        assert "AssetManager SPA" in spa_resp.text

        unauth_mcp = client.get("/mcp")
        assert unauth_mcp.status_code == 401
        assert "AssetManager SPA" not in unauth_mcp.text

        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        assert session_id

        unknown_mcp_subpath = client.get("/mcp/unknown-subpath")
        assert unknown_mcp_subpath.status_code == 404
        assert unknown_mcp_subpath.headers.get("content-type", "").startswith("application/json")
        assert unknown_mcp_subpath.json()["detail"] == "Not Found"


def test_mcp_check_market_holiday_in_process():
    """/mcp check_market_holiday 도구가 KR/US 휴장일, 영업일, 미지원 국가 오류를 정상 처리하는지 검증합니다."""
    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")

        kr_holiday = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "check_market_holiday",
            {"date": "2026-01-01", "country": "kr"},
            req_id=20,
        )
        assert kr_holiday == {
            "date": "2026-01-01",
            "country": "KR",
            "is_holiday": True,
            "description": "신정연휴",
        }

        kr_open = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "check_market_holiday",
            {"date": "2026-09-10", "country": "KR"},
            req_id=21,
        )
        assert kr_open == {
            "date": "2026-09-10",
            "country": "KR",
            "is_holiday": False,
            "description": "영업일",
        }

        invalid_country = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "check_market_holiday",
            {"date": "2026-09-10", "country": "JP"},
            req_id=22,
        )
        assert "error" in invalid_country
        assert "KR" in invalid_country["error"] and "US" in invalid_country["error"]


@pytest.fixture
def mcp_fake_provider(fake_market_provider):
    """테스트 동안 FastAPI get_market_provider 의존성을 fake_market_provider로 오버라이드합니다."""
    app.dependency_overrides[get_market_provider] = lambda: fake_market_provider
    try:
        yield fake_market_provider
    finally:
        app.dependency_overrides.pop(get_market_provider, None)


def test_mcp_get_market_history_in_process(fake_market_adapter, mcp_fake_provider):
    """/mcp get_market_history가 유효 종가 필터링(>0)과 당일 실시간 시세 병합을 수행하는지 검증합니다."""
    import datetime

    today = datetime.date.today()
    d_zero = today - datetime.timedelta(days=1)
    while d_zero.weekday() >= 5:
        d_zero -= datetime.timedelta(days=1)
    d_valid = d_zero - datetime.timedelta(days=1)
    while d_valid.weekday() >= 5:
        d_valid -= datetime.timedelta(days=1)

    fake_market_adapter.set_historical_prices(
        "^KS11",
        {d_valid: 2500.0, d_zero: 0.0},
    )
    fake_market_adapter.set_current_price("^KS11", 2550.0, 1.2)

    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        res = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "get_market_history",
            {
                "tickers": "^KS11",
                "start_date": d_valid.isoformat(),
                "end_date": today.isoformat(),
            },
            req_id=23,
        )
        assert "^KS11" in res
        assert res["^KS11"] == [
            {"date": d_valid.isoformat(), "close_price": 2500.0},
            {"date": today.isoformat(), "close_price": 2550.0},
        ]


def test_mcp_get_stock_history_in_process(db_session, fake_market_adapter, mcp_fake_provider):
    """/mcp get_stock_history가 KR/US 종목 판별, 이력 조회 및 역전된 기간 오류를 검증합니다."""
    import datetime
    from src.backend.models import Stock

    db_session.add(Stock(stock_code="005930", stock_name="삼성전자", market="KOSPI"))
    db_session.commit()

    d1 = datetime.date(2026, 9, 8)
    d2 = datetime.date(2026, 9, 9)
    fake_market_adapter.set_historical_prices("005930", {d1: 71000.0, d2: 72000.0})
    fake_market_adapter.set_stock_name("AAPL", "Apple Inc.")
    fake_market_adapter.set_historical_prices("AAPL", {d1: 220.5, d2: 225.0})

    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")

        kr_res = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "get_stock_history",
            {"ticker": "005930", "start_date": "2026-09-08", "end_date": "2026-09-09"},
            req_id=24,
        )
        assert kr_res == {
            "ticker": "005930",
            "name": "삼성전자",
            "market": "KOSPI",
            "prices": [
                {"date": "2026-09-08", "close_price": 71000.0},
                {"date": "2026-09-09", "close_price": 72000.0},
            ],
        }

        us_res = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "get_stock_history",
            {"ticker": "AAPL", "start_date": "2026-09-08", "end_date": "2026-09-09"},
            req_id=25,
        )
        assert us_res == {
            "ticker": "AAPL",
            "name": "Apple Inc.",
            "market": "US",
            "prices": [
                {"date": "2026-09-08", "close_price": 220.5},
                {"date": "2026-09-09", "close_price": 225.0},
            ],
        }

        invalid_range = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "get_stock_history",
            {"ticker": "005930", "start_date": "2026-09-10", "end_date": "2026-09-08"},
            req_id=26,
        )
        assert "error" in invalid_range


@pytest.fixture
def reset_refresh_cooldown():
    """수동 시세 갱신 쿨다운 상태를 테스트 전후로 초기화합니다."""
    from src.backend.services.market_query_service import manual_refresh_cooldown

    manual_refresh_cooldown.reset()
    try:
        yield
    finally:
        manual_refresh_cooldown.reset()


def test_mcp_refresh_market_prices_in_process(
    db_session, fake_market_adapter, mcp_fake_provider, reset_refresh_cooldown, monkeypatch
):
    """/mcp refresh_market_prices가 provider.refresh_all_market_prices(is_manual=True)를 호출하는지 검증합니다."""
    from src.backend.models import Watchlist

    db_session.add(Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"))
    db_session.commit()
    fake_market_adapter.set_current_price("005930", 78500.0, 2.1)

    refresh_calls: list[bool] = []
    orig_refresh = mcp_fake_provider.refresh_all_market_prices

    async def spy_refresh(*, is_manual: bool = False, **kwargs):
        refresh_calls.append(is_manual)
        return await orig_refresh(is_manual=is_manual, **kwargs)

    monkeypatch.setattr(mcp_fake_provider, "refresh_all_market_prices", spy_refresh)
    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        res = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "refresh_market_prices",
            {},
            req_id=27,
        )
        assert res["status"] == "success"
        assert refresh_calls == [True]


def _seed_volatility_portfolio_and_prices(
    db_session, portfolio_builder, fake_market_adapter, *, user_name: str
) -> None:
    """변동성 산출 테스트용 계좌·보유자산(KRW, 005930)·10거래일 시세를 시드합니다."""
    import datetime

    today = datetime.date.today()
    portfolio_builder.with_user(user_name)
    acc = portfolio_builder.with_account(name="Main", provider="키움증권", account_type="BROKERAGE")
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
    fake_market_adapter.set_historical_prices("^GSPC", {d: 5500.0 + idx * 10.0 for idx, d in enumerate(dates)})
    fake_market_adapter.set_historical_prices("^KS11", {d: 2600.0 + idx * 5.0 for idx, d in enumerate(dates)})
    fake_market_adapter.set_current_price("005930", 72500.0, 0.8)


def test_mcp_get_portfolio_volatility_in_process(
    db_session, portfolio_builder, fake_market_adapter, mcp_fake_provider
):
    """/mcp get_portfolio_volatility가 RiskService.get_volatility_diagnosis를 호출해 정규화된 진단을 반환하는지 검증합니다."""
    _seed_volatility_portfolio_and_prices(
        db_session, portfolio_builder, fake_market_adapter, user_name="리스크테스터"
    )

    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        res = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "get_portfolio_volatility",
            {"period": "1M", "top_n": 3},
            req_id=28,
        )
        assert "error" not in res
        assert res["period"] == "1M"
        assert "portfolio" in res
        assert "annualized_volatility" in res["portfolio"]
        assert "benchmarks" in res
        assert "top_risk_contributors" in res


def test_mcp_get_benchmark_attribution_in_process(
    db_session, portfolio_builder, fake_market_adapter, mcp_fake_provider
):
    """/mcp get_benchmark_attribution이 BenchmarkService.get_attribution_summary(as_of_date=...)를 호출하는지 검증합니다."""
    import datetime

    as_of = datetime.date(2026, 9, 10)
    d_start = datetime.date(2026, 1, 2)

    portfolio_builder.with_user("벤치테스터")
    acc = portfolio_builder.with_account(name="Main", provider="키움증권", account_type="BROKERAGE")
    krw = portfolio_builder.with_asset("KRW", "원화", major_category="현금", sub_category="원화예수금", country="KR")
    samsung = portfolio_builder.with_asset("005930", "삼성전자", major_category="주식", sub_category="코어(지수)", country="KR")
    portfolio_builder.with_transaction(
        account=acc,
        asset=krw,
        transaction_date=datetime.date(2025, 12, 20),
        tx_type="DEPOSIT",
        quantity=1_000_000.0,
        price=1.0,
        currency="KRW",
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=samsung,
        transaction_date=d_start,
        tx_type="BUY",
        quantity=10.0,
        price=70_000.0,
        currency="KRW",
    )
    db_session.commit()

    for ticker, p_start, p_end in [
        ("005930", 70000.0, 77000.0),
        ("^GSPC", 5000.0, 5500.0),
        ("^IXIC", 16000.0, 17600.0),
        ("^KS11", 2500.0, 2650.0),
    ]:
        fake_market_adapter.set_historical_prices(
            ticker,
            {
                datetime.date(2025, 9, 10): p_start,
                datetime.date(2026, 1, 1): p_start,
                d_start: p_start,
                datetime.date(2026, 6, 12): p_start,
                datetime.date(2026, 8, 11): p_start,
                as_of: p_end,
            },
        )
        fake_market_adapter.set_current_price(ticker, p_end, 1.0)

    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        res = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "get_benchmark_attribution",
            {"as_of_date": as_of.isoformat()},
            req_id=29,
        )
        assert "error" not in res
        assert res["as_of_date"] == as_of.isoformat()
        assert "benchmarks" in res
        assert "holdings_attribution" in res


def test_mcp_asset_ratios_and_portfolio_status_append_volatility_metrics(
    db_session, portfolio_builder, fake_market_adapter, mcp_fake_provider
):
    """/mcp get_asset_ratios 및 get_portfolio_status가 _append_volatility_metrics로 변동성 요약 지표를 병합하는지 검증합니다."""
    _seed_volatility_portfolio_and_prices(
        db_session, portfolio_builder, fake_market_adapter, user_name="연쇄지표테스터"
    )

    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")

        ratios = _call_mcp_tool(
            client, session_id, "test-mcp-bearer-key", "get_asset_ratios", {}, req_id=30
        )
        assert "error" not in ratios
        for key in ("portfolio_volatility", "daily_volatility_pct", "sp500_volatility_ratio"):
            assert key in ratios
            assert isinstance(ratios[key], (int, float))

        status = _call_mcp_tool(
            client, session_id, "test-mcp-bearer-key", "get_portfolio_status", {}, req_id=31
        )
        assert "error" not in status
        for key in ("portfolio_volatility", "daily_volatility_pct", "sp500_volatility_ratio"):
            assert key in status
            assert isinstance(status[key], (int, float))


def test_mcp_streamable_http_calls_all_tools_in_process(
    db_session,
    portfolio_builder,
    expense_builder,
    seeded_expense_categories,
    fake_market_adapter,
    mcp_fake_provider,
    reset_refresh_cooldown,
    tmp_path,
    monkeypatch,
):
    """Streamable HTTP /mcp에 등록된 전체 MCP 도구를 모두 호출해 오류 없이 유효한 응답을 반환하는지 검증합니다."""
    import datetime
    import httpx
    from src.backend.models import ExpenseCategory, Stock, Watchlist

    today = datetime.date.today()
    _seed_volatility_portfolio_and_prices(
        db_session, portfolio_builder, fake_market_adapter, user_name="전체도구테스터"
    )
    acc = portfolio_builder.accounts[-1]
    portfolio_builder.with_snapshot(
        account=acc,
        snapshot_date=today - datetime.timedelta(days=1),
        period_deposit=1_000_000.0,
        total_valuation=1_025_000.0,
        total_profit=25_000.0,
    )
    db_session.add(Stock(stock_code="005930", stock_name="삼성전자", market="KOSPI"))
    db_session.add(Watchlist(stock_code="005930", stock_name="삼성전자", country="KR"))

    cat_food = db_session.query(ExpenseCategory).filter_by(name="식비").first()
    if cat_food is None:
        cat_food = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
        db_session.add(cat_food)
        db_session.flush()
    pm = expense_builder.with_payment_method(owner="전체도구테스터", institution="현대카드", alias="메인")
    expense_builder.with_expense(
        merchant="테스트식당",
        amount=15000.0,
        transaction_date=datetime.datetime(today.year, today.month, 1, 12, 0),
        payment_method=pm,
        category=cat_food,
    )
    db_session.commit()

    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    (log_dir / "pm2-err.log").write_text("2026-12-22 [ERROR] Regression check\n", encoding="utf-8")
    monkeypatch.setattr(system_inspection_service, "LOGS_DIR", log_dir)
    monkeypatch.setattr(system_inspection_service, "ALLOWED_LOG_DIRS", [log_dir.resolve()])

    async def fail_if_http_loopback(*args, **kwargs):
        raise AssertionError("인프로세스 /mcp 도구 실행 중 HTTP 루프백 요청이 발생해서는 안 됩니다.")

    monkeypatch.setattr(httpx.AsyncClient, "get", fail_if_http_loopback)
    monkeypatch.setattr(httpx.AsyncClient, "post", fail_if_http_loopback)

    from src.mcp.tools import fundamentals as fundamentals_tools
    from src.mcp.tools import news as news_tools

    async def fake_kr_news(**kwargs):
        return {"query": kwargs["query"], "date_range": {"start_date": None, "end_date": None}, "count": 0, "items": []}

    async def fake_us_news(**kwargs):
        return {"ticker": kwargs["ticker"], "count": 0, "items": []}

    async def fake_stock_fundamentals(**kwargs):
        return {"symbol": kwargs["ticker"], "name": "Test Corp", "quote_type": "EQUITY", "currency": "USD", "next_earnings_date": "미정", "latest_quarter": "", "metrics": {}}

    monkeypatch.setattr(news_tools, "svc_search_kr_news", fake_kr_news)
    monkeypatch.setattr(news_tools, "svc_search_us_news", fake_us_news)
    monkeypatch.setattr(fundamentals_tools, "svc_get_stock_fundamentals", fake_stock_fundamentals)

    start_str = (today - datetime.timedelta(days=14)).isoformat()
    end_str = today.isoformat()
    ym_str = today.strftime("%Y-%m")

    tool_invocations: list[tuple[str, dict[str, Any]]] = [
        ("get_asset_summary", {}),
        ("get_asset_ratios", {}),
        ("get_portfolio_status", {}),
        ("get_yearly_stats", {}),
        ("get_monthly_stats", {}),
        ("get_daily_stats", {"all_data": True}),
        ("get_snapshots", {"all_data": True}),
        ("get_watchlist_prices", {"country": "KR"}),
        ("get_market_history", {"tickers": "^KS11", "start_date": start_str, "end_date": end_str}),
        ("get_stock_history", {"ticker": "005930", "start_date": start_str, "end_date": end_str}),
        ("refresh_market_prices", {}),
        ("get_transactions", {}),
        ("check_market_holiday", {"date": "2026-09-10", "country": "KR"}),
        ("get_db_tables", {}),
        ("get_db_schema", {"table_name": "accounts"}),
        ("execute_db_query", {"query": "SELECT id, name FROM accounts", "limit": 10}),
        ("get_system_logs", {"log_type": "error"}),
        ("get_expense_categories", {}),
        ("get_expense_summary", {"year_month": ym_str}),
        ("get_expenses", {"year_month": ym_str, "limit": 10, "offset": 0}),
        ("get_benchmark_attribution", {"as_of_date": end_str}),
        ("get_portfolio_volatility", {"period": "1M", "top_n": 3}),
        ("search_kr_news", {"query": "코스피", "fetch_body": False}),
        ("search_us_news", {"ticker": "^GSPC", "fetch_body": False}),
        ("get_stock_fundamentals", {"ticker": "GOOGL"}),
    ]

    called_tools: set[str] = set()
    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        for idx, (tool_name, args) in enumerate(tool_invocations, start=100):
            res = _call_mcp_tool(
                client,
                session_id,
                "test-mcp-bearer-key",
                tool_name,
                args,
                req_id=idx,
            )
            if isinstance(res, dict):
                assert "error" not in res, f"{tool_name} 반환 오류: {res}"
            called_tools.add(tool_name)

    assert called_tools == EXPECTED_MCP_TOOLS


@pytest.mark.asyncio
async def test_mcp_server_instructions_and_tool_annotations():
    """AssetManager MCP 서버의 instructions와 전체 도구의 annotations 메타데이터를 검증합니다."""
    from src.mcp.main import mcp

    assert mcp.instructions
    assert "get_db_tables" in mcp.instructions
    assert "get_db_schema" in mcp.instructions
    assert "refresh_market_prices" in mcp.instructions
    assert "search_kr_news" in mcp.instructions
    assert "search_us_news" in mcp.instructions
    assert "get_stock_fundamentals" in mcp.instructions

    tools = await mcp.list_tools()
    assert {t.name for t in tools} == EXPECTED_MCP_TOOLS

    for tool in tools:
        assert tool.annotations is not None, f"{tool.name}에 annotations가 누락되었습니다."
        if tool.name == "refresh_market_prices":
            assert tool.annotations.readOnlyHint is False
            assert tool.annotations.destructiveHint is False
            assert tool.annotations.idempotentHint is True
        else:
            assert tool.annotations.readOnlyHint is True, f"{tool.name} readOnlyHint != True"


def test_mcp_refresh_market_prices_respects_cooldown(
    db_session, fake_market_adapter, mcp_fake_provider, reset_refresh_cooldown, monkeypatch
):
    """/mcp refresh_market_prices가 manual_refresh_cooldown 정책을 적용해 연속 호출 시 skipped를 반환하는지 검증합니다."""
    refresh_calls: list[bool] = []
    orig_refresh = mcp_fake_provider.refresh_all_market_prices

    async def spy_refresh(*, is_manual: bool = False, **kwargs):
        refresh_calls.append(is_manual)
        return await orig_refresh(is_manual=is_manual, **kwargs)

    monkeypatch.setattr(mcp_fake_provider, "refresh_all_market_prices", spy_refresh)
    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        first = _call_mcp_tool(
            client, session_id, "test-mcp-bearer-key", "refresh_market_prices", {}, req_id=201
        )
        second = _call_mcp_tool(
            client, session_id, "test-mcp-bearer-key", "refresh_market_prices", {}, req_id=202
        )
        assert first["status"] == "success"
        assert second["status"] == "skipped"
        assert refresh_calls == [True]


def test_mcp_system_logs_uses_domain_service_directly(tmp_path, monkeypatch):
    """/mcp get_system_logs가 system_router가 아닌 system_inspection_service를 직접 호출하는지 검증합니다."""
    from src.backend.services import system_inspection_service

    log_dir = tmp_path / "domain_logs"
    log_dir.mkdir()
    (log_dir / "pm2-err.log").write_text("2026-12-28 [ERROR] Direct domain log\n", encoding="utf-8")
    monkeypatch.setattr(system_inspection_service, "LOGS_DIR", log_dir)
    monkeypatch.setattr(system_inspection_service, "ALLOWED_LOG_DIRS", [log_dir.resolve()])

    with _mcp_client() as client:
        session_id = _initialize_mcp_session(client, "test-mcp-bearer-key")
        res = _call_mcp_tool(
            client,
            session_id,
            "test-mcp-bearer-key",
            "get_system_logs",
            {"log_type": "error"},
            req_id=203,
        )
        assert res["filename"] == "pm2-err.log"
        assert res["lines"] == ["2026-12-28 [ERROR] Direct domain log"]


def test_mcp_tools_and_telegram_do_not_depend_on_query_adapter_or_system_router():
    """MCP 도구·텔레그램·어댑터가 역방향 system_router 임포트와 HTTPException 재변환에 의존하지 않는지 검증합니다."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    adapter_source = (root / "src" / "backend" / "adapters" / "asset_query.py").read_text(
        encoding="utf-8"
    )
    assert "routers import system" not in adapter_source
    assert "HTTPException" not in adapter_source

    mcp_http_source = (root / "src" / "backend" / "mcp_http.py").read_text(encoding="utf-8")
    assert "InProcessAssetQueryAdapter" not in mcp_http_source

    for tool_path in sorted((root / "src" / "mcp" / "tools").glob("*.py")):
        tool_src = tool_path.read_text(encoding="utf-8")
        assert "get_query_adapter" not in tool_src, f"{tool_path.name} still calls get_query_adapter"

    telegram_root = root / "src" / "backend" / "telegram"
    for py_path in sorted(telegram_root.rglob("*.py")):
        tg_src = py_path.read_text(encoding="utf-8")
        assert "InProcessAssetQueryAdapter" not in tg_src, f"{py_path} still uses InProcessAssetQueryAdapter"
        assert "AssetQueryPort" not in tg_src, f"{py_path} still uses AssetQueryPort"
        assert "src.asset_query" not in tg_src, f"{py_path} still imports src.asset_query"

    main_source = (root / "src" / "backend" / "main.py").read_text(encoding="utf-8")
    assert "InProcessAssetQueryAdapter" not in main_source
