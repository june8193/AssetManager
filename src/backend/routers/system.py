# -*- coding: utf-8 -*-
"""시스템 백그라운드 태스크 상태, DB 탐색 및 시스템 로그 관리 라우터 모듈입니다."""

from typing import Any, Dict, List, NoReturn, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.settings import (
    AuthWhitelistUpdateRequest,
    McpApiKeyRotateResponse,
    SystemRestartResponse,
    SystemSettingsResponse,
    SystemSettingsUpdateRequest,
)
from ..services import system_inspection_service
from ..services.restart_service import trigger_server_restart
from ..services.settings_service import (
    read_system_settings,
    restore_system_settings,
    rotate_mcp_api_key,
    update_auth_whitelist,
    update_system_settings,
)
from ..services.system_inspection_service import (
    ALLOWED_LOG_DIRS,
    LOG_TYPE_MAP,
    LOGS_DIR,
    InvalidLogTypeError,
    InvalidReadOnlyQueryError,
    LogFileNotFoundError,
    SystemInspectionError,
    SystemInspectionIOError,
    TableNotFoundError,
)
from ..tasks import task_manager_instance

router = APIRouter(prefix="/api/v1/system", tags=["System"])

_SYSTEM_ERROR_STATUS_MAP: tuple[tuple[type[SystemInspectionError], int], ...] = (
    (InvalidReadOnlyQueryError, status.HTTP_400_BAD_REQUEST),
    (InvalidLogTypeError, status.HTTP_400_BAD_REQUEST),
    (TableNotFoundError, status.HTTP_404_NOT_FOUND),
    (LogFileNotFoundError, status.HTTP_404_NOT_FOUND),
    (SystemInspectionIOError, status.HTTP_500_INTERNAL_SERVER_ERROR),
)


def _raise_system_http_error(err: SystemInspectionError) -> NoReturn:
    """타입화된 시스템 점검 도메인 예외를 HTTPException으로 변환합니다."""
    for error_type, http_status in _SYSTEM_ERROR_STATUS_MAP:
        if isinstance(err, error_type):
            raise HTTPException(status_code=http_status, detail=str(err)) from err
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(err)) from err


# --- Pydantic Request/Response Schemas ---


class QueryRequest(BaseModel):
    """Read-Only SQL 쿼리 요청 스키마입니다.

    Attributes:
        query (str): 실행할 Read-Only SQL 문장
        limit (Optional[int]): 반환할 최대 행 개수 (기본값: 500, 최대: 500)
    """

    query: str = Field(..., description="실행할 SELECT SQL 쿼리문")
    limit: Optional[int] = Field(500, ge=1, le=500, description="반환할 최대 행 개수 (최대 500건)")


class TableSummaryResponse(BaseModel):
    """DB 테이블 요약 정보 응답 스키마입니다.

    Attributes:
        name (str): 테이블 명칭
        row_count (int): 레코드 수
    """

    name: str = Field(..., description="테이블 명칭")
    row_count: int = Field(..., description="테이블 내 레코드 수")


class ColumnSchemaResponse(BaseModel):
    """테이블 컬럼 스키마 정의 스키마입니다.

    Attributes:
        name (str): 컬럼 명칭
        type (str): 데이터 타입
        nullable (bool): Null 허용 여부
        primary_key (bool): 기본키(PK) 여부
        default (Optional[str]): 기본값
    """

    name: str = Field(..., description="컬럼 명칭")
    type: str = Field(..., description="컬럼 데이터 타입")
    nullable: bool = Field(..., description="Null 허용 여부")
    primary_key: bool = Field(..., description="주 키(PK) 여부")
    default: Optional[str] = Field(None, description="기본값")


class TableSchemaResponse(BaseModel):
    """특정 테이블 상세 스키마 응답 스키마입니다.

    Attributes:
        table_name (str): 테이블 명칭
        columns (List[ColumnSchemaResponse]): 컬럼 스키마 목록
        foreign_keys (List[Dict[str, Any]]): 외래키 제약조건 목록
    """

    table_name: str = Field(..., description="테이블 명칭")
    columns: List[ColumnSchemaResponse] = Field(..., description="컬럼 상세 정의 목록")
    foreign_keys: List[Dict[str, Any]] = Field(..., description="외래키 정의 목록")


