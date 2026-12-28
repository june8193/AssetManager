# -*- coding: utf-8 -*-
"""텔레그램 /signal 명령어 핸들러 모듈입니다."""

import logging
from typing import TYPE_CHECKING, Callable

from sqlalchemy.orm import Session

from ...database import SessionLocal
from ...market import MarketDataProvider, create_default_market_provider
from ...services.rebalancing_signal_service import get_rebalancing_signal_status
from ..renderer import render_rebalancing_signal_status
from ..session import open_session

if TYPE_CHECKING:
    from ..client import TelegramClient

logger = logging.getLogger(__name__)


async def handle_signal(
    client: "TelegramClient",
    chat_id: int,
    text: str = "",
    session_factory: Callable[[], Session] = SessionLocal,
    provider_factory: Callable[[Session], MarketDataProvider] = create_default_market_provider,
) -> None:
    """현재 동적 리밸런싱 시장 지표, 판정 국면 및 적용 기준 요약을 전송합니다.

    Args:
        client: 텔레그램 API 클라이언트 인스턴스
        chat_id: 대상 대화방 또는 사용자 ID
        text: 사용자가 입력한 원본 명령어 텍스트
        session_factory: SQLAlchemy 세션 생성 팩토리 (기본값: SessionLocal)
        provider_factory: 세션 스코프 MarketDataProvider 생성 팩토리
    """
    await client.send_chat_action(chat_id, "typing")
    try:
        with open_session(session_factory) as db:
            provider = provider_factory(db)
            status = await get_rebalancing_signal_status(db=db, provider=provider)
        final_msg = render_rebalancing_signal_status(status)
        await client.send_message(chat_id, final_msg)
    except Exception as exc:
        logger.exception("동적 리밸런싱 신호 조회 CLI 오류: %s", exc)
        await client.send_message(
            chat_id,
            f"⚠️ 동적 리밸런싱 신호 정보를 가져오는데 실패했습니다: {exc}",
        )
