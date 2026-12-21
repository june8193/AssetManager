# -*- coding: utf-8 -*-
"""인증 상태 조회 및 로그아웃 엔드포인트 라우터 모듈입니다."""

import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..adapters.google_oauth import (
    GoogleOAuthClient,
    GoogleOAuthError,
    get_google_oauth_client,
)
from ..config import AuthConfig
from ..database import get_db
from ..services.auth_service import (
    DEV_ROLE_COOKIE_NAME,
    OAUTH_STATE_COOKIE_NAME,
    OAUTH_STATE_TTL_SECONDS,
    AuthMethod,
    AuthRole,
    build_google_authorize_url,
    create_auth_session,
    create_pkce_pair,
    get_auth_settings,
    is_dev_role_switcher_enabled,
    resolve_auth_context,
    revoke_session_by_token,
    sign_oauth_state_payload,
    verify_oauth_state_with_next,
)
from ..services.rate_limiter import require_auth_rate_limit


router = APIRouter(
    prefix="/api/auth",
    tags=["auth"],
    dependencies=[Depends(require_auth_rate_limit)],
)


class AuthMeResponse(BaseModel):
    """GET /api/auth/me 응답 스키마입니다."""

    authenticated: bool
    email: str | None = None
    name: str | None = None
    picture: str | None = None
    role: AuthRole | None = None
    auth_method: AuthMethod | None = None
    dev_role_switcher_enabled: bool = False


class LogoutResponse(BaseModel):
    """POST /api/auth/logout 응답 스키마입니다."""

    status: str
    authenticated: bool


class DevRoleSwitchRequest(BaseModel):
    """POST /api/auth/dev/role 요청 스키마입니다."""

    role: Literal["admin", "viewer"]


class DevRoleSwitchResponse(BaseModel):
    """POST /api/auth/dev/role 응답 스키마입니다."""

    status: str
    role: Literal["admin", "viewer"]
    dev_role_switcher_enabled: bool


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
    switcher_enabled = is_dev_role_switcher_enabled(auth_config)
    ctx = resolve_auth_context(request=request, db=db, auth_config=auth_config)
    if not ctx.authenticated:
        return AuthMeResponse(
            authenticated=False,
            dev_role_switcher_enabled=switcher_enabled,
        )

    return AuthMeResponse(
        authenticated=True,
        email=ctx.email,
        name=ctx.name,
        picture=ctx.picture,
        role=ctx.role,
        auth_method=ctx.auth_method,
        dev_role_switcher_enabled=switcher_enabled,
    )


@router.post("/dev/role", response_model=DevRoleSwitchResponse)
def switch_dev_role(
    payload: DevRoleSwitchRequest,
    response: Response,
    auth_config: AuthConfig = Depends(get_auth_settings),
) -> DevRoleSwitchResponse:
    """개발/E2E 환경 전용으로 현재 요청자의 Admin/Viewer 역할을 전환합니다."""
    if not is_dev_role_switcher_enabled(auth_config):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not Found",
        )

    response.set_cookie(
        key=DEV_ROLE_COOKIE_NAME,
        value=payload.role,
        path="/",
        httponly=True,
        samesite="lax",
        secure=False,
    )
    return DevRoleSwitchResponse(
        status="ok",
        role=payload.role,
        dev_role_switcher_enabled=True,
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


def _require_google_oauth_config(
    auth_config: AuthConfig,
    *,
    require_client_secret: bool = False,
) -> None:
    """Google OAuth 엔드포인트 실행에 필요한 필수 설정 존재 여부를 검증합니다."""
    required_fields = [
        auth_config.google_client_id.strip(),
        auth_config.google_redirect_uri.strip(),
        auth_config.oauth_state_secret.strip(),
    ]
    if require_client_secret:
        required_fields.append(auth_config.google_client_secret.strip())

    if not all(required_fields):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google OAuth 설정이 완료되지 않았습니다.",
        )


