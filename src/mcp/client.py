# -*- coding: utf-8 -*-
"""AssetManager MCP 서버용 원격 HTTP 어댑터 및 요청별 어댑터 바인딩 모듈입니다."""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator

from src.asset_query import AssetQueryPort, HttpAssetQueryAdapter

# 공용 싱글톤 원격 HTTP 어댑터 인스턴스 (커넥션 풀 재사용 및 백엔드 스키마 공유)
query_adapter = HttpAssetQueryAdapter()

_active_query_adapter: ContextVar[AssetQueryPort | None] = ContextVar(
    "mcp_active_query_adapter",
    default=None,
)


def get_query_adapter() -> AssetQueryPort:
    """현재 실행 컨텍스트에 바인딩된 AssetQueryPort 어댑터를 반환합니다."""
    return _active_query_adapter.get() or query_adapter


@contextmanager
def use_query_adapter(adapter: AssetQueryPort) -> Iterator[None]:
    """현재 비동기 컨텍스트에서 사용할 AssetQueryPort 어댑터를 임시 바인딩합니다."""
    token = _active_query_adapter.set(adapter)
    try:
        yield
    finally:
        _active_query_adapter.reset(token)
