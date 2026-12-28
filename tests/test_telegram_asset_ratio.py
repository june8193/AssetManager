# -*- coding: utf-8 -*-
"""텔레그램 자산 및 비중 조회(/asset, /ratio) E2E 슬라이스 단위 테스트입니다.

asset_client REST API 통신, MessageRenderer 마크다운 서식화,
CLI 명령어 핸들러의 Typing 액션 및 에러 처리를 검증합니다.
"""

import datetime
import httpx
import pytest
from unittest.mock import AsyncMock, MagicMock

from src.asset_query import (
    AssetQueryError as AssetClientError,
    AssetRatioItem,
    AssetRatiosResponse,
    AssetSummaryResponse,
    HttpAssetQueryAdapter,
)
from src.backend.models import TargetRatio
from src.backend.telegram.renderer import (
    MessageRenderer,
    render_asset_ratios,
    render_asset_summary,
)
from src.backend.telegram.commands.asset import handle_asset
from src.backend.telegram.commands.ratio import handle_ratio
from src.backend.telegram.commands import CLICommandHandler
from src.backend.telegram.client import TelegramClient
from src.backend.telegram.bot import TelegramBot
from src.backend.config import TelegramConfig


# ============================================================================
# 1. asset_client 단위 테스트
# ============================================================================

@pytest.mark.asyncio
async def test_asset_client_get_asset_summary_success(
    asgi_query_adapter, db_session, portfolio_builder, fake_market_adapter
):
    """get_asset_summary가 실제 /api/dashboard/summary 응답을 올바른 Pydantic 모델로 변환하는지 검증합니다."""
    today = datetime.date.today()
    acc = portfolio_builder.with_account(name="테스트계좌", provider="키움증권")
    krw = portfolio_builder.with_cash_asset("KRW")
    samsung = portfolio_builder.with_asset(ticker="005930", name="삼성전자", country="KR")
    portfolio_builder.with_exchange_rate(1350.5, currency="USD", rate_date=today)
    portfolio_builder.with_transaction(
        account=acc,
        asset=krw,
        tx_type="INITIAL_BALANCE",
        quantity=100000000.0,
        price=1.0,
        total_amount=100000000.0,
        currency="KRW",
        transaction_date=today - datetime.timedelta(days=10),
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=samsung,
        tx_type="BUY",
        quantity=100.0,
        price=70000.0,
        total_amount=7000000.0,
        currency="KRW",
        transaction_date=today - datetime.timedelta(days=5),
    )
    portfolio_builder.with_snapshot(
        account=acc,
        snapshot_date=today - datetime.timedelta(days=10),
        period_deposit=100000000.0,
        total_valuation=100000000.0,
        total_profit=0.0,
    )
    db_session.commit()
    fake_market_adapter.set_current_price("005930", 80000.0, 2.0)

    summary = await asgi_query_adapter.get_asset_summary()

    assert isinstance(summary, AssetSummaryResponse)
    # 현금(93,000,000) + 삼성전자(100 * 80,000 = 8,000,000) = 101,000,000
    assert summary.total_valuation_krw == 101000000.0
    assert summary.total_principal == 100000000.0
    assert summary.total_profit == 1000000.0
    assert summary.cumulative_roi == 1.0
    assert summary.exchange_rate["rate"] == 1350.5


@pytest.mark.asyncio
async def test_asset_client_get_asset_ratios_success(
    asgi_query_adapter, db_session, portfolio_builder, fake_market_adapter
):
    """get_asset_ratios가 실제 /api/ratios/rebalancing 응답을 올바른 Pydantic 모델로 변환하는지 검증합니다."""
    today = datetime.date.today()
    acc = portfolio_builder.with_account(name="비중계좌", provider="키움증권")
    krw = portfolio_builder.with_cash_asset("KRW")
    samsung = portfolio_builder.with_asset(
        ticker="005930",
        name="삼성전자",
        country="KR",
        major_category="주식",
        sub_category="코어(지수)",
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=krw,
        tx_type="INITIAL_BALANCE",
        quantity=10000000.0,
        price=1.0,
        total_amount=10000000.0,
        currency="KRW",
        transaction_date=today - datetime.timedelta(days=5),
    )
    portfolio_builder.with_transaction(
        account=acc,
        asset=samsung,
        tx_type="BUY",
        quantity=100.0,
        price=60000.0,
        total_amount=6000000.0,
        currency="KRW",
        transaction_date=today - datetime.timedelta(days=3),
    )
    db_session.add_all([
        TargetRatio(category_name="주식", category_type="major", target_percentage=50.0),
        TargetRatio(category_name="현금", category_type="major", target_percentage=50.0),
        TargetRatio(
            category_name="코어(지수)",
            category_type="sub",
            parent_category="주식",
            target_percentage=50.0,
        ),
    ])
    db_session.commit()
    fake_market_adapter.set_current_price("005930", 60000.0, 0.0)

    ratios = await asgi_query_adapter.get_asset_ratios()

    assert isinstance(ratios, AssetRatiosResponse)
    assert ratios.total_valuation == 10000000.0
    assert len(ratios.major_results) == 2
    stock_major = next(r for r in ratios.major_results if r.category == "주식")
    assert stock_major.current_amt == 6000000.0
    assert stock_major.diff_amt == -1000000.0
    assert len(ratios.sub_results) == 1
    assert ratios.sub_results[0].parent_category == "주식"


