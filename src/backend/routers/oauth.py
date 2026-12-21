# -*- coding: utf-8 -*-
"""OAuth 2.1 Discovery 및 동적 클라이언트 등록(DCR) 라우터 모듈입니다."""

import datetime

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import AuthConfig, normalize_email
from ..database import get_db
from ..schemas.oauth import OAuthConnectionResponse, OAuthConnectionRevokeResponse
from ..services.auth_service import AuthContext, get_auth_settings, resolve_auth_context
from ..services.oauth_consent_view import render_consent_html
from ..services.oauth_service import (
    CONSENT_CSRF_COOKIE_NAME,
    CONSENT_CSRF_TTL_SECONDS,
    AuthorizeRequestParams,
    OAuthAuthorizeRedirectError,
    OAuthClientCredentials,
    OAuthTokenError,
    OAuthValidationError,
    ValidatedAuthorizeParams,
    build_oauth_redirect_url,
    cleanup_expired_dcr_clients,
    create_oauth_client,
    exchange_authorization_code,
    issue_authorization_code,
    list_oauth_connections,
    parse_client_redirect_uris,
    refresh_oauth_token,
    resolve_public_base_url,
    revoke_oauth_connection_by_id,
    revoke_oauth_token,
    sign_consent_csrf_token,
    validate_authorize_request,
    verify_consent_csrf_token,
)
from ..services.rate_limiter import require_oauth_rate_limit


router = APIRouter(tags=["oauth"])


class DynamicClientRegistrationRequest(BaseModel):
    """RFC 7591 동적 클라이언트 등록 요청 스키마입니다."""

    client_name: str = Field(default="MCP Client", max_length=255)
    redirect_uris: list[str] = Field(default_factory=list)
    token_endpoint_auth_method: str = "none"


@router.get("/.well-known/oauth-protected-resource")
def get_oauth_protected_resource_metadata(
    request: Request,
    auth_config: AuthConfig = Depends(get_auth_settings),
) -> dict:
    """RFC 9728 OAuth 2.0 Protected Resource 메타데이터를 반환합니다."""
    base_url = resolve_public_base_url(request=request, auth_config=auth_config)
    return {
        "resource": f"{base_url}/mcp",
        "authorization_servers": [base_url],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["mcp"],
    }


@router.get("/.well-known/oauth-authorization-server")
def get_oauth_authorization_server_metadata(
    request: Request,
    auth_config: AuthConfig = Depends(get_auth_settings),
) -> dict:
    """RFC 8414 OAuth 2.0 Authorization Server 메타데이터를 반환합니다."""
    base_url = resolve_public_base_url(request=request, auth_config=auth_config)
    return {
        "issuer": base_url,
        "authorization_endpoint": f"{base_url}/oauth/authorize",
        "token_endpoint": f"{base_url}/oauth/token",
        "registration_endpoint": f"{base_url}/oauth/register",
        "revocation_endpoint": f"{base_url}/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none", "client_secret_post"],
        "scopes_supported": ["mcp"],
    }


@router.post(
    "/oauth/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_oauth_rate_limit)],
)
def register_dynamic_oauth_client(
    payload: DynamicClientRegistrationRequest,
    db: Session = Depends(get_db),
):
    """RFC 7591 동적 클라이언트 등록(DCR)을 처리하고 만료된 미사용 DCR 클라이언트를 정리합니다."""
    cleanup_expired_dcr_clients(db)

    try:
        client_row, raw_secret = create_oauth_client(
            db,
            client_name=payload.client_name,
            redirect_uris=payload.redirect_uris,
            is_dynamic=True,
            token_endpoint_auth_method=payload.token_endpoint_auth_method,
        )
    except OAuthValidationError as exc:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": exc.error, "error_description": exc.description},
        )

    issued_ts = int(client_row.created_at.replace(tzinfo=datetime.timezone.utc).timestamp())
    response_body: dict = {
        "client_id": client_row.client_id,
        "client_name": client_row.client_name,
        "redirect_uris": parse_client_redirect_uris(client_row),
        "token_endpoint_auth_method": client_row.token_endpoint_auth_method,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "scope": "mcp",
        "client_id_issued_at": issued_ts,
    }
    if raw_secret is not None:
        response_body["client_secret"] = raw_secret
        response_body["client_secret_expires_at"] = 0

    return response_body


