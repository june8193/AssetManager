# -*- coding: utf-8 -*-
"""텔레그램 커맨드 처리 및 라우팅 패키지입니다."""

import inspect
import logging
from typing import TYPE_CHECKING, Any, Awaitable, Callable

from sqlalchemy.orm import Session

from ...database import SessionLocal
from ...market import MarketDataProvider, create_default_market_provider
from .asset import handle_asset
from .daily import handle_daily
from .help import handle_help
from .ratio import handle_ratio
from .restart import RESTART_FLAG_FILENAME, handle_restart
from .signal import handle_signal
from .sync import handle_sync
from .tx import handle_transactions
from .yearly import handle_yearly

if TYPE_CHECKING:
    from ..client import TelegramClient
    from ...config import TelegramConfig

logger = logging.getLogger(__name__)


class CLICommandHandler:
    """텔레그램 슬래시 명령어를 디스패치하는 핸들러 클래스입니다."""

    def __init__(
        self,
        client: "TelegramClient",
        config: "TelegramConfig",
        session_factory: Callable[[], Session] = SessionLocal,
        provider_factory: Callable[[Session], MarketDataProvider] = create_default_market_provider,
    ):
        """CLICommandHandler 인스턴스를 초기화합니다.

        Args:
            client: 텔레그램 API 클라이언트 인스턴스
            config: 텔레그램 설정 인스턴스
            session_factory: SQLAlchemy 세션 생성 팩토리 (기본값: SessionLocal)
            provider_factory: 세션 스코프 MarketDataProvider 생성 팩토리
        """
        self.client = client
        self.config = config
        self.session_factory = session_factory
        self.provider_factory = provider_factory

        # 커맨드 매핑 테이블
        self.handlers: dict[str, Callable[..., Awaitable[None]]] = {
            "/help": handle_help,
            "/asset": handle_asset,
            "/ratio": handle_ratio,
            "/tx": handle_transactions,
            "/transactions": handle_transactions,
            "/yearly": handle_yearly,
            "/daily": handle_daily,
            "/signal": handle_signal,
            "/sync": handle_sync,
            "/restart": self._handle_restart,
        }

    async def _handle_restart(
        self,
        client: "TelegramClient",
        chat_id: int,
        text: str,
        update_id: int | None = None,
    ) -> None:
        """/restart 명령어를 위임 처리합니다."""
        await handle_restart(
            client, chat_id, text, update_id=update_id, config=self.config
        )

    async def process_cli_command(
        self,
        chat_id: int,
        text: str,
        update_id: int | None = None,
    ) -> None:
        """수신된 텍스트에서 명령어를 추출하여 등록된 핸들러로 전달합니다.

        Args:
            chat_id: 텔레그램 사용자 또는 대화방 ID
            text: 명령어 텍스트
            update_id: 수신된 텔레그램 업데이트 ID (생략 가능)
        """
        tokens = text.strip().split()
        if not tokens:
            return

        cmd = tokens[0].lower()
        # @봇이름 제거 (예: /help@MyAssetBot -> /help)
        if "@" in cmd:
            cmd = cmd.split("@")[0]

        handler = self.handlers.get(cmd)
        if not handler:
            warning_msg = (
                f"⚠️ 알 수 없는 명령어입니다: {cmd}\n"
                "사용 가능한 명령어 확인을 위해 `/help`를 입력해 보세요."
            )
            await self.client.send_message(chat_id, warning_msg)
            return

        try:
            sig = inspect.signature(handler)
            params = sig.parameters
            has_var_kw = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
            )
            supports_update_id = "update_id" in params or has_var_kw
            supports_session_factory = "session_factory" in params or has_var_kw
            supports_provider_factory = "provider_factory" in params or has_var_kw
        except (ValueError, TypeError):
            supports_update_id = False
            supports_session_factory = False
            supports_provider_factory = False

        kwargs: dict[str, Any] = {}
        if supports_update_id and update_id is not None:
            kwargs["update_id"] = update_id
        if supports_session_factory:
            kwargs["session_factory"] = self.session_factory
        if supports_provider_factory:
            kwargs["provider_factory"] = self.provider_factory

        await handler(self.client, chat_id, text, **kwargs)


__all__ = [
    "CLICommandHandler",
    "RESTART_FLAG_FILENAME",
    "handle_asset",
    "handle_daily",
    "handle_help",
    "handle_ratio",
    "handle_restart",
    "handle_signal",
    "handle_sync",
    "handle_transactions",
    "handle_yearly",
]