class QueryExecutionResponse(BaseModel):
    """Read-Only SQL 실행 결과 응답 스키마입니다.

    Attributes:
        columns (List[str]): 조회 컬럼 목록
        rows (List[List[Any]]): 조회 행 값 목록
        row_count (int): 결과 행 개수
        truncated (bool): 최대 행 제한 초과 잘림 여부
    """

    columns: List[str] = Field(..., description="조회 결과 컬럼 목록")
    rows: List[List[Any]] = Field(..., description="조회 결과 행 목록")
    row_count: int = Field(..., description="반환된 행 개수")
    truncated: bool = Field(..., description="최대 개수 초과 잘림 여부")


class LogFileResponse(BaseModel):
    """로그 파일 요약 응답 스키마입니다.

    Attributes:
        name (str): 파일명
        size_bytes (int): 크기(바이트)
        modified_at (str): 최종 수정 일시
    """

    name: str = Field(..., description="로그 파일명")
    size_bytes: int = Field(..., description="파일 크기 (바이트)")
    modified_at: str = Field(..., description="최종 수정 일시 (ISO 포맷)")


class LogContentResponse(BaseModel):
    """로그 내용 조회 응답 스키마입니다.

    Attributes:
        filename (str): 파일명
        total_lines (int): 조건에 일치하는 전체 라인 수
        lines (List[str]): 추출된 최근 라인 목록
    """

    filename: str = Field(..., description="로그 파일명")
    total_lines: int = Field(..., description="조건에 일치하는 전체 라인 수")
    lines: List[str] = Field(..., description="추출된 로그 라인 목록")


# --- API Endpoints ---


@router.get("/tasks/status")
def get_task_status():
    """백그라운드 주기적 태스크들의 현재 실행/에러 상태를 반환합니다."""
    return task_manager_instance.get_task_status()


@router.get("/db/tables", response_model=List[TableSummaryResponse])
def get_db_tables(db: Session = Depends(get_db)):
    """SQLite DB의 모든 테이블 목록과 각 테이블의 레코드 수를 반환합니다."""
    try:
        rows = system_inspection_service.list_db_tables(db)
        return [TableSummaryResponse(**row) for row in rows]
    except SystemInspectionError as err:
        _raise_system_http_error(err)


@router.get("/db/schema/{table_name}", response_model=TableSchemaResponse)
def get_table_schema(table_name: str, db: Session = Depends(get_db)):
    """특정 테이블의 상세 스키마(컬럼, 타입, PK, FK)를 반환합니다."""
    try:
        schema = system_inspection_service.get_table_schema(db, table_name)
        return TableSchemaResponse(
            table_name=schema["table_name"],
            columns=[ColumnSchemaResponse(**col) for col in schema["columns"]],
            foreign_keys=schema["foreign_keys"],
        )
    except SystemInspectionError as err:
        _raise_system_http_error(err)


@router.post("/db/query", response_model=QueryExecutionResponse)
def execute_db_query(req: QueryRequest, db: Session = Depends(get_db)):
    """Read-Only SELECT SQL 쿼리를 안전하게 실행하고 결과를 반환합니다."""
    try:
        result = system_inspection_service.execute_read_only_query(
            db,
            query=req.query,
            limit=req.limit,
        )
        return QueryExecutionResponse(**result)
    except SystemInspectionError as err:
        _raise_system_http_error(err)


@router.get("/logs/files", response_model=List[LogFileResponse])
def get_log_files():
    """서버 로그 디렉터리들에 존재하는 로그 파일 목록을 반환합니다."""
    files = system_inspection_service.list_log_files(allowed_log_dirs=ALLOWED_LOG_DIRS)
    return [LogFileResponse(**item) for item in files]


