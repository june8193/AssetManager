# -*- coding: utf-8 -*-
"""OAuth 2.1 Discovery, 클라이언트 등록 및 토큰 관리 서비스 모듈입니다."""

import datetime
import hashlib
import json
import secrets
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Request
from sqlalchemy.orm import Session

from ..config import AuthConfig
from ..models import OAuthClient, utc_now_naive


DCR_UNUSED_TTL_HOURS = 24
ALLOWED_LOCALHOST_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1"})
TokenEndpointAuthMethod = Literal["none", "client_secret_post"]
ALLOWED_AUTH_METHODS: frozenset[str] = frozenset({"none", "client_secret_post"})


class OAuthValidationError(Exception):
    """OAuth 2.1 / RFC 7591 요청 검증 실패 시 발생하는 예외입니다."""

    def __init__(self, error: str, description: str) -> None:
        super().__init__(description)
        self.error = error
        self.description = description


def hash_oauth_secret(raw_value: str) -> str:
    """OAuth 시크릿 또는 토큰 원문을 SHA-256 16진수 다이제스트로 변환합니다."""
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def _extract_origin(url: str) -> str | None:
    """URL 문자열에서 scheme://netloc 형태의 origin을 추출합니다."""
    cleaned = (url or "").strip()
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return None


def resolve_public_base_url(request: Request, auth_config: AuthConfig) -> str:
    """외부 MCP 클라이언트에 노출할 공개 베이스 URL을 해석합니다.

    우선순위:
    1. AuthConfig.public_base_url (PUBLIC_BASE_URL)
    2. AuthConfig.google_redirect_uri의 origin
    3. 리버스 프록시 헤더(X-Forwarded-Proto, X-Forwarded-Host) 또는 요청 URL origin

    Args:
        request: FastAPI Request 객체
        auth_config: 현재 AuthConfig 설정

    Returns:
        후행 슬래시가 제거된 공개 베이스 URL 문자열
    """
    configured_base = (auth_config.public_base_url or "").strip().rstrip("/")
    if configured_base:
        origin = _extract_origin(configured_base)
        return origin or configured_base

    redirect_origin = _extract_origin(auth_config.google_redirect_uri)
    if redirect_origin:
        return redirect_origin

    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    forwarded_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    scheme = forwarded_proto or request.url.scheme or "http"
    host = forwarded_host or (request.headers.get("host") or "").strip() or request.url.netloc
    return f"{scheme}://{host}".rstrip("/")


def validate_redirect_uri(uri: str) -> str:
    """OAuth 2.1 리디렉션 URI가 https 또는 localhost/127.0.0.1 http인지 검증합니다.

    Args:
        uri: 검증할 리디렉션 URI 문자열

    Returns:
        앞뒤 공백이 제거된 유효한 리디렉션 URI

    Raises:
        OAuthValidationError: 스킴·호스트가 허용되지 않거나 fragment가 포함된 경우
    """
    if not isinstance(uri, str) or not uri.strip():
        raise OAuthValidationError("invalid_redirect_uri", "redirect_uri는 비어 있을 수 없습니다.")

    cleaned = uri.strip()
    parsed = urlsplit(cleaned)
    if parsed.fragment:
        raise OAuthValidationError("invalid_redirect_uri", "redirect_uri에는 fragment(#)를 포함할 수 없습니다.")

    scheme = (parsed.scheme or "").lower()
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise OAuthValidationError("invalid_redirect_uri", "redirect_uri에 유효한 호스트가 필요합니다.")

    if scheme == "https":
        return cleaned
    if scheme == "http" and hostname in ALLOWED_LOCALHOST_HOSTS:
        return cleaned

    raise OAuthValidationError(
        "invalid_redirect_uri",
        "redirect_uri는 https:// 또는 http://localhost, http://127.0.0.1만 허용됩니다.",
    )