@pytest.mark.asyncio
async def test_asset_client_http_error_handling():
    """백엔드 API 서버 오류(HTTP 500) 시 AssetClientError가 발생하는지 검증합니다."""
    transport = httpx.MockTransport(
        lambda req: httpx.Response(status_code=500, text="Internal Server Error")
    )
    adapter = HttpAssetQueryAdapter(base_url="http://testserver", transport=transport)
    try:
        with pytest.raises(AssetClientError) as exc_info:
            await adapter.get_asset_summary()
        assert "AssetManager API 호출 실패 (HTTP 오류 코드: 500)" in str(exc_info.value)
    finally:
        await adapter.aclose()


@pytest.mark.asyncio
async def test_asset_client_network_error_handling():
    """백엔드 API 서버 연결 실패 시 AssetClientError가 발생하는지 검증합니다."""
    def _raise(_req):
        raise httpx.ConnectError("Connection refused")

    adapter = HttpAssetQueryAdapter(
        base_url="http://testserver",
        transport=httpx.MockTransport(_raise),
    )
    try:
        with pytest.raises(AssetClientError) as exc_info:
            await adapter.get_asset_summary()
        assert "연결 네트워크 오류" in str(exc_info.value)
    finally:
        await adapter.aclose()


# ============================================================================
# 2. MessageRenderer 마크다운 포맷팅 검증 테스트
# ============================================================================

def test_render_asset_summary_formatting():
    """render_asset_summary가 모바일 최적화된 불릿과 이모지 포맷으로 렌더링하는지 검증합니다."""
    summary = AssetSummaryResponse(
        total_valuation_krw=123456789.0,
        total_principal=100000000.0,
        total_profit=23456789.0,
        cumulative_roi=23.5,
        contribution_ratio=81.0,
        profit_ratio=19.0,
        exchange_rate={"rate": 1320.0, "date": "2026-09-10"},
        latest_price_date="2026-09-10",
    )

    rendered = render_asset_summary(summary)

    # 불릿과 이모지 포함 여부 검증
    assert "💰 **통합 자산 현황**" in rendered
    assert "• 총 평가자산: 123,456,789원" in rendered
    assert "• 총 투자원금: 100,000,000원" in rendered
    assert "• 누적 투자수익: +23,456,789원 (23.5%)" in rendered
    assert "📅 **기준 정보**" in rendered
    assert "• 환율 기준일: 2026-09-10 (적용 환율: 1,320.0원)" in rendered
    assert "• 주가 기준일: 2026-09-10" in rendered


def test_render_asset_summary_negative_profit():
    """손실 상태일 때 마이너스 부호가 정상 표기되는지 검증합니다."""
    summary = AssetSummaryResponse(
        total_valuation_krw=80000000.0,
        total_principal=100000000.0,
        total_profit=-20000000.0,
        cumulative_roi=-20.0,
        contribution_ratio=100.0,
        profit_ratio=0.0,
        exchange_rate={},
        latest_price_date="최근 데이터 없음",
    )

    rendered = render_asset_summary(summary)
    assert "• 누적 투자수익: -20,000,000원 (-20.0%)" in rendered


