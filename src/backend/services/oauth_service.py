# -*- coding: utf-8 -*-
"""OAuth 2.1 Discovery, 클라이언트 등록 및 토큰 관리 서비스 모듈입니다."""

from dataclasses import dataclass
import datetime
import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Request
from sqlalchemy.orm import Session

from ..config import AuthConfig
from ..models import OAuthAuthorizationCode, OAuthClient, utc_now_naive
from .auth_service import sign_signed_json_token, verify_signed_json_token


DCR_UNUSED_TTL_HOURS = 24
AUTHORIZATION_CODE_TTL_MINUTES = 5
CONSENT_CSRF_COOKIE_NAME = "assetmanager_oauth_consent_csrf"
CONSENT_CSRF_TTL_SECONDS = 600
ALLOWED_LOCALHOST_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1"})
ALLOWED_OAUTH_SCOPES: frozenset[str] = frozenset({"mcp"})
PKCE_CHALLENGE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43,128}$")
TokenEndpointAuthMethod = Literal["none", "client_secret_post"]
ALLOWED_AUTH_METHODS: frozenset[str] = frozenset({"none", "client_secret_post"})


class OAuthValidationError(Exception):
    """OAuth 2.1 / RFC 7591 요청 검증 실패 시 발생하는 예외입니다."""

    def __init__(self, error: str, description: str) -> None:
        super().__init__(description)
        self.error = error
        self.description = description


class OAuthAuthorizeRedirectError(Exception):
    """client_id와 redirect_uri 검증 후 클라이언트로 에러를 리디렉션해야 할 때 발생하는 예외입니다."""

    def __init__(
        self,
        error: str,
        description: str,
        redirect_uri: str,
        state: str | None = None,
    ) -> None:
        super().__init__(description)
        self.error = error
        self.description = description
        self.redirect_uri = redirect_uri
        self.state = state


@dataclass(frozen=True)
class AuthorizeRequestParams:
    """OAuth 2.1 인가 엔드포인트로 전달되는 원시 요청 파라미터 묶음입니다."""

    client_id: str | None = None
    redirect_uri: str | None = None
    response_type: str | None = None
    code_challenge: str | None = None
    code_challenge_method: str | None = None
    state: str | None = None
    resource: str | None = None
    scope: str | None = None


@dataclass(frozen=True)
class ValidatedAuthorizeParams:
    """검증된 OAuth 2.1 인가 요청 파라미터 집합입니다."""

    client: OAuthClient
    redirect_uri: str
    code_challenge: str
    code_challenge_method: str
    state: str | None
    resource: str | None
    scope: str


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


def build_oauth_redirect_url(redirect_uri: str, params: dict[str, str | None]) -> str:
    """redirect_uri의 기존 쿼리 파라미터를 유지하면서 OAuth 응답 파라미터를 추가합니다."""
    parsed = urlsplit(redirect_uri)
    query_items = parse_qsl(parsed.query, keep_blank_values=True)
    for key, value in params.items():
        if value is not None:
            query_items.append((key, value))
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query_items), ""))


def _normalize_scope(raw_scope: str | None) -> str:
    """요청된 scope 문자열을 검증하고 정규화합니다."""
    if raw_scope is None or not raw_scope.strip():
        return "mcp"
    tokens = [token for token in raw_scope.strip().split() if token]
    if not tokens or any(token not in ALLOWED_OAUTH_SCOPES for token in tokens):
        raise ValueError("지원하지 않는 scope가 포함되어 있습니다.")
    deduped: list[str] = []
    for token in tokens:
        if token not in deduped:
            deduped.append(token)
    return " ".join(deduped)