def _validate_authorize_or_error_response(
    *,
    db: Session,
    request: Request,
    auth_config: AuthConfig,
    params: AuthorizeRequestParams,
) -> tuple[ValidatedAuthorizeParams | None, JSONResponse | RedirectResponse | None]:
    """인가 요청 파라미터를 검증하고 오류 시 400 JSON 또는 302 에러 리디렉션 응답을 반환합니다."""
    public_base_url = resolve_public_base_url(request=request, auth_config=auth_config)
    try:
        validated = validate_authorize_request(
            db,
            params=params,
            public_base_url=public_base_url,
        )
        return validated, None
    except OAuthValidationError as exc:
        return None, JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": exc.error, "error_description": exc.description},
        )
    except OAuthAuthorizeRedirectError as exc:
        error_url = build_oauth_redirect_url(
            exc.redirect_uri,
            {
                "error": exc.error,
                "error_description": exc.description,
                "state": exc.state,
            },
        )
        return None, RedirectResponse(url=error_url, status_code=status.HTTP_302_FOUND)


def _require_oauth_consent_email(auth_ctx: AuthContext) -> str:
    """화이트리스트 사용자(admin/viewer) 여부를 검증하고 정규화 이메일을 반환합니다."""
    if auth_ctx.role not in ("admin", "viewer") or not auth_ctx.email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="화이트리스트에 등록된 사용자만 OAuth 권한을 승인할 수 있습니다.",
        )
    return normalize_email(auth_ctx.email)


def _clear_consent_csrf_cookie(response: RedirectResponse, secure: bool) -> None:
    """권한 동의 화면 전용 CSRF 쿠키를 삭제합니다."""
    response.delete_cookie(
        key=CONSENT_CSRF_COOKIE_NAME,
        path="/oauth/authorize",
        httponly=True,
        samesite="lax",
        secure=secure,
    )


def _get_query_authorize_params(
    client_id: str | None = None,
    redirect_uri: str | None = None,
    response_type: str | None = None,
    code_challenge: str | None = None,
    code_challenge_method: str | None = None,
    state: str | None = None,
    resource: str | None = None,
    scope: str | None = None,
) -> AuthorizeRequestParams:
    """GET 쿼리 파라미터에서 AuthorizeRequestParams를 조립하는 FastAPI 의존성입니다."""
    return AuthorizeRequestParams(
        client_id=client_id,
        redirect_uri=redirect_uri,
        response_type=response_type,
        code_challenge=code_challenge,
        code_challenge_method=code_challenge_method,
        state=state,
        resource=resource,
        scope=scope,
    )


def _get_form_authorize_params(
    client_id: str = Form(...),
    redirect_uri: str = Form(...),
    response_type: str = Form(...),
    code_challenge: str = Form(...),
    code_challenge_method: str = Form(...),
    state: str | None = Form(default=None),
    resource: str | None = Form(default=None),
    scope: str | None = Form(default=None),
) -> AuthorizeRequestParams:
    """POST 폼 데이터에서 AuthorizeRequestParams를 조립하는 FastAPI 의존성입니다."""
    return AuthorizeRequestParams(
        client_id=client_id,
        redirect_uri=redirect_uri,
        response_type=response_type,
        code_challenge=code_challenge,
        code_challenge_method=code_challenge_method,
        state=state,
        resource=resource,
        scope=scope,
    )