@router.get("/google/login")
def google_oauth_login(
    next: str | None = None,
    auth_config: AuthConfig = Depends(get_auth_settings),
) -> RedirectResponse:
    """PKCE 및 서명된 state 쿠키를 생성하고 Google OAuth 인가 페이지로 리다이렉트합니다."""
    _require_google_oauth_config(auth_config, require_client_secret=False)

    code_verifier, code_challenge = create_pkce_pair()
    state = secrets.token_urlsafe(32)
    signed_state_cookie = sign_oauth_state_payload(
        state=state,
        code_verifier=code_verifier,
        secret=auth_config.oauth_state_secret.strip(),
        next_path=next,
    )
    authorize_url = build_google_authorize_url(
        auth_config=auth_config,
        state=state,
        code_challenge=code_challenge,
    )

    redirect = RedirectResponse(url=authorize_url, status_code=status.HTTP_302_FOUND)
    redirect.set_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        value=signed_state_cookie,
        max_age=OAUTH_STATE_TTL_SECONDS,
        path="/",
        httponly=True,
        samesite="lax",
        secure=auth_config.session_cookie_secure,
    )
    return redirect


def _clear_oauth_state_cookie(response: Response, secure: bool) -> None:
    """단기 OAuth state 쿠키를 즉시 만료시켜 재사용을 방지합니다."""
    response.delete_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=secure,
    )


@router.get("/google/callback")
async def google_oauth_callback(
    request: Request,
    response: Response,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
    auth_config: AuthConfig = Depends(get_auth_settings),
    oauth_client: GoogleOAuthClient = Depends(get_google_oauth_client),
) -> RedirectResponse:
    """Google OAuth 콜백을 검증하고 화이트리스트 사용자에게 영속 세션 쿠키를 발급합니다."""
    _clear_oauth_state_cookie(response, auth_config.session_cookie_secure)
    _require_google_oauth_config(auth_config, require_client_secret=True)

    if error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Google 로그인이 거부되었습니다: {error}",
        )

    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="필수 OAuth 파라미터(code 또는 state)가 누락되었습니다.",
        )

    signed_cookie = request.cookies.get(OAUTH_STATE_COOKIE_NAME)
    verified_state = verify_oauth_state_with_next(
        cookie_value=signed_cookie,
        expected_state=state,
        secret=auth_config.oauth_state_secret.strip(),
    )
    if not verified_state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth state가 유효하지 않거나 만료되었습니다.",
        )
    code_verifier, next_path = verified_state

    try:
        token_data = await oauth_client.exchange_code(
            code=code,
            code_verifier=code_verifier,
            redirect_uri=auth_config.google_redirect_uri.strip(),
            client_id=auth_config.google_client_id.strip(),
            client_secret=auth_config.google_client_secret.strip(),
        )
        access_token = token_data.get("access_token")
        if not access_token:
            raise GoogleOAuthError("액세스 토큰을 받지 못했습니다.")
        userinfo = await oauth_client.fetch_userinfo(access_token=str(access_token))
    except GoogleOAuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    if userinfo.email_verified is not True:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="이메일 인증이 완료되지 않은 Google 계정입니다.",
        )

    role = auth_config.resolve_role(userinfo.email)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="접근이 허용되지 않은 계정입니다.",
        )

    raw_token, _ = create_auth_session(
        db=db,
        email=userinfo.email,
        name=userinfo.name,
        picture=userinfo.picture,
        ttl_days=auth_config.session_ttl_days,
    )

    redirect = RedirectResponse(url=next_path, status_code=status.HTTP_302_FOUND)
    _clear_oauth_state_cookie(redirect, auth_config.session_cookie_secure)
    redirect.set_cookie(
        key=auth_config.session_cookie_name,
        value=raw_token,
        max_age=auth_config.session_ttl_days * 86400,
        path="/",
        httponly=True,
        samesite="lax",
        secure=auth_config.session_cookie_secure,
    )
    return redirect
