# -*- coding: utf-8 -*-
"""텔레그램 명령어 및 스케줄러가 공유하는 DB 세션·키움 동기화 실행 헬퍼 모듈입니다."""

from contextlib import contextmanager
from typing import Any, Callable, Iterator

from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..services.kiwoom_sync_service import KiwoomTransactionService


@contextmanager
def open_session(
    session_factory: Callable[[], Session] = SessionLocal,
) -> Iterator[Session]:
    """요청 스코프 DB 세션을 열고 블록 종료 시 안전하게 닫습니다.

    Args:
        session_factory: SQLAlchemy 세션 생성 팩토리 (기본값: SessionLocal)

    Yields:
        열린 SQLAlchemy ``Session`` 객체
    """
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


async def execute_kiwoom_sync(
    session_factory: Callable[[], Session],
    days: int,
) -> Any:
    """키움증권 거래내역 동기화를 수행하고 오류 응답 시 RuntimeError를 발생시킵니다.

    Args:
        session_factory: SQLAlchemy 세션 생성 팩토리
        days: 동기화할 과거 일수

    Returns:
        ``KiwoomTransactionService.sync_transactions`` 결과

    Raises:
        RuntimeError: 동기화 응답 ``status``가 ``"error"``인 경우
    """
    with open_session(session_factory) as db:
        result = await KiwoomTransactionService().sync_transactions(db, days=days)
    if isinstance(result, dict) and result.get("status") == "error":
        raise RuntimeError(result.get("message") or "키움증권 거래내역 동기화 실패")
    return result
