# -*- coding: utf-8 -*-
"""텔레그램 메시지 발송 및 URL 리다이렉트 추적 유틸리티 모듈입니다."""

import httpx

from ..config import get_settings
from .client import TelegramClient


class TelegramMessagingError(RuntimeError):
    """텔레그램 메시지 발송 설정 누락 또는 전송 실패 예외 클래스입니다."""


async def resolve_redirect_url(url: str) -> str:
    """단축 URL 또는 리다이렉트 URL을 추적하여 최종 도달하는 원본 상세 URL을 반환합니다.

    Args:
        url: 원본 단축 또는 리다이렉트 URL

    Returns:
        최종 리다이렉트된 대상 URL
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=10.0) as client:
            response = await client.get(url, headers=headers)
            return str(response.url)
    except Exception:
        return url


async def send_telegram_message(message: str, chat_id: int | None = None) -> str:
    """설정된 TelegramClient를 통해 사용자에게 메시지를 발송합니다.

    Args:
        message: 전송할 마크다운 메시지 전문
        chat_id: 전송 대상 Chat ID (지정되지 않은 경우 allowed_user_ids 전체로 발송)

    Returns:
        성공 안내 메시지 문자열

    Raises:
        TelegramMessagingError: 발송 대상이 없거나 발송 실패 시 발생
    """
    settings = get_settings()
    bot_token = settings.telegram.bot_token
    if not bot_token:
        raise TelegramMessagingError("텔레그램 봇 토큰이 설정되어 있지 않습니다.")

    if chat_id is not None:
        target_chat_ids = [chat_id]
    else:
        target_chat_ids = list(settings.telegram.allowed_user_ids)

    if not target_chat_ids:
        raise TelegramMessagingError("텔레그램 알림을 전송할 수 있는 허용된 사용자 ID가 존재하지 않습니다.")

    tg_client = TelegramClient(bot_token=bot_token)
    success_targets: list[str] = []
    try:
        for tid in target_chat_ids:
            msg_id = await tg_client.send_message(chat_id=tid, text=message)
            if msg_id is not None:
                success_targets.append(str(tid))
            else:
                raise TelegramMessagingError(f"텔레그램 메시지 전송 실패 (chat_id: {tid})")
    finally:
        await tg_client.aclose()

    return f"Telegram message sent successfully to {', '.join(success_targets)}."
