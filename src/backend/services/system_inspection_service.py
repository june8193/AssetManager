# -*- coding: utf-8 -*-
"""시스템 DB 탐색, Read-Only SQL 검증/실행 및 로그 조회 도메인 모듈입니다.

FastAPI 등 HTTP 계층에 의존하지 않고 타입화된 도메인 예외로 오류를 보고합니다.
"""

from collections.abc import Sequence
import datetime
import decimal
from pathlib import Path
import re
from typing import Any
import uuid

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

# 허용할 로그 디렉터리 경로 목록 및 종류 매핑
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.absolute()
LOGS_DIR = PROJECT_ROOT / "backups" / "logs"
ALLOWED_LOG_DIRS = [LOGS_DIR.resolve(), (PROJECT_ROOT / "logs").resolve()]

LOG_TYPE_MAP: dict[str, str] = {
    "error": "pm2-err.log",
    "output": "pm2-out.log",
    "client": "client-pwa.log",
}

MAX_QUERY_LIMIT = 500
_FORBIDDEN_SQL_PATTERNS = (
    r"\bINSERT\b",
    r"\bUPDATE\b",
    r"\bDELETE\b",
    r"\bDROP\b",
    r"\bALTER\b",
    r"\bCREATE\b",
    r"\bTRUNCATE\b",
    r"\bREPLACE\b",
    r"\bEXEC\b",
    r"\bEXECUTE\b",
    r"\bPRAGMA\b",
)


class SystemInspectionError(ValueError):
    """시스템 점검 도메인 모듈의 기본 예외 클래스입니다."""


class InvalidReadOnlyQueryError(SystemInspectionError):
    """Read-Only SQL 검증 실패 또는 SQL 실행 오류 예외입니다."""


class InvalidLogTypeError(SystemInspectionError):
    """지원하지 않는 로그 종류(log_type) 요청 예외입니다."""


class TableNotFoundError(SystemInspectionError):
    """요청한 DB 테이블이 존재하지 않을 때 발생하는 예외입니다."""


class LogFileNotFoundError(SystemInspectionError):
    """로그 파일이 존재하지 않거나 허용 경로를 벗어났을 때 발생하는 예외입니다."""


class SystemInspectionIOError(SystemInspectionError):
    """DB 메타데이터 조회 또는 로그 파일 읽기 I/O 오류 예외입니다."""


def _get_inspector_and_tables(db: Session):
    """SQLAlchemy 세션으로부터 Inspector와 테이블 목록을 반환합니다."""
    inspector = inspect(db.get_bind())
    return inspector, inspector.get_table_names()


def _serialize_value(val: Any) -> Any:
    """DB 조회 결과 값을 JSON 직렬화 가능한 형태로 변환합니다."""
    if isinstance(val, (datetime.datetime, datetime.date, datetime.time)):
        return val.isoformat()
    if isinstance(val, decimal.Decimal):
        return float(val)
    if isinstance(val, (bytes, bytearray)):
        return val.decode("utf-8", errors="replace")
    if isinstance(val, (Path, uuid.UUID)):
        return str(val)
    return val


def _validate_read_only_query(query_str: str) -> str:
    """문자열 리터럴과 주석을 제외한 본문에서 단일 Read-Only SELECT 문인지 검증합니다.

    Args:
        query_str: 검증할 원본 SQL 쿼리 문자열

    Returns:
        검증을 통과한 단일 SQL 쿼리 문자열

    Raises:
        InvalidReadOnlyQueryError: 빈 쿼리, 다중 문장, 비SELECT 구문, 금지 키워드 포함 시
    """
    cleaned = query_str.strip()
    if not cleaned:
        raise InvalidReadOnlyQueryError("쿼리가 비어 있습니다.")

    statements = [s.strip() for s in cleaned.split(";") if s.strip()]
    if len(statements) > 1:
        raise InvalidReadOnlyQueryError(
            "다중 SQL 문장은 실행할 수 없습니다. 단일 SELECT 쿼리만 허용됩니다."
        )

    single_query = statements[0]
    code_without_comments = re.sub(r"--.*$", "", single_query, flags=re.MULTILINE)
    code_without_comments = re.sub(r"/\*.*?\*/", "", code_without_comments, flags=re.DOTALL).strip()

    code_for_keyword_check = re.sub(r"'(?:''|[^'])*'", "''", code_without_comments)
    code_for_keyword_check = re.sub(r'"(?:""|[^"])*"', '""', code_for_keyword_check)
    upper_q = code_for_keyword_check.upper().strip()

    if not (
        upper_q.startswith("SELECT")
        or upper_q.startswith("WITH")
        or upper_q.startswith("EXPLAIN SELECT")
    ):
        raise InvalidReadOnlyQueryError("안전을 위해 SELECT 쿼리만 실행할 수 있습니다.")

    for pattern in _FORBIDDEN_SQL_PATTERNS:
        if re.search(pattern, upper_q):
            raise InvalidReadOnlyQueryError(
                "안전을 위해 SELECT 쿼리만 실행할 수 있습니다. 금지 키워드가 포함되어 있습니다."
            )

    return single_query


