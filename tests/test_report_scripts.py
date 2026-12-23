# -*- coding: utf-8 -*-
"""리포트 스킬 보조 CLI 스크립트 단위 테스트 모듈입니다.

scripts/send_telegram.py, scripts/get_storage_dir.py 의 동작을
Mocking을 활용하여 독립적으로 검증합니다.
"""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch
import pytest
import httpx


@pytest.fixture
def mock_settings(monkeypatch, tmp_path):
    """임시 설정을 주입하는 fixture입니다."""
    from src.backend.config import Settings, TelegramConfig, resolve_settings_path

    storage_path = tmp_path / "test_storage"
    storage_path.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        telegram=TelegramConfig(
            bot_token="test_token_12345",
            allowed_user_ids=[12345678, 87654321],
            enabled=True,
            storage_dir=str(storage_path),
        ),
    )
    monkeypatch.setattr("src.backend.config._settings_instance", settings)
    monkeypatch.setattr("src.backend.config._settings_filepath", resolve_settings_path(None))
    return settings


# ==============================================================================
# 1. get_storage_dir.py 테스트
# ==============================================================================
def test_get_storage_dir_output(mock_settings):
    """get_storage_dir.py 스크립트가 설정된 storage_dir의 절대 경로를 올바르게 반환하는지 검증합니다."""
    from scripts.get_storage_dir import get_resolved_storage_dir

    resolved = get_resolved_storage_dir()
    assert Path(resolved).is_absolute()
    assert Path(resolved) == Path(mock_settings.telegram.storage_dir).resolve()


def test_get_storage_dir_cli(mock_settings):
    """get_storage_dir.py CLI 실행 시 stdout으로 절대 경로를 출력하는지 검증합니다."""
    env = os.environ.copy()
    env["TELEGRAM_STORAGE_DIR"] = mock_settings.telegram.storage_dir

    result = subprocess.run(
        [sys.executable, "scripts/get_storage_dir.py"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=True,
    )
    output = result.stdout.strip()
    assert Path(output).is_absolute()
    assert Path(output) == Path(mock_settings.telegram.storage_dir).resolve()


def test_get_storage_dir_with_quotes_and_spaces(monkeypatch):
    """get_storage_dir가 따옴표 및 공백이 포함된 경로를 안정적으로 해석하여 반환하는지 검증합니다."""
    from scripts.get_storage_dir import get_resolved_storage_dir
    from src.backend.config import Settings, TelegramConfig, resolve_settings_path

    # 따옴표와 공백이 포함된 Google Drive 경로
    test_dir = '  "G:/내 드라이브/투자/Asset_jun_bot_storage"  '
    settings = Settings(
        telegram=TelegramConfig(storage_dir=test_dir),
    )
    monkeypatch.setattr("src.backend.config._settings_instance", settings)
    monkeypatch.setattr("src.backend.config._settings_filepath", resolve_settings_path(None))

    resolved = get_resolved_storage_dir()
    assert Path(resolved).is_absolute()
    # 양쪽 공백 및 따옴표가 제거된 경로와 일치해야 함
    expected = Path("G:/내 드라이브/투자/Asset_jun_bot_storage").resolve()
    assert resolved == expected


# ==============================================================================
# 2. send_telegram.py 테스트
# ==============================================================================
@pytest.mark.asyncio
async def test_send_telegram_message_function(mock_settings):
    """send_telegram_message 함수가 텔레그램 Bot API로 정상 메시지를 발송하는지 검증합니다."""
    from scripts.send_telegram import send_telegram_message

    mock_resp = httpx.Response(
        status_code=200,
        json={"ok": True, "result": {"message_id": 999}},
        request=httpx.Request("POST", "https://api.telegram.org/bottest_token_12345/sendMessage"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_resp

        # 1) 기본 대상자 전체 발송
        result = await send_telegram_message("안녕하세요 테스트입니다.")
        assert "12345678" in result
        assert "87654321" in result
        assert mock_post.call_count == 2

        # 2) 특정 chat_id 지정 발송
        mock_post.reset_mock()
        result_single = await send_telegram_message("단일 전송", chat_id=12345678)
        assert "12345678" in result_single
        assert mock_post.call_count == 1


def test_send_telegram_cli_with_text_and_file(mock_settings, tmp_path):
    """send_telegram.py CLI 실행 시 텍스트 인자 및 파일 내용 발송이 정상 동작하는지 검증합니다."""
    msg_file = tmp_path / "test_report.md"
    msg_file.write_text("📊 일일 보고서 내용 파일입니다.", encoding="utf-8")

    with patch("scripts.send_telegram.send_telegram_message", new_callable=AsyncMock) as mock_send:
        from scripts.send_telegram import main_cli

        mock_send.return_value = "Telegram message sent successfully to 12345678."

        # 1) 텍스트 직접 전달
        with patch.object(sys, "argv", ["scripts/send_telegram.py", "직접 텍스트 메시지", "12345678"]):
            main_cli()
            mock_send.assert_called_with("직접 텍스트 메시지", chat_id=12345678)

        # 2) 파일 경로 전달
        mock_send.reset_mock()
        with patch.object(sys, "argv", ["scripts/send_telegram.py", str(msg_file)]):
            main_cli()
            mock_send.assert_called_with("📊 일일 보고서 내용 파일입니다.", chat_id=None)


def test_send_telegram_cli_long_markdown_file_chunks_to_all_users(mock_settings, tmp_path):
    """4,096자를 초과하는 마크다운 리포트 파일을 CLI로 전달 시 전체 허용 사용자에게 분할 발송되는지 검증합니다."""
    from scripts.send_telegram import main_cli

    part1 = "## 보유 알파 종목 주간 리포트\n" + ("A" * 2600)
    part2 = "## 실적 및 가설 점검\n" + ("B" * 2600)
    long_report = f"{part1}\n\n{part2}"

    report_file = tmp_path / "long_alpha_report.md"
    report_file.write_text(long_report, encoding="utf-8")

    ok_resp = httpx.Response(
        status_code=200,
        json={"ok": True, "result": {"message_id": 901}},
        request=httpx.Request("POST", "https://api.telegram.org/bottest_token_12345/sendMessage"),
    )

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=ok_resp) as mock_post:
        with patch.object(sys, "argv", ["scripts/send_telegram.py", str(report_file)]):
            main_cli()

    # 허용 사용자 2명 * 2개 청크 = 4회 호출
    assert mock_post.await_count == 4
    sent_by_chat: dict[int, list[str]] = {12345678: [], 87654321: []}
    for call in mock_post.await_args_list:
        payload = call.kwargs["json"]
        assert len(payload["text"]) <= 4096
        sent_by_chat[payload["chat_id"]].append(payload["text"])

    for uid in (12345678, 87654321):
        assert len(sent_by_chat[uid]) == 2
        assert "보유 알파 종목 주간 리포트" in sent_by_chat[uid][0]
        assert "실적 및 가설 점검" in sent_by_chat[uid][1]
        assert "A" * 2600 in sent_by_chat[uid][0]
        assert "B" * 2600 in sent_by_chat[uid][1]
