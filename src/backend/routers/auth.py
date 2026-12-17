# -*- coding: utf-8 -*-
"""인증 상태 조회 및 로그아웃 엔드포인트 라우터 모듈입니다."""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import AuthConfig
from ..database import get_db
from ..services.auth_service import (
    AuthMethod,
    AuthRole,
    get_auth_settings,
    resolve_auth_context,
    revoke_session_by_token,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["auth"],
)


class AuthMeResponse(BaseModel):
    """GET /api/auth/me 응답 스키마입니다."""

    authenticated: bool
    email: str | None = None
    name: str | None = None
    picture: str | None = None
    role: AuthRole | None = None
    auth_method: AuthMethod | None = None


class LogoutResponse(BaseModel):
    """POST /api/auth/logout 응답 스키마입니다."""

    status: str
    authenticated: bool


@router.get("/me", response_model=AuthMeResponse)
def get_current_auth_me(
    request: Request,
    db: Session = Depends(get_db),
    auth_config: AuthConfig = Depends(get_auth_settings),
) -> AuthMeResponse:
    """현재 요청의 인증 상태를 조회합니다.

    프론트엔드 콘솔의 401 노이즈를 방지하기 위해 미인증 시에도 HTTP 200과
    authenticated=false 상태를 반환합니다.
    """
    ctx = resolve_auth_context(request=request, db=db, auth_config=auth_config)
    if not ctx.authenticated:
        return AuthMeResponse(authenticated=False)

    return AuthMeResponse(
        authenticated=True,
        email=ctx.email,
        name=ctx.name,
        picture=ctx.picture,
        role=ctx.role,
        auth_method=ctx.auth_method,
    )


@router.post("/logout", response_model=LogoutResponse)
def logout_current_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    auth_config: AuthConfig = Depends(get_auth_settings),
) -> LogoutResponse:
    """현재 세션 쿠키에 해당하는 DB 세션을 폐기하고 쿠키를 삭제합니다."""
    raw_token = request.cookies.get(auth_config.session_cookie_name)
    if raw_token:
        revoke_session_by_token(db=db, raw_token=raw_token)

    response.delete_cookie(
        key=auth_config.session_cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
        secure=auth_config.session_cookie_secure,
    )
    return LogoutResponse(status="ok", authenticated=False)