@router.get("/logs/content", response_model=LogContentResponse)
def get_log_content(
    filename: Optional[str] = Query(None, description="조회할 로그 파일명 (하위 호환용)"),
    log_type: Optional[str] = Query(None, description="로그 종류 ('error', 'output', 또는 'client')"),
    lines: int = Query(100, ge=1, le=2000, description="반환할 최대 라인 수"),
    level: Optional[str] = Query(None, description="로그 레벨 필터 (INFO, WARN, ERROR)"),
    keyword: Optional[str] = Query(None, description="검색 키워드"),
):
    """지정한 로그 파일 또는 종류(log_type)의 내용(최신 라인, 필터링 적용)을 안전하게 반환합니다."""
    try:
        result = system_inspection_service.read_log_content(
            filename=filename,
            log_type=log_type,
            lines=lines,
            level=level,
            keyword=keyword,
            allowed_log_dirs=ALLOWED_LOG_DIRS,
        )
        return LogContentResponse(**result)
    except SystemInspectionError as err:
        _raise_system_http_error(err)


# --- System Settings CRUD & Backup/Restore Endpoints ---


@router.get(
    "/settings",
    response_model=SystemSettingsResponse,
    summary="시스템 설정 조회",
    description="settings.toml 파일의 구조화된 데이터 및 원문, 백업 여부를 평문으로 조회합니다.",
)
def get_system_settings() -> SystemSettingsResponse:
    """settings.toml 파일의 구조화된 설정과 Raw 텍스트를 마스킹 없이 반환합니다."""
    return read_system_settings()


@router.put(
    "/settings",
    response_model=SystemSettingsResponse,
    summary="시스템 설정 수정 및 저장",
    description="form 또는 raw 모드로 settings.toml을 수정하고 이전 설정을 백업합니다.",
)
def put_system_settings(
    payload: SystemSettingsUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> SystemSettingsResponse:
    """설정을 수정하고 주석을 보존한 채 파일로 저장하며 직전 설정을 자동 백업합니다."""
    auth_ctx = getattr(request.state, "auth", None)
    return update_system_settings(payload, db=db, auth_ctx=auth_ctx)


@router.put(
    "/settings/auth-whitelist",
    response_model=SystemSettingsResponse,
    summary="이메일 화이트리스트 수정",
    description="admin_emails 및 viewer_emails를 수정하고 제거된 이메일의 활성 세션을 즉시 폐기합니다.",
)
def put_auth_whitelist(
    payload: AuthWhitelistUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> SystemSettingsResponse:
    """인증 화이트리스트를 안전하게 수정하고 자가 잠금 방지 및 세션 폐기를 수행합니다."""
    auth_ctx = getattr(request.state, "auth", None)
    return update_auth_whitelist(payload, db=db, auth_ctx=auth_ctx)


@router.post(
    "/settings/mcp-api-key",
    response_model=McpApiKeyRotateResponse,
    summary="MCP API Key 발급 및 재발급",
    description="새로운 MCP API Key를 생성하여 settings.toml에 저장하고 1회 원문을 반환합니다.",
)
def post_rotate_mcp_api_key() -> McpApiKeyRotateResponse:
    """새 MCP API Key를 발급(재발급)하여 기존 키를 즉시 무효화하고 1회 원문을 반환합니다."""
    return rotate_mcp_api_key()


@router.post(
    "/settings/restore",
    response_model=SystemSettingsResponse,
    summary="직전 백업 설정 복원",
    description="settings.toml.bak 백업본으로 settings.toml을 복원합니다.",
)
def restore_settings_from_backup() -> SystemSettingsResponse:
    """settings.toml.bak 파일로부터 이전 정상 설정을 복원합니다."""
    return restore_system_settings()


@router.post(
    "/restart",
    response_model=SystemRestartResponse,
    summary="서버 재시작 요청",
    description="서버 재시작 플래그를 생성하고 비동기 지연 후 백엔드 프로세스를 종료(재시작)합니다.",
)
async def restart_system() -> SystemRestartResponse:
    """서버 재시작 플래그를 설정하고 클라이언트에 200 응답 반환 후 지연 종료합니다."""
    return await trigger_server_restart()
