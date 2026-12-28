# -*- coding: utf-8 -*-
"""시스템 점검 도메인 모듈(system_inspection_service)의 공개 인터페이스 테스트입니다."""

import datetime
import decimal
from pathlib import Path
from unittest.mock import patch
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.backend.services.system_inspection_service import (
    InvalidLogTypeError,
    InvalidReadOnlyQueryError,
    LogFileNotFoundError,
    SystemInspectionIOError,
    TableNotFoundError,
    execute_read_only_query,
    get_table_schema,
    list_db_tables,
    list_log_files,
    read_log_content,
)


def test_list_db_tables_returns_names_and_counts(db_session: Session, portfolio_builder):
    """DB 테이블 목록과 실제 레코드 수를 반환해야 합니다."""
    portfolio_builder.with_account(name="Main", provider="키움증권")
    portfolio_builder.db.commit()

    tables = list_db_tables(db_session)
    by_name = {t["name"]: t["row_count"] for t in tables}

    assert "accounts" in by_name
    assert by_name["accounts"] == 1
    assert all(isinstance(t["row_count"], int) for t in tables)


def test_get_table_schema_and_not_found(db_session: Session):
    """존재하는 테이블 스키마를 반환하고 없는 테이블은 TableNotFoundError를 발생시켜야 합니다."""
    schema = get_table_schema(db_session, "accounts")

    assert schema["table_name"] == "accounts"
    col_names = {col["name"] for col in schema["columns"]}
    assert {"id", "user_id", "name", "provider"}.issubset(col_names)
    assert isinstance(schema["foreign_keys"], list)

    with pytest.raises(TableNotFoundError, match="non_existent_table"):
        get_table_schema(db_session, "non_existent_table")


def test_execute_read_only_query_allows_select_and_literal_keywords(
    db_session: Session, portfolio_builder
):
    """SELECT/WITH 쿼리 및 문자열 리터럴·주석 내 금지 키워드를 허용해야 합니다."""
    portfolio_builder.with_account(name="DELETE", provider="DROP")
    portfolio_builder.db.commit()

    res = execute_read_only_query(
        db_session,
        "SELECT id, name, provider FROM accounts WHERE name = 'DELETE' /* UPDATE */ -- INSERT\n",
        limit=10,
    )
    assert res["columns"] == ["id", "name", "provider"]
    assert res["row_count"] == 1
    assert res["rows"][0][1] == "DELETE"
    assert res["truncated"] is False

    cte_res = execute_read_only_query(
        db_session,
        "WITH cte AS (SELECT id FROM accounts) SELECT id FROM cte",
    )
    assert cte_res["columns"] == ["id"]
    assert cte_res["row_count"] == 1


def test_execute_read_only_query_truncation_and_value_serialization(db_session: Session):
    """limit 초과 시 truncated=True를 반환하고 특수 타입을 JSON 호환 값으로 직렬화해야 합니다."""
    sample_dt = datetime.datetime(2026, 7, 1, 9, 30, 0)
    sample_uuid = uuid.UUID("12345678-1234-5678-1234-567812345678")
    db_session.execute(
        text("CREATE TABLE _tmp_inspect (id INTEGER, amt NUMERIC, ts TEXT, raw BLOB)")
    )
    db_session.execute(text("INSERT INTO _tmp_inspect VALUES (1, 10.5, 'a', X'6869')"))
    db_session.execute(text("INSERT INTO _tmp_inspect VALUES (2, 20.25, 'b', X'6f6b')"))
    db_session.commit()

    res = execute_read_only_query(db_session, "SELECT id, amt, raw FROM _tmp_inspect ORDER BY id", limit=1)
    assert res["row_count"] == 1
    assert res["truncated"] is True
    assert res["rows"][0][2] == "hi"

    # 직렬화 헬퍼 검증을 위해 SQLite가 돌려주지 않는 파이썬 타입도 mock 행으로 확인
    class _FakeResult:
        returns_rows = True

        def keys(self):
            return ["d", "dec", "u", "p"]

        def fetchmany(self, n):
            return [(sample_dt, decimal.Decimal("12.34"), sample_uuid, Path("/tmp/x"))]

    with patch.object(db_session, "execute", return_value=_FakeResult()):
        typed_res = execute_read_only_query(db_session, "SELECT 1", limit=10)
    assert typed_res["rows"] == [
        [sample_dt.isoformat(), 12.34, str(sample_uuid), "/tmp/x"]
    ]


