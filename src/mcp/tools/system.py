# -*- coding: utf-8 -*-
"""서버 DB 탐색 및 로그 조회를 위한 MCP 도구 모듈입니다.
백엔드 시스템 점검 도메인 모듈(system_inspection_service)을 직접 호출합니다.
"""

from typing import Any, Literal, Optional

from src.backend.services import system_inspection_service
from src.mcp.client import open_db_session


async def get_db_tables() -> Any:
    """서버 데이터베이스의 모든 테이블 목록과 각 테이블의 레코드 수를 조회합니다.

    Returns:
        Any: 테이블명과 레코드 수를 담은 리스트 또는 에러 메시지 딕셔너리
    """
    try:
        with open_db_session() as db:
            return system_inspection_service.list_db_tables(db)
    except Exception as e:
        return {"error": f"DB 테이블 목록 조회 실패: {str(e)}"}


async def get_db_schema(table_name: str) -> Any:
    """서버 데이터베이스 내 지정한 테이블의 상세 스키마(컬럼, 데이터 타입, PK, FK 등)를 조회합니다.

    Args:
        table_name (str): 스키마를 조회할 데이터베이스 테이블 명칭

    Returns:
        Any: 컬럼 상세 및 제약 조건 스키마 정보 또는 에러 메시지 딕셔너리
    """
    try:
        with open_db_session() as db:
            return system_inspection_service.get_table_schema(db, table_name)
    except Exception as e:
        return {"error": f"테이블 '{table_name}' 스키마 조회 실패: {str(e)}"}


async def execute_db_query(query: str, limit: Optional[int] = 500) -> Any:
    """서버 데이터베이스를 대상으로 Read-Only SELECT SQL 쿼리를 실행합니다.

    안전을 위해 SELECT, WITH, EXPLAIN SELECT 쿼리만 허용되며,
    INSERT, UPDATE, DELETE 등 수정 쿼리는 차단됩니다. 최대 500행까지 반환됩니다.

    Args:
        query (str): 실행할 SELECT SQL 쿼리문
        limit (Optional[int]): 반환할 최대 행 개수 (기본값: 500, 최대: 500)

    Returns:
        Any: 컬럼 목록 및 데이터 행 리스트 또는 에러 메시지 딕셔너리
    """
    try:
        with open_db_session() as db:
            return system_inspection_service.execute_read_only_query(
                db,
                query=query,
                limit=limit or 500,
            )
    except Exception as e:
        return {"error": f"SQL 쿼리 실행 실패: {str(e)}"}


async def get_system_logs(
    log_type: Literal["error", "output"] = "error",
    lines: Optional[int] = 100,
    level: Optional[str] = None,
    keyword: Optional[str] = None,
) -> Any:
    """서버 PC 백엔드의 최신 시스템/에러 로그 내용 및 라인을 조회합니다.

    인자 없이 호출 시 기본적으로 최신 에러 로그(log_type="error")를 조회합니다.

    Args:
        log_type (str): 조회할 로그 유형 ('error': 에러 로그, 'output': 표준 출력 로그, 기본값: 'error')
        lines (Optional[int]): 가져올 최신 라인 수 (기본값: 100)
        level (Optional[str]): 필터링할 로그 레벨 (INFO, WARN, ERROR)
        keyword (Optional[str]): 검색할 키워드

    Returns:
        Any: 필터링된 로그 라인 리스트 및 메타데이터 또는 에러 메시지 딕셔너리
    """
    if log_type not in ("error", "output"):
        return {
            "error": f"유효하지 않은 log_type입니다: '{log_type}'. 'error' 또는 'output'이어야 합니다."
        }

    try:
        return system_inspection_service.read_log_content(
            filename=None,
            log_type=log_type,
            lines=lines or 100,
            level=level,
            keyword=keyword,
        )
    except Exception as e:
        return {"error": f"시스템 로그 조회 실패: {str(e)}"}