def validate_authorize_request(
    db: Session,
    *,
    params: AuthorizeRequestParams,
    public_base_url: str,
) -> ValidatedAuthorizeParams:
    """OAuth 2.1 인가 요청 파라미터를 검증합니다.

    client_id 또는 redirect_uri 불일치 시 리디렉션 불가 오류(OAuthValidationError)를 발생시키고,
    그 외 파라미터 오류 시 OAuthAuthorizeRedirectError를 발생시킵니다.

    Args:
        db: SQLAlchemy 세션
        params: 원시 OAuth 인가 요청 파라미터 묶음
        public_base_url: 현재 서버의 공개 베이스 URL

    Returns:
        검증 완료된 ValidatedAuthorizeParams 객체

    Raises:
        OAuthValidationError: client_id 또는 redirect_uri가 유효하지 않은 경우
        OAuthAuthorizeRedirectError: response_type, PKCE, resource, scope가 유효하지 않은 경우
    """
    cleaned_client_id = (params.client_id or "").strip()
    if not cleaned_client_id:
        raise OAuthValidationError("invalid_client", "client_id가 필요합니다.")

    client_row = db.query(OAuthClient).filter(OAuthClient.client_id == cleaned_client_id).first()
    if client_row is None:
        raise OAuthValidationError("invalid_client", "등록되지 않은 client_id입니다.")

    cleaned_redirect_uri = (params.redirect_uri or "").strip()
    registered_uris = parse_client_redirect_uris(client_row)
    if not cleaned_redirect_uri or cleaned_redirect_uri not in registered_uris:
        raise OAuthValidationError(
            "invalid_redirect_uri",
            "redirect_uri가 클라이언트에 등록된 URI와 일치하지 않습니다.",
        )

    cleaned_state = params.state if params.state is not None and params.state != "" else None

    if (params.response_type or "").strip() != "code":
        raise OAuthAuthorizeRedirectError(
            "unsupported_response_type",
            "response_type은 'code'만 지원합니다.",
            cleaned_redirect_uri,
            cleaned_state,
        )

    cleaned_method = (params.code_challenge_method or "").strip()
    if cleaned_method != "S256":
        raise OAuthAuthorizeRedirectError(
            "invalid_request",
            "PKCE code_challenge_method는 'S256'만 지원합니다.",
            cleaned_redirect_uri,
            cleaned_state,
        )

    cleaned_challenge = (params.code_challenge or "").strip()
    if not PKCE_CHALLENGE_PATTERN.match(cleaned_challenge):
        raise OAuthAuthorizeRedirectError(
            "invalid_request",
            "유효한 PKCE code_challenge(S256)가 필요합니다.",
            cleaned_redirect_uri,
            cleaned_state,
        )

    cleaned_resource: str | None = None
    if params.resource is not None and params.resource.strip():
        cleaned_resource = params.resource.strip()
        expected_resource = f"{public_base_url.rstrip('/')}/mcp"
        if cleaned_resource != expected_resource:
            raise OAuthAuthorizeRedirectError(
                "invalid_target",
                "요청한 resource가 현재 서버 리소스와 일치하지 않습니다.",
                cleaned_redirect_uri,
                cleaned_state,
            )

    try:
        normalized_scope = _normalize_scope(params.scope)
    except ValueError as exc:
        raise OAuthAuthorizeRedirectError(
            "invalid_scope",
            str(exc),
            cleaned_redirect_uri,
            cleaned_state,
        ) from exc

    return ValidatedAuthorizeParams(
        client=client_row,
        redirect_uri=cleaned_redirect_uri,
        code_challenge=cleaned_challenge,
        code_challenge_method=cleaned_method,
        state=cleaned_state,
        resource=cleaned_resource,
        scope=normalized_scope,
    )


_EPHEMERAL_CONSENT_SECRET = secrets.token_urlsafe(32)


def _resolve_consent_secret(auth_config: AuthConfig) -> str:
    """동의 화면 CSRF 서명에 사용할 비밀키를 반환합니다."""
    configured = (auth_config.oauth_state_secret or "").strip()
    return configured or _EPHEMERAL_CONSENT_SECRET