@pytest.mark.parametrize(
    "bad_query, expected_fragment",
    [
        ("   ", "비어 있습니다"),
        ("SELECT 1; DELETE FROM accounts;", "다중 SQL"),
        ("DELETE FROM accounts", "SELECT"),
        ("UPDATE accounts SET name = 'x'", "SELECT"),
        ("INSERT INTO accounts (user_id, name, provider) VALUES (1, 'a', 'b')", "SELECT"),
        ("DROP TABLE accounts", "SELECT"),
        ("PRAGMA table_info(accounts)", "SELECT"),
        ("SELECT * FROM no_such_table_xyz", "SQL 실행 오류"),
    ],
)
def test_execute_read_only_query_blocks_invalid_or_write_sql(
    db_session: Session, bad_query: str, expected_fragment: str
):
    """비SELECT·다중문장·금지 키워드·잘못된 SQL은 InvalidReadOnlyQueryError를 발생시켜야 합니다."""
    with pytest.raises(InvalidReadOnlyQueryError, match=expected_fragment):
        execute_read_only_query(db_session, bad_query)


def test_list_log_files_and_read_log_content_filters(tmp_path: Path):
    """허용된 디렉터리 내 로그 목록 정렬과 필터링/우선순위 규칙이 동작해야 합니다."""
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    err_file = logs_dir / "pm2-err.log"
    out_file = logs_dir / "pm2-out.log"
    custom_file = logs_dir / "custom.log"

    err_file.write_text(
        "2026-08-03 10:00:00 [INFO] Start\n"
        "2026-08-03 10:01:00 [ERROR] Boom\n"
        "2026-08-03 10:02:00 [WARN] Memory high\n",
        encoding="utf-8",
    )
    out_file.write_text("2026-08-03 10:00:00 [INFO] Output line\n", encoding="utf-8")
    custom_file.write_text("2026-08-03 10:00:00 [INFO] Custom\n", encoding="utf-8")

    files = list_log_files(allowed_log_dirs=[logs_dir.resolve()])
    assert {f["name"] for f in files} == {"pm2-err.log", "pm2-out.log", "custom.log"}

    # 기본값: pm2-err.log
    default_res = read_log_content(allowed_log_dirs=[logs_dir.resolve()])
    assert default_res["filename"] == "pm2-err.log"
    assert default_res["total_lines"] == 3

    # log_type + level + keyword + lines
    filtered = read_log_content(
        log_type="error",
        level="ERROR",
        keyword="boom",
        lines=1,
        allowed_log_dirs=[logs_dir.resolve()],
    )
    assert filtered["total_lines"] == 1
    assert filtered["lines"] == ["2026-08-03 10:01:00 [ERROR] Boom"]

    # filename 우선
    precedence = read_log_content(
        filename="custom.log",
        log_type="error",
        allowed_log_dirs=[logs_dir.resolve()],
    )
    assert precedence["filename"] == "custom.log"
    assert precedence["lines"] == ["2026-08-03 10:00:00 [INFO] Custom"]


def test_read_log_content_errors(tmp_path: Path):
    """유효하지 않은 log_type, 경로 탈출, 파일 부재, 읽기 오류를 타입화 예외로 처리해야 합니다."""
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("secret", encoding="utf-8")
    (logs_dir / "pm2-err.log").write_text("err", encoding="utf-8")

    with pytest.raises(InvalidLogTypeError, match="log_type"):
        read_log_content(log_type="unknown", allowed_log_dirs=[logs_dir.resolve()])

    with pytest.raises(LogFileNotFoundError):
        read_log_content(filename="../secret.txt", allowed_log_dirs=[logs_dir.resolve()])

    with pytest.raises(LogFileNotFoundError):
        read_log_content(filename="missing.log", allowed_log_dirs=[logs_dir.resolve()])

    # 심볼릭 링크 등 미해석 경로가 allowed_log_dirs로 전달되어도 정상 동작해야 함
    symlink_dir = tmp_path / "logs_link"
    symlink_dir.symlink_to(logs_dir)
    via_symlink = read_log_content(log_type="error", allowed_log_dirs=[symlink_dir])
    assert via_symlink["filename"] == "pm2-err.log"
    assert via_symlink["lines"] == ["err"]

    with patch("builtins.open", side_effect=OSError("disk error")):
        with pytest.raises(SystemInspectionIOError, match="로그 파일 읽기 실패"):
            read_log_content(log_type="error", allowed_log_dirs=[logs_dir.resolve()])