def test_render_asset_ratios_formatting():
    """render_asset_ratios가 대분류/소분류 불릿 및 리밸런싱 부호를 정확히 렌더링하는지 검증합니다."""
    ratios = AssetRatiosResponse(
        total_valuation=100000000.0,
        total_target=100000000.0,
        additional_cash=0.0,
        major_results=[
            AssetRatioItem(
                category="주식",
                parent_category=None,
                current_amt=60000000.0,
                current_ratio=60.0,
                target_percentage=50.0,
                target_amt=50000000.0,
                diff_amt=10000000.0,
            ),
            AssetRatioItem(
                category="채권",
                parent_category=None,
                current_amt=40000000.0,
                current_ratio=40.0,
                target_percentage=50.0,
                target_amt=50000000.0,
                diff_amt=-10000000.0,
            ),
        ],
        sub_results=[
            AssetRatioItem(
                category="미국주식",
                parent_category="주식",
                current_amt=40000000.0,
                current_ratio=40.0,
                target_percentage=35.0,
                target_amt=35000000.0,
                diff_amt=5000000.0,
            )
        ],
    )

    rendered = render_asset_ratios(ratios)

    assert "📊 **자산 대분류 비중 및 리밸런싱**" in rendered
    assert "• 주식: 60.0% (60,000,000원) [목표: 50.0% | 차액: +10,000,000원]" in rendered
    assert "• 채권: 40.0% (40,000,000원) [목표: 50.0% | 차액: -10,000,000원]" in rendered
    assert "🔍 **자산 소분류 비중 및 리밸런싱**" in rendered
    assert "[주식]" in rendered
    assert "  - 미국주식: 40.0% (40,000,000원) [목표: 35.0% | 차액: +5,000,000원]" in rendered


# ============================================================================
# 3. CLI 커맨드 핸들러 (/asset, /ratio) 및 에러 응답 테스트
# ============================================================================

@pytest.mark.asyncio
async def test_handle_asset_command_success(monkeypatch):
    """/asset 명령어 수신 시 Typing 액션 후 자산 요약 마크다운을 전송하는지 검증합니다."""
    from src.backend.services.dashboard_service import DashboardService

    mock_client = MagicMock(spec=TelegramClient)
    mock_client.send_chat_action = AsyncMock(return_value=True)
    mock_client.send_message = AsyncMock(return_value=123)

    summary_data = {
        "total_valuation_krw": 100000000.0,
        "total_principal": 80000000.0,
        "total_profit": 20000000.0,
        "cumulative_roi": 25.0,
        "contribution_ratio": 80.0,
        "profit_ratio": 20.0,
        "exchange_rate": {"rate": 1300.0, "date": "2026-09-12"},
        "latest_price_date": "2026-09-12",
    }

    async def _fake_summary(_self, force_update=False):
        return summary_data

    monkeypatch.setattr(DashboardService, "get_dashboard_summary", _fake_summary)
    await handle_asset(
        mock_client,
        chat_id=12345,
        text="/asset",
        session_factory=lambda: MagicMock(),
        provider_factory=lambda _db: MagicMock(),
    )

    mock_client.send_chat_action.assert_awaited_once_with(12345, "typing")
    mock_client.send_message.assert_awaited_once()
    chat_id, sent_msg = mock_client.send_message.await_args[0]
    assert chat_id == 12345
    assert "💰 **통합 자산 현황**" in sent_msg
    assert "100,000,000원" in sent_msg


@pytest.mark.asyncio
async def test_handle_asset_command_error_friendly_message(monkeypatch):
    """/asset 명령어 처리 중 도메인 에러 발생 시 사용자 친화적인 에러 메시지를 응답하는지 검증합니다."""
    from src.backend.services.dashboard_service import DashboardService

    mock_client = MagicMock(spec=TelegramClient)
    mock_client.send_chat_action = AsyncMock(return_value=True)
    mock_client.send_message = AsyncMock(return_value=124)

    async def _fail_summary(_self, force_update=False):
        raise RuntimeError("서버 응답 오류 (500)")

    monkeypatch.setattr(DashboardService, "get_dashboard_summary", _fail_summary)
    await handle_asset(
        mock_client,
        chat_id=12345,
        text="/asset",
        session_factory=lambda: MagicMock(),
        provider_factory=lambda _db: MagicMock(),
    )

    mock_client.send_chat_action.assert_awaited_once_with(12345, "typing")
    mock_client.send_message.assert_awaited_once()
    chat_id, sent_msg = mock_client.send_message.await_args[0]
    assert chat_id == 12345
    assert "⚠️ 자산 정보를 가져오는데 실패했습니다: 서버 응답 오류 (500)" in sent_msg