def sign_consent_csrf_token(
    *,
    auth_config: AuthConfig,
    validated: ValidatedAuthorizeParams,
    user_email: str,
    now_ts: int | None = None,
) -> str:
    """권한 동의 화면 전용 CSRF 토큰을 HMAC-SHA256으로 서명하여 생성합니다.

    Args:
        auth_config: 현재 AuthConfig 설정
        validated: 검증된 OAuth 인가 요청 파라미터
        user_email: 로그인된 사용자의 정규화 이메일
        now_ts: 현재 Unix 타임스탬프(초). 생략 시 현재 시각 사용

    Returns:
        `<base64url_payload>.<base64url_signature>` 형식의 CSRF 토큰
    """
    payload: dict[str, object] = {
        "u": user_email,
        "c": validated.client.client_id,
        "r": validated.redirect_uri,
        "k": validated.code_challenge,
        "n": secrets.token_urlsafe(16),
    }
    return sign_signed_json_token(
        payload=payload,
        secret=_resolve_consent_secret(auth_config),
        ttl_seconds=CONSENT_CSRF_TTL_SECONDS,
        now_ts=now_ts,
    )


def verify_consent_csrf_token(
    *,
    auth_config: AuthConfig,
    form_token: str | None,
    cookie_token: str | None,
    validated: ValidatedAuthorizeParams,
    user_email: str,
    now_ts: int | None = None,
) -> bool:
    """Double-Submit 쿠키와 HMAC 서명·컨텍스트 바인딩을 통해 CSRF 토큰을 검증합니다.

    Args:
        auth_config: 현재 AuthConfig 설정
        form_token: HTML 폼으로 제출된 csrf_token 값
        cookie_token: HttpOnly 쿠키에서 추출한 csrf_token 값
        validated: 검증된 OAuth 인가 요청 파라미터
        user_email: 로그인된 사용자의 정규화 이메일
        now_ts: 현재 Unix 타임스탬프(초). 생략 시 현재 시각 사용

    Returns:
        유효하고 컨텍스트가 일치하면 True, 아니면 False
    """
    if not form_token or not cookie_token or not hmac.compare_digest(form_token, cookie_token):
        return False

    payload = verify_signed_json_token(
        form_token,
        secret=_resolve_consent_secret(auth_config),
        now_ts=now_ts,
    )
    if payload is None:
        return False

    return (
        hmac.compare_digest(str(payload.get("u", "")), user_email)
        and hmac.compare_digest(str(payload.get("c", "")), validated.client.client_id)
        and hmac.compare_digest(str(payload.get("r", "")), validated.redirect_uri)
        and hmac.compare_digest(str(payload.get("k", "")), validated.code_challenge)
    )


def issue_authorization_code(
    db: Session,
    *,
    validated: ValidatedAuthorizeParams,
    user_email: str,
    now: datetime.datetime | None = None,
) -> str:
    """1회용 OAuth 2.1 Authorization Code(5분 만료)를 발급하고 SHA-256 해시만 DB에 저장합니다.

    Args:
        db: SQLAlchemy 세션
        validated: 검증된 OAuth 인가 요청 파라미터
        user_email: 인가한 사용자의 정규화 이메일
        now: 기준 시각 (테스트 주입용, 생략 시 현재 UTC 시각)

    Returns:
        클라이언트로 반환할 1회용 Authorization Code 원문
    """
    current_time = now or utc_now_naive()
    raw_code = secrets.token_urlsafe(32)
    code_row = OAuthAuthorizationCode(
        code_hash=hash_oauth_secret(raw_code),
        client_id=validated.client.client_id,
        user_email=user_email,
        redirect_uri=validated.redirect_uri,
        code_challenge=validated.code_challenge,
        code_challenge_method=validated.code_challenge_method,
        resource=validated.resource,
        scope=validated.scope,
        created_at=current_time,
        expires_at=current_time + datetime.timedelta(minutes=AUTHORIZATION_CODE_TTL_MINUTES),
        used_at=None,
    )
    db.add(code_row)
    db.commit()
    return raw_code
