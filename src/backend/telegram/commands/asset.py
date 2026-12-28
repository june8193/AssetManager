# -*- coding: utf-8 -*-
"""텔레그램 /asset 명령어 핸들러 모듈입니다."""

import logging
from typing import TYPE_CHECKING, Callable

from sqlalchemy.orm import Session

from ...database import SessionLocal
from ...market import MarketDataProvider, create_default_market_provider
from ...services.dashboard_service import DashboardService, serialize_asset_summary
from ..renderer import render_asset_summary
from ..session import open_session

if TYPE_CHECKING:
    from ..client import TelegramClient

logger = logging.getLogger(__name__)


async def handle_asset(
    client: "TelegramClient",
    chat_id: int,
    text: str = "",
    session_factory: Callable[[], Session] = SessionLocal,
    provider_factory: Callable[[Session], MarketDataProvider] = create_default_market_provider,
) -> None:
    """통합 자산 현황 정보를 조회하여 모바일 최적화 마크다운으로 전송합니다.

    사용자 체감 응답성을 향상시키기 위해 처리 전 'typing' Chat Action을 전송합니다.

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
            data = await DashboardService(db, provider=provider).get_dashboard_summary(
                force_update=False
            )
            summary = serialize_asset_summary(data)
        final_msg = render_asset_summary(summary)
        await client.send_message(chat_id, final_msg)
    except Exception as exc:
        logger.exception(f"자산 정보 조회 CLI 오류: {exc}")
        await client.send_message(chat_id, f"⚠️ 자산 정보를 가져오는데 실패했습니다: {exc}")