@pytest.mark.asyncio
async def test_handle_ratio_command_success(monkeypatch):
    """/ratio 명령어 수신 시 Typing 액션 후 비중/리밸런싱 마크다운을 전송하는지 검증합니다."""
    from src.backend.services.ratio_service import RatioService

    mock_client = MagicMock(spec=TelegramClient)
    mock_client.send_chat_action = AsyncMock(return_value=True)
    mock_client.send_message = AsyncMock(return_value=125)

    ratio_data = {
        "total_valuation": 100000000.0,
        "total_target": 100000000.0,
        "additional_cash": 0.0,
        "major_results": [],
        "sub_results": [],
    }

    async def _fake_rebalancing(_self, additional_cash=0.0):
        return ratio_data

    monkeypatch.setattr(RatioService, "calculate_rebalancing", _fake_rebalancing)
    await handle_ratio(
        mock_client,
        chat_id=12345,
        text="/ratio",
        session_factory=lambda: MagicMock(),
        provider_factory=lambda _db: MagicMock(),
    )

    mock_client.send_chat_action.assert_awaited_once_with(12345, "typing")
    mock_client.send_message.assert_awaited_once()
    chat_id, sent_msg = mock_client.send_message.await_args[0]
    assert chat_id == 12345
    assert "📊 **자산 대분류 비중 및 리밸런싱**" in sent_msg


@pytest.mark.asyncio
async def test_handle_ratio_command_error_friendly_message(monkeypatch):
    """/ratio 명령어 처리 중 도메인 에러 발생 시 사용자 친화적인 에러 메시지를 응답하는지 검증합니다."""
    from src.backend.services.ratio_service import RatioService

    mock_client = MagicMock(spec=TelegramClient)
    mock_client.send_chat_action = AsyncMock(return_value=True)
    mock_client.send_message = AsyncMock(return_value=126)

    async def _fail_rebalancing(_self, additional_cash=0.0):
        raise RuntimeError("네트워크 단절")

    monkeypatch.setattr(RatioService, "calculate_rebalancing", _fail_rebalancing)
    await handle_ratio(
        mock_client,
        chat_id=12345,
        text="/ratio",
        session_factory=lambda: MagicMock(),
        provider_factory=lambda _db: MagicMock(),
    )

    mock_client.send_chat_action.assert_awaited_once_with(12345, "typing")
    mock_client.send_message.assert_awaited_once()
    chat_id, sent_msg = mock_client.send_message.await_args[0]
    assert chat_id == 12345
    assert "⚠️ 자산 비중 정보를 가져오는데 실패했습니다: 네트워크 단절" in sent_msg


# ============================================================================
# 4. TelegramBot 롱폴링 엔드투엔드 라우팅 (/asset, /ratio) 테스트
# ============================================================================

@pytest.mark.asyncio
async def test_bot_routes_asset_command_with_mention(monkeypatch):
    """TelegramBot이 /asset@MyBot 형태의 멘션 명령어를 정상 라우팅하는지 검증합니다."""
    from src.backend.services.dashboard_service import DashboardService

    tg_config = TelegramConfig(
        bot_token="test_token",
        allowed_user_ids=[12345],
        enabled=True,
    )
    mock_client = MagicMock(spec=TelegramClient)
    mock_client.send_chat_action = AsyncMock(return_value=True)
    mock_client.send_message = AsyncMock(return_value=10)
    mock_client.get_updates = AsyncMock(
        return_value=[
            {
                "update_id": 601,
                "message": {
                    "message_id": 71,
                    "from": {"id": 12345, "first_name": "Tester"},
                    "chat": {"id": 12345},
                    "text": "/asset@MyAssetBot",
                },
            }
        ]
    )

    summary_data = {
        "total_valuation_krw": 50000000.0,
        "total_principal": 40000000.0,
        "total_profit": 10000000.0,
        "cumulative_roi": 25.0,
        "contribution_ratio": 80.0,
        "profit_ratio": 20.0,
        "exchange_rate": {"rate": 1300.0, "date": "2026-09-12"},
        "latest_price_date": "2026-09-12",
    }

    async def _fake_summary(_self, force_update=False):
        return summary_data

    monkeypatch.setattr(DashboardService, "get_dashboard_summary", _fake_summary)
    bot = TelegramBot(
        config=tg_config,
        client=mock_client,
        session_factory=lambda: MagicMock(),
        provider_factory=lambda _db: MagicMock(),
    )
    next_offset = await bot.poll_once(offset=600)

    assert next_offset == 602
    mock_client.send_chat_action.assert_awaited_once_with(12345, "typing")
    mock_client.send_message.assert_awaited_once()
    sent_chat_id, sent_text = mock_client.send_message.await_args[0]
    assert sent_chat_id == 12345
    assert "💰 **통합 자산 현황**" in sent_text