def list_db_tables(db: Session) -> list[dict[str, Any]]:
    """DB의 모든 테이블 목록과 각 테이블의 레코드 수를 반환합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션

    Returns:
        테이블별 ``name``, ``row_count`` 딕셔너리 목록

    Raises:
        SystemInspectionIOError: DB 메타데이터 조회 중 오류 발생 시
    """
    try:
        _, table_names = _get_inspector_and_tables(db)
        result: list[dict[str, Any]] = []
        for name in table_names:
            try:
                count_res = db.execute(text(f'SELECT COUNT(*) FROM "{name}"')).scalar()
                row_count = int(count_res) if count_res is not None else 0
            except Exception:
                row_count = 0
            result.append({"name": name, "row_count": row_count})
        return result
    except Exception as exc:
        raise SystemInspectionIOError(f"테이블 목록 조회 중 오류 발생: {exc}") from exc


def get_table_schema(db: Session, table_name: str) -> dict[str, Any]:
    """특정 테이블의 상세 스키마(컬럼, 타입, PK, FK)를 반환합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션
        table_name: 조회할 테이블명

    Returns:
        ``table_name``, ``columns``, ``foreign_keys``를 포함한 스키마 딕셔너리

    Raises:
        TableNotFoundError: 테이블이 존재하지 않을 때
    """
    inspector, table_names = _get_inspector_and_tables(db)
    if table_name not in table_names:
        raise TableNotFoundError(f"테이블 '{table_name}'을(를) 찾을 수 없습니다.")

    columns = [
        {
            "name": col.get("name"),
            "type": str(col.get("type")),
            "nullable": col.get("nullable", True),
            "primary_key": bool(col.get("primary_key", 0)),
            "default": str(col.get("default")) if col.get("default") is not None else None,
        }
        for col in inspector.get_columns(table_name)
    ]
    return {
        "table_name": table_name,
        "columns": columns,
        "foreign_keys": inspector.get_foreign_keys(table_name),
    }


def execute_read_only_query(
    db: Session,
    query: str,
    limit: int | None = MAX_QUERY_LIMIT,
) -> dict[str, Any]:
    """Read-Only SELECT SQL 쿼리를 검증 후 실행하여 직렬화된 결과를 반환합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션
        query: 실행할 SELECT SQL 문장
        limit: 반환할 최대 행 개수 (기본/상한 500)

    Returns:
        ``columns``, ``rows``, ``row_count``, ``truncated``를 포함한 결과 딕셔너리

    Raises:
        InvalidReadOnlyQueryError: SQL 검증 실패 또는 실행 오류 발생 시
    """
    validated_query = _validate_read_only_query(query)
    max_limit = min(limit or MAX_QUERY_LIMIT, MAX_QUERY_LIMIT)

    try:
        res = db.execute(text(validated_query))
        if not res.returns_rows:
            return {"columns": [], "rows": [], "row_count": 0, "truncated": False}

        columns = list(res.keys())
        fetched_rows = res.fetchmany(max_limit + 1)
        truncated = len(fetched_rows) > max_limit
        rows_to_return = fetched_rows[:max_limit]

        formatted_rows = [
            [_serialize_value(item) for item in row] for row in rows_to_return
        ]
        return {
            "columns": columns,
            "rows": formatted_rows,
            "row_count": len(formatted_rows),
            "truncated": truncated,
        }
    except SystemInspectionError:
        raise
    except Exception as exc:
        raise InvalidReadOnlyQueryError(f"SQL 실행 오류: {exc}") from exc