@router.get(
    "/oauth/authorize",
    dependencies=[Depends(require_oauth_rate_limit)],
)
def get_oauth_authorize(
    request: Request,
    auth_params: AuthorizeRequestParams = Depends(_get_query_authorize_params),
    db: Session = Depends(get_db),
    auth_config: AuthConfig = Depends(get_auth_settings),
):
    """OAuth 2.1 인가 요청을 검증하고 미로그인 시 Google 로그인으로, 로그인 시 권한 동의 화면으로 안내합니다."""
    validated, error_response = _validate_authorize_or_error_response(
        db=db,
        request=request,
        auth_config=auth_config,
        params=auth_params,
    )
    if error_response is not None or validated is None:
        return error_response

    auth_ctx = resolve_auth_context(request=request, db=db, auth_config=auth_config)
    if not auth_ctx.authenticated or auth_ctx.role == "mcp":
        next_target = request.url.path
        if request.url.query:
            next_target = f"{next_target}?{request.url.query}"
        login_url = f"/api/auth/google/login?{urlencode({'next': next_target})}"
        return RedirectResponse(url=login_url, status_code=status.HTTP_302_FOUND)

    user_email = _require_oauth_consent_email(auth_ctx)
    csrf_token = sign_consent_csrf_token(
        auth_config=auth_config,
        validated=validated,
        user_email=user_email,
    )
    html_body = render_consent_html(
        validated=validated,
        user_email=user_email,
        user_role=auth_ctx.role,
        csrf_token=csrf_token,
    )
    response = HTMLResponse(content=html_body, status_code=status.HTTP_200_OK)
    response.set_cookie(
        key=CONSENT_CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=CONSENT_CSRF_TTL_SECONDS,
        path="/oauth/authorize",
        httponly=True,
        samesite="lax",
        secure=auth_config.session_cookie_secure,
    )
    return response


@router.post(
    "/oauth/authorize",
    dependencies=[Depends(require_oauth_rate_limit)],
)
def post_oauth_authorize(
    request: Request,
    auth_params: AuthorizeRequestParams = Depends(_get_form_authorize_params),
    csrf_token: str = Form(...),
    decision: str = Form(...),
    db: Session = Depends(get_db),
    auth_config: AuthConfig = Depends(get_auth_settings),
):
    """권한 동의 화면의 승인/거절 제출을 처리하고 1회용 Authorization Code를 발급합니다."""
    validated, error_response = _validate_authorize_or_error_response(
        db=db,
        request=request,
        auth_config=auth_config,
        params=auth_params,
    )
    if error_response is not None or validated is None:
        return error_response

    auth_ctx = resolve_auth_context(request=request, db=db, auth_config=auth_config)
    if not auth_ctx.authenticated or auth_ctx.role == "mcp":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인이 필요합니다.",
        )

    user_email = _require_oauth_consent_email(auth_ctx)
    csrf_cookie = request.cookies.get(CONSENT_CSRF_COOKIE_NAME)
    if not verify_consent_csrf_token(
        auth_config=auth_config,
        form_token=csrf_token,
        cookie_token=csrf_cookie,
        validated=validated,
        user_email=user_email,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF 검증에 실패했습니다. 동의 화면을 새로고침한 뒤 다시 시도해주세요.",
        )

    if decision.strip().lower() != "approve":
        target_url = build_oauth_redirect_url(
            validated.redirect_uri,
            {
                "error": "access_denied",
                "error_description": "사용자가 권한 요청을 거절했습니다.",
                "state": validated.state,
            },
        )
    else:
        raw_code = issue_authorization_code(
            db,
            validated=validated,
            user_email=user_email,
        )
        target_url = build_oauth_redirect_url(
            validated.redirect_uri,
            {
                "code": raw_code,
                "state": validated.state,
            },
        )

    redirect_resp = RedirectResponse(url=target_url, status_code=status.HTTP_302_FOUND)
    _clear_consent_csrf_cookie(redirect_resp, auth_config.session_cookie_secure)
    return redirect_resp


def _token_json_response(content: dict, status_code: int = status.HTTP_200_OK) -> JSONResponse:
    """RFC 6749 캐시 방지 헤더를 포함한 토큰 엔드포인트 JSON 응답을 생성합니다."""
    return JSONResponse(
        status_code=status_code,
        content=content,
        headers={
            "Cache-Control": "no-store",
            "Pragma": "no-cache",
        },
    )