def validate_redirect_uris(raw_uris: list[str] | None) -> list[str]:
    """리디렉션 URI 목록 전체를 검증하고 중복을 제거합니다."""
    if not raw_uris or not isinstance(raw_uris, list):
        raise OAuthValidationError("invalid_redirect_uri", "최소 1개 이상의 redirect_uris가 필요합니다.")

    validated: list[str] = []
    seen: set[str] = set()
    for raw_uri in raw_uris:
        cleaned = validate_redirect_uri(raw_uri)
        if cleaned not in seen:
            seen.add(cleaned)
            validated.append(cleaned)
    return validated


def cleanup_expired_dcr_clients(db: Session) -> int:
    """승인된 연결이 없고 24시간 이상 경과한 미사용 DCR 클라이언트를 삭제합니다.

    Args:
        db: SQLAlchemy 세션

    Returns:
        삭제된 DCR 클라이언트 수
    """
    current_time = utc_now_naive()
    cutoff = current_time - datetime.timedelta(hours=DCR_UNUSED_TTL_HOURS)
    expired_clients = (
        db.query(OAuthClient)
        .filter(
            OAuthClient.is_dynamic.is_(True),
            OAuthClient.created_at <= cutoff,
            ~OAuthClient.connections.any(),
        )
        .all()
    )
    if not expired_clients:
        return 0

    for client_row in expired_clients:
        db.delete(client_row)
    db.commit()
    return len(expired_clients)


def create_oauth_client(
    db: Session,
    *,
    client_name: str,
    redirect_uris: list[str],
    is_dynamic: bool,
    token_endpoint_auth_method: TokenEndpointAuthMethod | str = "none",
    created_by_email: str | None = None,
) -> tuple[OAuthClient, str | None]:
    """OAuth 클라이언트를 생성해 DB에 저장하고 (모델, 1회성 시크릿 원문)을 반환합니다.

    Args:
        db: SQLAlchemy 세션
        client_name: 클라이언트 표시 이름
        redirect_uris: 허용된 리디렉션 URI 목록
        is_dynamic: 동적 클라이언트 등록(DCR) 여부
        token_endpoint_auth_method: 토큰 엔드포인트 인증 방식
        created_by_email: 사전 등록한 관리자 이메일 (DCR 시 None)

    Returns:
        (저장된 OAuthClient 객체, 1회성 client_secret 원문 또는 None) 튜플

    Raises:
        OAuthValidationError: 클라이언트 메타데이터 또는 리디렉션 URI가 유효하지 않은 경우
    """
    cleaned_name = (client_name or "").strip()
    if not cleaned_name:
        raise OAuthValidationError("invalid_client_metadata", "client_name은 비어 있을 수 없습니다.")

    auth_method = (token_endpoint_auth_method or "none").strip()
    if auth_method not in ALLOWED_AUTH_METHODS:
        raise OAuthValidationError(
            "invalid_client_metadata",
            "token_endpoint_auth_method는 'none' 또는 'client_secret_post'만 지원합니다.",
        )

    validated_uris = validate_redirect_uris(redirect_uris)
    current_time = utc_now_naive()
    client_id = f"am_{secrets.token_urlsafe(18)}"

    raw_secret: str | None = None
    secret_hash: str | None = None
    if auth_method == "client_secret_post":
        raw_secret = secrets.token_urlsafe(32)
        secret_hash = hash_oauth_secret(raw_secret)

    client_row = OAuthClient(
        client_id=client_id,
        client_secret_hash=secret_hash,
        client_name=cleaned_name[:255],
        redirect_uris_json=json.dumps(validated_uris, ensure_ascii=False),
        is_dynamic=is_dynamic,
        token_endpoint_auth_method=auth_method,
        created_by_email=created_by_email,
        created_at=current_time,
        last_used_at=None,
    )
    db.add(client_row)
    db.commit()
    db.refresh(client_row)
    return client_row, raw_secret


def parse_client_redirect_uris(client_row: OAuthClient) -> list[str]:
    """OAuthClient 레코드의 redirect_uris_json을 문자열 리스트로 파싱합니다."""
    try:
        parsed = json.loads(client_row.redirect_uris_json)
        if isinstance(parsed, list):
            return [str(u) for u in parsed]
    except (json.JSONDecodeError, TypeError):
        pass
    return []
