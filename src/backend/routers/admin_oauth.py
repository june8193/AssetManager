# -*- coding: utf-8 -*-
"""Admin 전용 사전 등록 OAuth 2.1 클라이언트 관리 라우터 모듈입니다."""

import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.oauth import OAuthConnectionResponse, OAuthConnectionRevokeResponse
from ..services.auth_service import AuthContext
from ..services.oauth_service import (
    OAuthValidationError,
    create_oauth_client,
    delete_oauth_client,
    list_oauth_clients,
    list_oauth_connections,
    revoke_oauth_connection_by_id,
    serialize_oauth_client,
)


router = APIRouter(prefix="/api/admin/oauth-clients", tags=["admin-oauth"])
connections_router = APIRouter(prefix="/api/admin/oauth-connections", tags=["admin-oauth"])


class AdminOAuthClientCreateRequest(BaseModel):
    """사전 등록 OAuth 클라이언트 생성 요청 스키마입니다."""

    client_name: str = Field(..., min_length=1, max_length=255)
    redirect_uris: list[str] = Field(..., min_length=1)


class AdminOAuthClientResponse(BaseModel):
    """사전 등록 OAuth 클라이언트 조회 응답 스키마입니다 (시크릿 미포함)."""

    id: int
    client_id: str
    client_name: str
    redirect_uris: list[str]
    token_endpoint_auth_method: str
    has_client_secret: bool
    created_by_email: str | None = None
    created_at: datetime.datetime
    last_used_at: datetime.datetime | None = None


class AdminOAuthClientCreateResponse(AdminOAuthClientResponse):
    """사전 등록 OAuth 클라이언트 생성 응답 스키마입니다 (1회성 시크릿 포함)."""

    client_secret: str


class AdminOAuthClientDeleteResponse(BaseModel):
    """사전 등록 OAuth 클라이언트 삭제 응답 스키마입니다."""

    status: str
    client_id: str


def _require_admin_context(request: Request) -> AuthContext:
    """요청 컨텍스트가 Admin 역할인지 검증하는 방어적 의존성입니다."""
    auth_ctx: AuthContext | None = getattr(request.state, "auth", None)
    if auth_ctx is None or not auth_ctx.authenticated or auth_ctx.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="관리자(Admin) 권한이 필요합니다.",
        )
    return auth_ctx


@router.get("", response_model=list[AdminOAuthClientResponse])
def list_preregistered_oauth_clients(
    _: AuthContext = Depends(_require_admin_context),
    db: Session = Depends(get_db),
) -> list[AdminOAuthClientResponse]:
    """사전 등록된 OAuth 클라이언트 목록을 조회합니다 (시크릿 미포함)."""
    rows = list_oauth_clients(db, is_dynamic=False)
    return [AdminOAuthClientResponse(**row) for row in rows]


@router.post(
    "",
    response_model=AdminOAuthClientCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_preregistered_oauth_client(
    payload: AdminOAuthClientCreateRequest,
    auth_ctx: AuthContext = Depends(_require_admin_context),
    db: Session = Depends(get_db),
) -> AdminOAuthClientCreateResponse:
    """사전 등록 OAuth 클라이언트를 생성하고 1회성 client_secret 원문을 반환합니다."""
    try:
        client_row, raw_secret = create_oauth_client(
            db,
            client_name=payload.client_name,
            redirect_uris=payload.redirect_uris,
            is_dynamic=False,
            token_endpoint_auth_method="client_secret_post",
            created_by_email=auth_ctx.email,
        )
    except OAuthValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=exc.description,
        ) from exc

    return AdminOAuthClientCreateResponse(
        **serialize_oauth_client(client_row),
        client_secret=raw_secret or "",
    )


@router.delete("/{client_id}", response_model=AdminOAuthClientDeleteResponse)
def delete_preregistered_oauth_client(
    client_id: str,
    _: AuthContext = Depends(_require_admin_context),
    db: Session = Depends(get_db),
) -> AdminOAuthClientDeleteResponse:
    """사전 등록된 OAuth 클라이언트를 삭제합니다."""
    if not delete_oauth_client(db, client_id=client_id, is_dynamic=False):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="OAuth 클라이언트를 찾을 수 없습니다.",
        )

    return AdminOAuthClientDeleteResponse(status="deleted", client_id=client_id)


@connections_router.get("", response_model=list[OAuthConnectionResponse])
def list_all_oauth_connections(
    _: AuthContext = Depends(_require_admin_context),
    db: Session = Depends(get_db),
) -> list[OAuthConnectionResponse]:
    """전체 사용자의 OAuth 연결 목록을 조회합니다 (Admin 전용)."""
    rows = list_oauth_connections(db, user_email=None)
    return [OAuthConnectionResponse(**row) for row in rows]


@connections_router.delete(
    "/{connection_id}",
    response_model=OAuthConnectionRevokeResponse,
)
def force_revoke_oauth_connection(
    connection_id: int,
    _: AuthContext = Depends(_require_admin_context),
    db: Session = Depends(get_db),
) -> OAuthConnectionRevokeResponse:
    """임의의 사용자 OAuth 연결을 강제 해제합니다 (Admin 전용)."""
    connection = revoke_oauth_connection_by_id(db, connection_id=connection_id)
    if connection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="OAuth 연결을 찾을 수 없습니다.",
        )
    return OAuthConnectionRevokeResponse(status="revoked", id=connection.id)