def list_log_files(
    allowed_log_dirs: Sequence[Path] | None = None,
) -> list[dict[str, Any]]:
    """허용된 로그 디렉터리의 로그 파일 메타데이터 목록을 최신 수정순으로 반환합니다.

    Args:
        allowed_log_dirs: 탐색 허용 디렉터리 목록 (생략 시 기본 ALLOWED_LOG_DIRS)

    Returns:
        ``name``, ``size_bytes``, ``modified_at`` 딕셔너리 목록
    """
    search_dirs = allowed_log_dirs if allowed_log_dirs is not None else ALLOWED_LOG_DIRS
    files_info: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    for log_dir in search_dirs:
        if not log_dir.exists():
            continue
        for file_path in log_dir.glob("*"):
            if file_path.is_file() and file_path.name not in seen_names:
                try:
                    stat = file_path.stat()
                except Exception:
                    continue
                seen_names.add(file_path.name)
                files_info.append(
                    {
                        "name": file_path.name,
                        "size_bytes": stat.st_size,
                        "modified_at": datetime.datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    }
                )

    files_info.sort(key=lambda item: item["modified_at"], reverse=True)
    return files_info


def read_log_content(
    filename: str | None = None,
    log_type: str | None = None,
    lines: int = 100,
    level: str | None = None,
    keyword: str | None = None,
    allowed_log_dirs: Sequence[Path] | None = None,
) -> dict[str, Any]:
    """지정한 로그 파일 또는 종류(log_type)의 최신 라인을 필터링하여 반환합니다.

    Args:
        filename: 조회할 로그 파일명 (지정 시 log_type보다 우선)
        log_type: 로그 종류 ('error', 'output', 'client')
        lines: 반환할 최대 라인 수
        level: 로그 레벨 필터 (INFO, WARN, ERROR 등)
        keyword: 대소문자 무시 검색 키워드
        allowed_log_dirs: 탐색 허용 디렉터리 목록 (생략 시 기본 ALLOWED_LOG_DIRS)

    Returns:
        ``filename``, ``total_lines``, ``lines``를 포함한 딕셔너리

    Raises:
        InvalidLogTypeError: 유효하지 않은 log_type 지정 시
        LogFileNotFoundError: 허용 경로 탈출 또는 파일 부재 시
        SystemInspectionIOError: 파일 읽기 실패 시
    """
    resolved_log_type: str | None = None
    if log_type is not None:
        normalized_type = log_type.strip().lower()
        if normalized_type not in LOG_TYPE_MAP:
            raise InvalidLogTypeError(
                f"유효하지 않은 log_type입니다: '{log_type}'. 'error', 'output', 또는 'client'이어야 합니다."
            )
        resolved_log_type = normalized_type

    if filename:
        target_filename = filename
    elif resolved_log_type:
        target_filename = LOG_TYPE_MAP[resolved_log_type]
    else:
        target_filename = "pm2-err.log"

    search_dirs = allowed_log_dirs if allowed_log_dirs is not None else ALLOWED_LOG_DIRS
    target_path: Path | None = None
    for log_dir in search_dirs:
        resolved_dir = log_dir.resolve()
        candidate = (resolved_dir / target_filename).resolve()
        if candidate.is_relative_to(resolved_dir) and candidate.exists() and candidate.is_file():
            target_path = candidate
            break

    if target_path is None:
        raise LogFileNotFoundError(
            f"로그 파일 '{target_filename}'을(를) 찾을 수 없거나 접근 권한이 없습니다."
        )

    try:
        with open(target_path, "r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()
    except Exception as exc:
        raise SystemInspectionIOError(f"로그 파일 읽기 실패: {exc}") from exc

    level_upper = level.upper() if level else None
    keyword_lower = keyword.lower() if keyword else None
    filtered_lines: list[str] = []

    for line in all_lines:
        line_str = line.rstrip("\r\n")
        if level_upper and level_upper not in line_str.upper():
            continue
        if keyword_lower and keyword_lower not in line_str.lower():
            continue
        filtered_lines.append(line_str)

    tail_lines = filtered_lines[-lines:] if lines < len(filtered_lines) else filtered_lines
    return {
        "filename": target_filename,
        "total_lines": len(filtered_lines),
        "lines": tail_lines,
    }
