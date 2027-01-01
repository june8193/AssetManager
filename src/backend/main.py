# -*- coding: utf-8 -*-
"""AssetManager 백엔드 FastAPI 애플리케이션 진입점 및 생명주기 관리 모듈입니다."""

from contextlib import asynccontextmanager
import asyncio
import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .database import engine
from . import config as app_config
from .config import TelegramConfig, get_settings
from .mcp_http import McpAsgiEndpoint, mcp_lifespan
from .services.auth_service import require_api_auth
from .telegram import (
    TelegramBot,
    TelegramClient,
    MarketCloseScheduler,
    FailureAlertScheduler,
    RebalancingAlertScheduler,
)
from .routers import (
    accounts,
    admin_oauth,
    assets,
    auth,
    changelog,
    client_logs,
    transactions,
    snapshots,
    watchlist,
    stocks,
    exchange,
    dashboard,
    connection,
    ratios,
    benchmark,
    sector,
    market,
    simulation,
    portfolio,
    kiwoom,
    system,
    dividend,
    expenses,
    risk,
    oauth,
)



def should_start_background_tasks() -> bool:
    """백그라운드 주기적 태스크 매니저 기동 여부를 검사합니다.

    Returns:
        기동 가능하면 True, 테스트 또는 E2E 환경이면 False
    """
    if app_config.is_testing_env():
        return False
    return app_config.resolve_app_env() != "e2e"


def should_start_telegram(telegram_config: TelegramConfig | None = None) -> bool:
    """텔레그램 봇 및 스케줄러 기동 여부를 환경 가드와 설정을 기반으로 검사합니다.

    격리 가드 규칙:
    1. 테스트 환경(pytest 실행 중 또는 PYTEST_CURRENT_TEST 환경변수 존재)인 경우 절대 기동하지 않습니다.
    2. 개발/E2E 환경(APP_ENV=development|e2e)인 경우 절대 기동하지 않습니다 (409 Conflict 원천 방지).
    3. 봇 토큰이 비어있는 경우 기동하지 않습니다.
    4. telegram_config.enabled가 True이거나 APP_ENV가 명시적으로 'production'인 경우 기동합니다.

    Args:
        telegram_config: 텔레그램 설정 객체 (생략 시 get_settings().telegram 사용)

    Returns:
        기동 조건 충족 시 True, 그 외 False
    """
    if app_config.is_testing_env():
        return False

    app_env = app_config.resolve_app_env()
    if app_env in ("development", "e2e"):
        return False

    if telegram_config is None:
        telegram_config = get_settings().telegram

    if not telegram_config.bot_token:
        return False

    return telegram_config.enabled or app_config.is_explicit_production_env()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """서버 생명주기 관리: 시작 시 DB 초기화, 백그라운드 태스크 및 텔레그램 서비스 기동"""
    # 1. SQLite 마이그레이션 및 DB 스키마 초기화 (Alembic 기반)
    from .migrations import run_migrations
    run_migrations(engine)

    # 2. 백그라운드 주기적 태스크 매니저 가동 (테스트/E2E 환경인 경우 기동 생략)
    run_background_tasks = should_start_background_tasks()
    if run_background_tasks:
        from .tasks import task_manager_instance
        task_manager_instance.start()

    # 3. 텔레그램 봇 및 스케줄러 서비스 기동 (환경 격리 가드 통과 시)
    telegram_bot = None
    market_scheduler = None
    failure_scheduler = None
    rebalancing_scheduler = None
    telegram_client = None
    telegram_tasks: list[asyncio.Task] = []

    telegram_config = get_settings().telegram
    if should_start_telegram(telegram_config):
        telegram_client = TelegramClient(bot_token=telegram_config.bot_token)
        telegram_bot = TelegramBot(
            config=telegram_config,
            client=telegram_client,
        )
        market_scheduler = MarketCloseScheduler(
            client=telegram_client,
            config=telegram_config,
        )
        failure_scheduler = FailureAlertScheduler(
            client=telegram_client,
            config=telegram_config,
        )
        rebalancing_scheduler = RebalancingAlertScheduler(
            client=telegram_client,
            config=telegram_config,
        )

        # 비동기 백그라운드 태스크로 봇 및 스케줄러 기동
        bot_task = asyncio.create_task(telegram_bot.start_polling())
        telegram_tasks.append(bot_task)

        market_task = market_scheduler.start()
        if market_task:
            telegram_tasks.append(market_task)

        failure_task = failure_scheduler.start()
        if failure_task:
            telegram_tasks.append(failure_task)

        rebalancing_task = rebalancing_scheduler.start()
        if rebalancing_task:
            telegram_tasks.append(rebalancing_task)

    else:
        # 텔레그램 미사용 환경인 경우 서버 기동 시 잔여 재시작 플래그를 안전하게 정리
        if run_background_tasks:
            try:
                from .services.restart_service import cleanup_restart_flag
                cleanup_restart_flag()
            except Exception:
                pass

    async with mcp_lifespan(app):
        yield

    # 4. Shutdown: 텔레그램 서비스 안전한 리소스 정리 (Graceful Shutdown)
    if market_scheduler:
        market_scheduler.stop()
    if failure_scheduler:
        failure_scheduler.stop()
    if rebalancing_scheduler:
        rebalancing_scheduler.stop()

    for task in telegram_tasks:
        if not task.done():
            task.cancel()

    if telegram_bot:
        try:
            await telegram_bot.aclose()
        except Exception:
            pass
    elif telegram_client:
        try:
            await telegram_client.aclose()
        except Exception:
            pass

    # 5. Shutdown: 백그라운드 주기적 태스크 매니저 정지
    if run_background_tasks:
        from .tasks import task_manager_instance
        await task_manager_instance.stop()


