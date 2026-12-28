# -*- coding: utf-8 -*-
"""AssetManager MCP 도구용 백엔드 DB 세션 및 MarketDataProvider 컨텍스트 바인딩 모듈입니다."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import datetime
from typing import Callable, Iterator

from sqlalchemy.orm import Session

from src.backend.database import SessionLocal
from src.backend.market import MarketDataProvider, create_default_market_provider


@dataclass(frozen=True)
class BackendContext:
    """MCP 도구 실행 시 사용할 세션·마켓 프로바이더 팩토리 묶음입니다."""

    session_factory: Callable[[], Session] = SessionLocal
    provider_factory: Callable[[Session], MarketDataProvider] = create_default_market_provider


_DEFAULT_BACKEND_CONTEXT = BackendContext()

_active_backend_context: ContextVar[BackendContext | None] = ContextVar(
    "mcp_active_backend_context",
    default=None,
)


def get_backend_context() -> BackendContext:
    """현재 실행 컨텍스트에 바인딩된 BackendContext를 반환합니다."""
    return _active_backend_context.get() or _DEFAULT_BACKEND_CONTEXT


@contextmanager
def use_backend_context(
    session_factory: Callable[[], Session] = SessionLocal,
    provider_factory: Callable[[Session], MarketDataProvider] | None = None,
) -> Iterator[BackendContext]:
    """현재 비동기 컨텍스트에서 MCP 도구가 사용할 세션·프로바이더 팩토리를 임시 바인딩합니다.

    Args:
        session_factory: SQLAlchemy 세션 생성 팩토리
        provider_factory: 세션 스코프 MarketDataProvider 생성 팩토리 (생략 시 기본 팩토리)

    Yields:
        바인딩된 BackendContext 인스턴스
    """
    ctx = BackendContext(
        session_factory=session_factory,
        provider_factory=provider_factory or create_default_market_provider,
    )
    token = _active_backend_context.set(ctx)
    try:
        yield ctx
    finally:
        _active_backend_context.reset(token)


@contextmanager
def open_db_session() -> Iterator[Session]:
    """현재 BackendContext의 세션 팩토리로 요청 스코프 DB 세션을 열고 종료합니다."""
    ctx = get_backend_context()
    db = ctx.session_factory()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def open_market_session() -> Iterator[tuple[Session, MarketDataProvider]]:
    """현재 BackendContext의 팩토리로 DB 세션과 세션 스코프 MarketDataProvider를 함께 제공합니다."""
    ctx = get_backend_context()
    db = ctx.session_factory()
    try:
        provider = ctx.provider_factory(db)
        yield db, provider
    finally:
        db.close()


def parse_optional_iso_date(value: str | None) -> datetime.date | None:
    """선택적 ISO 날짜 문자열(YYYY-MM-DD)을 date 객체로 변환합니다.

    Args:
        value: 변환할 날짜 문자열 또는 None/빈 문자열

    Returns:
        파싱된 ``datetime.date`` 객체 또는 None
    """
    if not value:
        return None
    return datetime.date.fromisoformat(value)