@router.post(
    "/oauth/token",
    dependencies=[Depends(require_oauth_rate_limit)],
)
def post_oauth_token(
    request: Request,
    grant_type: str = Form(...),
    code: str | None = Form(default=None),
    redirect_uri: str | None = Form(default=None),
    client_id: str | None = Form(default=None),
    client_secret: str | None = Form(default=None),
    code_verifier: str | None = Form(default=None),
    refresh_token: str | None = Form(default=None),
    resource: str | None = Form(default=None),
    db: Session = Depends(get_db),
    auth_config: AuthConfig = Depends(get_auth_settings),
):
    """OAuth 2.1 토큰 발급(authorization_code) 및 갱신(refresh_token) 요청을 처리합니다."""
    cleaned_grant = grant_type.strip()
    public_base_url = resolve_public_base_url(request=request, auth_config=auth_config)
    credentials = OAuthClientCredentials(client_id=client_id, client_secret=client_secret)
    try:
        if cleaned_grant == "authorization_code":
            token_payload = exchange_authorization_code(
                db,
                auth_config=auth_config,
                credentials=credentials,
                code=code,
                redirect_uri=redirect_uri,
                code_verifier=code_verifier,
                resource=resource,
                public_base_url=public_base_url,
            )
            return _token_json_response(token_payload, status_code=status.HTTP_200_OK)

        if cleaned_grant == "refresh_token":
            token_payload = refresh_oauth_token(
                db,
                auth_config=auth_config,
                credentials=credentials,
                refresh_token=refresh_token,
            )
            return _token_json_response(token_payload, status_code=status.HTTP_200_OK)

        return _token_json_response(
            {
                "error": "unsupported_grant_type",
                "error_description": "grant_type은 'authorization_code' 또는 'refresh_token'만 지원합니다.",
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except OAuthTokenError as exc:
        return _token_json_response(
            {"error": exc.error, "error_description": exc.description},
            status_code=exc.status_code,
        )


@router.post(
    "/oauth/revoke",
    dependencies=[Depends(require_oauth_rate_limit)],
)
def post_oauth_revoke(
    token: str = Form(...),
    token_type_hint: str | None = Form(default=None),
    client_id: str | None = Form(default=None),
    client_secret: str | None = Form(default=None),
    db: Session = Depends(get_db),
):
    """RFC 7009 OAuth 2.0 토큰 폐기 요청을 처리해 토큰과 연결을 즉시 폐기합니다."""
    _ = token_type_hint
    try:
        revoke_oauth_token(
            db,
            token=token,
            credentials=OAuthClientCredentials(client_id=client_id, client_secret=client_secret),
        )
        return _token_json_response({}, status_code=status.HTTP_200_OK)
    except OAuthTokenError as exc:
        return _token_json_response(
            {"error": exc.error, "error_description": exc.description},
            status_code=exc.status_code,
        )


def _require_authenticated_user_email(request: Request) -> str:
    """현재 로그인한 사용자의 정규화 이메일을 반환합니다."""
    auth_ctx: AuthContext | None = getattr(request.state, "auth", None)
    if auth_ctx is None or not auth_ctx.authenticated or not auth_ctx.email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="로그인이 필요합니다.",
        )
    return normalize_email(auth_ctx.email)


@router.get("/api/oauth/connections", response_model=list[OAuthConnectionResponse])
def list_my_oauth_connections(
    request: Request,
    db: Session = Depends(get_db),
) -> list[OAuthConnectionResponse]:
    """현재 로그인한 사용자의 OAuth 연결 목록을 조회합니다."""
    user_email = _require_authenticated_user_email(request)
    rows = list_oauth_connections(db, user_email=user_email)
    return [OAuthConnectionResponse(**row) for row in rows]


@router.delete(
    "/api/oauth/connections/{connection_id}",
    response_model=OAuthConnectionRevokeResponse,
)
def revoke_my_oauth_connection(
    connection_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> OAuthConnectionRevokeResponse:
    """현재 로그인한 사용자 본인의 OAuth 연결을 즉시 해제합니다."""
    user_email = _require_authenticated_user_email(request)
    connection = revoke_oauth_connection_by_id(
        db,
        connection_id=connection_id,
        user_email=user_email,
    )
    if connection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="OAuth 연결을 찾을 수 없습니다.",
        )
    return OAuthConnectionRevokeResponse(status="revoked", id=connection.id)
