# -*- coding: utf-8 -*-
"""AI Agent MCP 시스템 도구 함수 백엔드 도메인 직접 호출 통합 테스트 모듈입니다."""

import pytest

from src.backend.services import system_inspection_service
from src.mcp.tools.system import (
    get_db_tables,
    get_db_schema,
    execute_db_query,
    get_system_logs,
)


@pytest.mark.asyncio
async def test_get_db_tables_mcp(mcp_backend_context, portfolio_builder):
    """get_db_tables MCP 도구가 시스템 점검 도메인 모듈을 통해 테이블 목록을 반환하는지 검증합니다."""
    portfolio_builder.with_account(name="Main", provider="키움증권")
    portfolio_builder.db.commit()

    res = await get_db_tables()

    assert isinstance(res, list)
    acc_table = next((t for t in res if t["name"] == "accounts"), None)
    assert acc_table is not None
    assert acc_table["row_count"] == 1


@pytest.mark.asyncio
async def test_get_db_schema_mcp(mcp_backend_context):
    """get_db_schema MCP 도구가 시스템 점검 도메인 모듈을 통해 테이블 스키마를 반환하는지 검증합니다."""
    res = await get_db_schema("accounts")

    assert res["table_name"] == "accounts"
    col_names = {c["name"] for c in res["columns"]}
    assert {"id", "name", "provider"}.issubset(col_names)


@pytest.mark.asyncio
async def test_execute_db_query_mcp(mcp_backend_context, portfolio_builder):
    """execute_db_query MCP 도구가 Read-Only SELECT 결과를 반환하는지 검증합니다."""
    portfolio_builder.with_account(name="Main", provider="키움증권")
    portfolio_builder.db.commit()

    res = await execute_db_query("SELECT id, name FROM accounts", limit=100)

    assert res["columns"] == ["id", "name"]
    assert res["row_count"] == 1
    assert res["rows"][0][1] == "Main"
    assert res["truncated"] is False


@pytest.mark.asyncio
async def test_get_system_logs_default_mcp(mcp_backend_context, tmp_path, monkeypatch):
    """인자 없이 get_system_logs 호출 시 system_inspection_service를 통해 error 로그를 반환하는지 검증합니다."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    (log_dir / "pm2-err.log").write_text("2026-09-12 [ERROR] Fail\n", encoding="utf-8")
    monkeypatch.setattr(system_inspection_service, "LOGS_DIR", log_dir)
    monkeypatch.setattr(system_inspection_service, "ALLOWED_LOG_DIRS", [log_dir.resolve()])

    res = await get_system_logs()

    assert res["filename"] == "pm2-err.log"
    assert res["total_lines"] == 1
    assert res["lines"] == ["2026-09-12 [ERROR] Fail"]


@pytest.mark.asyncio
async def test_get_system_logs_with_params_mcp(mcp_backend_context, tmp_path, monkeypatch):
    """log_type='output' 및 필터 파라미터가 도메인 모듈에서 정확히 필터링되는지 검증합니다."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    (log_dir / "pm2-out.log").write_text(
        "2026-09-12 [INFO] Started\n2026-09-12 [DEBUG] Noise\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(system_inspection_service, "LOGS_DIR", log_dir)
    monkeypatch.setattr(system_inspection_service, "ALLOWED_LOG_DIRS", [log_dir.resolve()])

    res = await get_system_logs(log_type="output", lines=50, level="INFO", keyword="Started")

    assert res["filename"] == "pm2-out.log"
    assert res["total_lines"] == 1
    assert res["lines"] == ["2026-09-12 [INFO] Started"]


@pytest.mark.asyncio
async def test_get_system_logs_invalid_log_type_mcp(mcp_backend_context):
    """유효하지 않은 log_type 전달 시 도메인 호출 전에 에러 응답을 반환하는지 검증합니다."""
    res = await get_system_logs(log_type="invalid_type")

    assert "error" in res
    assert "유효하지 않은 log_type" in res["error"]


@pytest.mark.asyncio
async def test_get_system_logs_domain_exception_mcp(mcp_backend_context, monkeypatch):
    """시스템 로그 도메인 호출 실패 시 에러 딕셔너리를 반환하는지 검증합니다."""
    def _raise(**_kwargs):
        raise RuntimeError("Log read failure")

    monkeypatch.setattr(system_inspection_service, "read_log_content", _raise)

    res = await get_system_logs(log_type="error")
    assert "error" in res
    assert "시스템 로그 조회 실패" in res["error"]
