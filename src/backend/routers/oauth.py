# -*- coding: utf-8 -*-
"""OAuth 2.1 Discovery 및 동적 클라이언트 등록(DCR) 라우터 모듈입니다."""

import datetime

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import AuthConfig
from ..database import get_db
from ..services.auth_service import get_auth_settings
from ..services.oauth_service import (
    OAuthValidationError,
    cleanup_expired_dcr_clients,
    create_oauth_client,
    parse_client_redirect_uris,
    resolve_public_base_url,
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
