# -*- coding: utf-8 -*-
"""FastAPI 내장 Streamable HTTP /mcp 엔드포인트 및 인프로세스 어댑터 연결 모듈입니다."""

from contextlib import asynccontextmanager
from typing import AsyncIterator, Callable, TypeVar

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.types import Receive, Scope, Send

from src.mcp.client import use_query_adapter
from src.mcp.main import mcp

from .adapters.asset_query import InProcessAssetQueryAdapter
from .config import AuthConfig
from .database import SessionLocal
from .market import MarketDataProvider, create_default_market_provider, get_market_provider
from .services.auth_service import AuthContext, authenticate_mcp_api_key, get_auth_settings
from .services.oauth_service import authenticate_oauth_access_token, resolve_public_base_url
from .services.rate_limiter import (
    SlidingWindowRateLimiter,
    extract_client_ip,
    get_mcp_rate_limiter,
)

mcp_http_app = mcp.http_app(path="/")
_T = TypeVar("_T")


@asynccontextmanager
async def mcp_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """FastAPI lifespan 내에서 Streamable HTTP MCP 세션 매니저를 초기화·종료합니다."""
    async with mcp_http_app.lifespan(app):
        yield


def _extract_bearer_token(authorization_header: str | None) -> str | None:
    """Authorization 헤더에서 Bearer 토큰 문자열을 추출합니다."""
    if not authorization_header:
        return None
    scheme, _, token = authorization_header.strip().partition(" ")
    if scheme.lower() != "bearer":
        return None
    cleaned = token.strip()
    return cleaned or None


def _resolve_dependency(app: FastAPI, dependency: Callable[[], _T]) -> _T:
    """테스트 의존성 오버라이드를 포함해 FastAPI 의존성 인스턴스를 조회합니다."""
    override = app.dependency_overrides.get(dependency)
    if override is not None:
        return override()
    return dependency()


def _create_in_process_adapter(app: FastAPI) -> InProcessAssetQueryAdapter:
    """요청 단위 인프로세스 AssetQueryPort 어댑터를 생성합니다."""
    market_override = app.dependency_overrides.get(get_market_provider)

    def _provider_factory(db: Session) -> MarketDataProvider:
        if market_override is not None:
            return market_override()
        return create_default_market_provider(db)

    return InProcessAssetQueryAdapter(
        session_factory=SessionLocal,
        provider_factory=_provider_factory,
    )


class McpAsgiEndpoint:
    """Bearer 인증, IP rate-limit, 인프로세스 어댑터 바인딩을 적용하는 /mcp ASGI 앱입니다."""

    def __init__(self, app: FastAPI) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive=receive)

        # 1. IP 기반 슬라이딩 윈도우 Rate Limit 검사
        limiter: SlidingWindowRateLimiter = _resolve_dependency(self._app, get_mcp_rate_limiter)
        client_ip = extract_client_ip(request)
        if not limiter.allow(client_ip):
            resp = JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "MCP 요청이 너무 많습니다. 잠시 후 다시 시도해주세요."},
            )
            await resp(scope, receive, send)
            return

        # 2. Authorization: Bearer <token> 병행 인증 (정적 mcp_api_key 우선, 그 외 OAuth Access Token)
        auth_config: AuthConfig = _resolve_dependency(self._app, get_auth_settings)
        bearer_token = _extract_bearer_token(request.headers.get("authorization"))
        auth_ctx: AuthContext | None = authenticate_mcp_api_key(
            provided_key=bearer_token,
            auth_config=auth_config,
        )
        if auth_ctx is None and bearer_token is not None:
            db = SessionLocal()
            try:
                auth_ctx = authenticate_oauth_access_token(
                    db,
                    access_token=bearer_token,
                    auth_config=auth_config,
                )
            finally:
                db.close()

        if auth_ctx is None:
            public_base_url = resolve_public_base_url(request=request, auth_config=auth_config)
            resp = JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "유효한 MCP Bearer 인증 토큰이 필요합니다."},
                headers={
                    "WWW-Authenticate": (
                        f'Bearer resource_metadata="{public_base_url}/.well-known/oauth-protected-resource"'
                    ),
                },
            )
            await resp(scope, receive, send)
            return

        # 3. 인프로세스 어댑터 및 인증 역할 바인딩 후 Streamable HTTP 앱으로 위임
        adapter = _create_in_process_adapter(self._app)
        forwarded_scope = dict(scope)
        forwarded_scope["path"] = "/"
        forwarded_scope["raw_path"] = b"/"
        state = dict(forwarded_scope.get("state") or {})
        state["mcp_auth_role"] = auth_ctx.role
        forwarded_scope["state"] = state

        with use_query_adapter(adapter):
            await mcp_http_app(forwarded_scope, receive, send)