SECURITY_RESPONSE_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
)


class SecurityHeadersMiddleware:
    """모든 HTTP 응답에 필수 보안 헤더를 추가하는 ASGI 미들웨어입니다."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing_keys = {k.lower() for k, _ in headers}
                for key, value in SECURITY_RESPONSE_HEADERS:
                    if key not in existing_keys:
                        headers.append((key, value))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


NO_CACHE_HEADERS: dict[str, str] = {
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
}

GUIDE_HTML_HEADERS: dict[str, str] = {
    "Cache-Control": "no-cache",
    "X-Robots-Tag": "noindex, nofollow",
}

GUIDE_ENTRY_PATHS: frozenset[str] = frozenset({
    "guide",
    "guide/",
    "guide/index.html",
})

IMMUTABLE_CACHE_HEADERS: dict[str, str] = {
    "Cache-Control": "public, max-age=31536000, immutable",
}

NO_CACHE_STATIC_FILES: frozenset[str] = frozenset({
    "index.html",
    "sw.js",
    "registerSW.js",
    "manifest.webmanifest",
    "version.json",
})


def _get_static_cache_headers(normalized_path: str) -> dict[str, str] | None:
    """정적 자산 경로에 적용할 캐시 응답 헤더를 반환합니다."""
    if normalized_path in NO_CACHE_STATIC_FILES:
        return NO_CACHE_HEADERS
    if normalized_path.startswith("assets/"):
        return IMMUTABLE_CACHE_HEADERS
    return None


def _resolve_frontend_dist_dir() -> Path:
    """프론트엔드 빌드 정적 자산 디렉토리(dist) 경로를 반환합니다."""
    override_dir = os.environ.get("ASSET_MANAGER_FRONTEND_DIST", "").strip()
    if override_dir:
        return Path(override_dir).resolve()
    return (Path(__file__).resolve().parents[1] / "frontend" / "dist").resolve()


app = FastAPI(
    title="AssetManager Backend API",
    lifespan=lifespan,
    dependencies=[Depends(require_api_auth)],
)

# CORS 활성화 (Vite 개발 서버 및 사설 IP 대역 접속을 유연하게 허용)
allow_origin_regex = (
    r"https?://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|"
    r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2[0-9]|3[0-1])\.\d{1,3}\.\d{1,3})(:\d+)?"
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=allow_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# CORSMiddleware의 preflight(OPTIONS) 직접 응답을 포함한 모든 응답에 보안 헤더 적용
app.add_middleware(SecurityHeadersMiddleware)

# 모듈화된 라우터 연결
app.include_router(auth.router)
app.include_router(admin_oauth.router)
app.include_router(admin_oauth.connections_router)
app.include_router(oauth.router)
app.include_router(changelog.router)
app.include_router(client_logs.router)
app.include_router(accounts.router)
app.include_router(assets.router)
app.include_router(transactions.router)
app.include_router(snapshots.router)
app.include_router(watchlist.router)
app.include_router(stocks.router)
app.include_router(exchange.router)
app.include_router(dashboard.router)
app.include_router(connection.router)
app.include_router(ratios.router)
app.include_router(benchmark.router)
app.include_router(sector.router)
app.include_router(market.router)
app.include_router(simulation.router)
app.include_router(portfolio.router)
app.include_router(kiwoom.router)
app.include_router(system.router)
app.include_router(dividend.router)
app.include_router(expenses.router)
app.include_router(risk.router)

# 원격 Streamable HTTP MCP 엔드포인트 (/mcp, /mcp/)
_mcp_endpoint = McpAsgiEndpoint(app)
app.add_route("/mcp", _mcp_endpoint, methods=["GET", "POST", "DELETE"])
app.add_route("/mcp/", _mcp_endpoint, methods=["GET", "POST", "DELETE"])


@app.api_route(
    "/{full_path:path}",
    methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    include_in_schema=False,
)
async def serve_frontend_spa(full_path: str, request: Request):
    """단일 포트 운영 환경에서 프론트엔드 정적 자산과 SPA fallback을 서빙합니다.

    /api/*, /mcp*, /oauth*, /.well-known* 경로는 SPA fallback에서 제외하여
    매칭되지 않은 요청에 대해 HTML이 아닌 404 JSON 오류를 반환합니다.
    """
    normalized_path = full_path.lstrip("/")
    excluded_prefixes = ("api", "mcp", "oauth", ".well-known")
    if normalized_path in excluded_prefixes or normalized_path.startswith(
        tuple(f"{prefix}/" for prefix in excluded_prefixes)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

    if request.method not in ("GET", "HEAD"):
        raise HTTPException(status_code=status.HTTP_405_METHOD_NOT_ALLOWED, detail="Method Not Allowed")

    dist_dir = _resolve_frontend_dist_dir()
    if normalized_path in GUIDE_ENTRY_PATHS:
        guide_index_file = dist_dir / "guide" / "index.html"
        if not guide_index_file.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
        return FileResponse(guide_index_file, headers=GUIDE_HTML_HEADERS)

    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

    if normalized_path:
        candidate = (dist_dir / normalized_path).resolve()
        if candidate.is_relative_to(dist_dir) and candidate.is_file():
            return FileResponse(candidate, headers=_get_static_cache_headers(normalized_path))

    return FileResponse(index_file, headers=NO_CACHE_HEADERS)


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("ASSET_MANAGER_BACKEND_PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
