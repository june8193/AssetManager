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
from typing import Literal, TypedDict
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Request
from sqlalchemy.orm import Session

from ..config import AuthConfig, normalize_email
from ..models import (
    OAuthAuthorizationCode,
    OAuthClient,
    OAuthConnection,
    OAuthToken,
    utc_now_naive,
)
from .auth_service import (
    AuthContext,
    b64url_encode,
    hash_token_sha256,
    sign_signed_json_token,
    verify_signed_json_token,
)


DCR_UNUSED_TTL_HOURS = 24
AUTHORIZATION_CODE_TTL_MINUTES = 5
ACCESS_TOKEN_TTL_SECONDS = 3600
REFRESH_TOKEN_TTL_DAYS = 180
CONSENT_CSRF_COOKIE_NAME = "assetmanager_oauth_consent_csrf"
CONSENT_CSRF_TTL_SECONDS = 600
ALLOWED_LOCALHOST_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1"})
ALLOWED_OAUTH_SCOPES: frozenset[str] = frozenset({"mcp"})
PKCE_CHALLENGE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43,128}$")
PKCE_VERIFIER_PATTERN = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
TokenEndpointAuthMethod = Literal["none", "client_secret_post"]
ALLOWED_AUTH_METHODS: frozenset[str] = frozenset({"none", "client_secret_post"})


class OAuthValidationError(Exception):
    """OAuth 2.1 / RFC 7591 요청 검증 실패 시 발생하는 예외입니다."""

    def __init__(self, error: str, description: str) -> None:
        super().__init__(description)
        self.error = error
        self.description = description


class OAuthTokenError(Exception):
    """OAuth 2.1 토큰/폐기 엔드포인트 검증 실패 시 발생하는 예외입니다."""

    def __init__(self, error: str, description: str, status_code: int = 400) -> None:
        super().__init__(description)
        self.error = error
        self.description = description
        self.status_code = status_code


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
        secret_hash = hash_token_sha256(raw_secret)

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


class OAuthClientSummary(TypedDict):
    """시크릿 원문·해시가 제외된 OAuth 클라이언트 조회용 구조체입니다."""

    id: int
    client_id: str
    client_name: str
    redirect_uris: list[str]
    token_endpoint_auth_method: str
    has_client_secret: bool
    created_by_email: str | None
    created_at: datetime.datetime
    last_used_at: datetime.datetime | None


def serialize_oauth_client(client_row: OAuthClient) -> OAuthClientSummary:
    """OAuthClient 레코드를 시크릿 원문·해시가 제외된 조회용 구조체로 변환합니다.

    Args:
        client_row: 변환할 OAuthClient ORM 객체

    Returns:
        시크릿이 제외된 클라이언트 메타데이터 딕셔너리
    """
    return {
        "id": client_row.id,
        "client_id": client_row.client_id,
        "client_name": client_row.client_name,
        "redirect_uris": parse_client_redirect_uris(client_row),
        "token_endpoint_auth_method": client_row.token_endpoint_auth_method,
        "has_client_secret": bool(client_row.client_secret_hash),
        "created_by_email": client_row.created_by_email,
        "created_at": client_row.created_at,
        "last_used_at": client_row.last_used_at,
    }


def list_oauth_clients(
    db: Session,
    *,
    is_dynamic: bool,
) -> list[OAuthClientSummary]:
    """지정한 등록 방식의 OAuth 클라이언트 목록을 시크릿 없이 최신 생성순으로 조회합니다.

    Args:
        db: SQLAlchemy 세션
        is_dynamic: 동적 등록(DCR) 여부 필터

    Returns:
        시크릿이 제외된 클라이언트 메타데이터 목록
    """
    rows = (
        db.query(OAuthClient)
        .filter(OAuthClient.is_dynamic.is_(is_dynamic))
        .order_by(OAuthClient.created_at.desc(), OAuthClient.id.desc())
        .all()
    )
    return [serialize_oauth_client(row) for row in rows]


def delete_oauth_client(
    db: Session,
    *,
    client_id: str,
    is_dynamic: bool,
) -> bool:
    """OAuth 클라이언트와 연관된 인가 코드·연결·토큰을 함께 삭제합니다.

    SQLite의 PRAGMA foreign_keys 설정과 무관하게 고아 레코드가 남지 않도록
    OAuthAuthorizationCode를 명시적으로 삭제한 뒤 클라이언트를 삭제합니다.

    Args:
        db: SQLAlchemy 세션
        client_id: 삭제할 OAuth 클라이언트 식별자
        is_dynamic: 동적 등록(DCR) 여부 필터

    Returns:
        삭제했으면 True, 조건에 맞는 클라이언트가 없으면 False
    """
    cleaned_client_id = (client_id or "").strip()
    if not cleaned_client_id:
        return False

    client_row = (
        db.query(OAuthClient)
        .filter(
            OAuthClient.client_id == cleaned_client_id,
            OAuthClient.is_dynamic.is_(is_dynamic),
        )
        .first()
    )
    if client_row is None:
        return False

    db.query(OAuthAuthorizationCode).filter(
        OAuthAuthorizationCode.client_id == cleaned_client_id,
    ).delete(synchronize_session=False)
    db.delete(client_row)
    db.commit()
    return True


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
        code_hash=hash_token_sha256(raw_code),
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


@dataclass(frozen=True)
class OAuthClientCredentials:
    """토큰 및 폐기 엔드포인트에 전달되는 클라이언트 인증 자격 증명 묶음입니다."""

    client_id: str | None = None
    client_secret: str | None = None


def _verify_token_client_credentials(
    db: Session,
    *,
    credentials: OAuthClientCredentials,
) -> OAuthClient:
    """토큰/폐기 요청의 client_id 및 기밀 클라이언트 client_secret을 검증합니다."""
    cleaned_client_id = (credentials.client_id or "").strip()
    if not cleaned_client_id:
        raise OAuthTokenError("invalid_client", "client_id가 필요합니다.", status_code=401)

    client_row = db.query(OAuthClient).filter(OAuthClient.client_id == cleaned_client_id).first()
    if client_row is None:
        raise OAuthTokenError("invalid_client", "등록되지 않은 client_id입니다.", status_code=401)

    if client_row.token_endpoint_auth_method == "client_secret_post":
        cleaned_secret = (credentials.client_secret or "").strip()
        if (
            not cleaned_secret
            or not client_row.client_secret_hash
            or not hmac.compare_digest(hash_token_sha256(cleaned_secret), client_row.client_secret_hash)
        ):
            raise OAuthTokenError("invalid_client", "client_secret 인증에 실패했습니다.", status_code=401)

    return client_row


def _verify_pkce_s256(code_verifier: str | None, expected_challenge: str) -> bool:
    """PKCE S256 code_verifier가 저장된 code_challenge와 일치하는지 검증합니다."""
    if not code_verifier or not PKCE_VERIFIER_PATTERN.match(code_verifier):
        return False
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    computed_challenge = b64url_encode(digest)
    return hmac.compare_digest(computed_challenge, expected_challenge)


def _issue_oauth_token_pair(
    db: Session,
    *,
    connection: OAuthConnection,
    current_time: datetime.datetime,
) -> dict[str, object]:
    """OAuthConnection에 연결된 1시간 Access Token과 180일 Refresh Token 쌍을 발급합니다."""
    raw_access = secrets.token_urlsafe(32)
    raw_refresh = secrets.token_urlsafe(32)

    access_row = OAuthToken(
        connection_id=connection.id,
        token_type="access",
        token_hash=hash_token_sha256(raw_access),
        created_at=current_time,
        expires_at=current_time + datetime.timedelta(seconds=ACCESS_TOKEN_TTL_SECONDS),
        revoked_at=None,
        rotated_at=None,
    )
    refresh_row = OAuthToken(
        connection_id=connection.id,
        token_type="refresh",
        token_hash=hash_token_sha256(raw_refresh),
        created_at=current_time,
        expires_at=current_time + datetime.timedelta(days=REFRESH_TOKEN_TTL_DAYS),
        revoked_at=None,
        rotated_at=None,
    )
    db.add(access_row)
    db.add(refresh_row)
    return {
        "access_token": raw_access,
        "token_type": "Bearer",
        "expires_in": ACCESS_TOKEN_TTL_SECONDS,
        "refresh_token": raw_refresh,
        "scope": connection.scope or "mcp",
    }


def exchange_authorization_code(
    db: Session,
    *,
    auth_config: AuthConfig,
    credentials: OAuthClientCredentials,
    code: str | None,
    redirect_uri: str | None,
    code_verifier: str | None,
    resource: str | None = None,
    public_base_url: str | None = None,
) -> dict[str, object]:
    """1회용 Authorization Code와 PKCE verifier를 검증하고 Access/Refresh Token을 발급합니다.

    Args:
        db: SQLAlchemy 세션
        auth_config: 현재 AuthConfig 설정
        credentials: OAuth 클라이언트 ID 및 시크릿 묶음
        code: 1회용 인가 코드 원문
        redirect_uri: 인가 요청 시 사용한 리디렉션 URI
        code_verifier: PKCE code_verifier 원문
        resource: RFC 8707 대상 리소스 URI (선택)
        public_base_url: 현재 서버의 공개 베이스 URL (선택)

    Returns:
        RFC 6749 토큰 응답 딕셔너리

    Raises:
        OAuthTokenError: 클라이언트 인증 실패(401) 또는 grant/PKCE 검증 실패(400)
    """
    current_time = utc_now_naive()
    client_row = _verify_token_client_credentials(db, credentials=credentials)

    cleaned_code = (code or "").strip()
    if not cleaned_code:
        raise OAuthTokenError("invalid_grant", "인가 코드(code)가 필요합니다.")

    code_row = (
        db.query(OAuthAuthorizationCode)
        .filter(OAuthAuthorizationCode.code_hash == hash_token_sha256(cleaned_code))
        .first()
    )
    if code_row is None or code_row.client_id != client_row.client_id:
        raise OAuthTokenError("invalid_grant", "유효하지 않은 인가 코드입니다.")

    if code_row.used_at is not None or code_row.expires_at <= current_time:
        raise OAuthTokenError("invalid_grant", "이미 사용되었거나 만료된 인가 코드입니다.")

    cleaned_redirect_uri = (redirect_uri or "").strip()
    if not cleaned_redirect_uri or cleaned_redirect_uri != code_row.redirect_uri:
        raise OAuthTokenError("invalid_grant", "redirect_uri가 인가 요청과 일치하지 않습니다.")

    if not _verify_pkce_s256(code_verifier, code_row.code_challenge):
        raise OAuthTokenError("invalid_grant", "PKCE code_verifier 검증에 실패했습니다.")

    if resource is not None and resource.strip():
        cleaned_resource = resource.strip()
        expected_resource = code_row.resource or (
            f"{public_base_url.rstrip('/')}/mcp" if public_base_url else None
        )
        if expected_resource and cleaned_resource != expected_resource:
            raise OAuthTokenError("invalid_target", "요청한 resource가 일치하지 않습니다.")

    if auth_config.resolve_role(code_row.user_email) is None:
        code_row.used_at = current_time
        db.commit()
        raise OAuthTokenError("invalid_grant", "화이트리스트에 등록되지 않은 사용자입니다.")

    code_row.used_at = current_time
    client_row.last_used_at = current_time

    connection = OAuthConnection(
        client_id=client_row.client_id,
        user_email=code_row.user_email,
        scope=code_row.scope or "mcp",
        created_at=current_time,
        last_used_at=current_time,
        revoked_at=None,
    )
    db.add(connection)
    db.flush()

    token_payload = _issue_oauth_token_pair(db, connection=connection, current_time=current_time)
    db.commit()
    return token_payload


def revoke_oauth_connection(
    db: Session,
    connection: OAuthConnection,
    *,
    current_time: datetime.datetime | None = None,
) -> None:
    """지정된 OAuthConnection과 소속된 모든 활성 토큰을 즉시 폐기합니다."""
    revoked_at = current_time or utc_now_naive()
    if connection.revoked_at is None:
        connection.revoked_at = revoked_at
    active_tokens = (
        db.query(OAuthToken)
        .filter(
            OAuthToken.connection_id == connection.id,
            OAuthToken.revoked_at.is_(None),
        )
        .all()
    )
    for token_row in active_tokens:
        token_row.revoked_at = revoked_at


def revoke_oauth_connections_for_emails(
    db: Session,
    normalized_emails: set[str],
    *,
    current_time: datetime.datetime | None = None,
) -> int:
    """정규화된 이메일 집합에 속한 활성 OAuth 연결과 토큰을 현재 트랜잭션 내에서 폐기 표시합니다.

    트랜잭션 원자성을 호출자(예: auth_service.revoke_credentials_for_emails)가 제어할 수 있도록
    이 함수는 commit()을 수행하지 않습니다.

    Args:
        db: SQLAlchemy 세션
        normalized_emails: 정규화된(소문자·공백 제거) 이메일 집합
        current_time: 폐기 기준 시각 (생략 시 현재 UTC 시각)

    Returns:
        폐기 표시된 활성 OAuthConnection 레코드 수
    """
    if not normalized_emails:
        return 0

    revoked_at = current_time or utc_now_naive()
    active_connections = (
        db.query(OAuthConnection)
        .filter(
            OAuthConnection.user_email.in_(normalized_emails),
            OAuthConnection.revoked_at.is_(None),
        )
        .all()
    )
    for conn in active_connections:
        revoke_oauth_connection(db, conn, current_time=revoked_at)
    return len(active_connections)


def _ensure_whitelisted_connection(
    db: Session,
    *,
    connection: OAuthConnection,
    auth_config: AuthConfig,
    current_time: datetime.datetime,
) -> str | None:
    """연결 소유자의 화이트리스트 역할을 확인하고 미등록 시 연결을 즉시 폐기합니다."""
    role = auth_config.resolve_role(connection.user_email)
    if role is None:
        revoke_oauth_connection(db, connection, current_time=current_time)
        db.commit()
        return None
    return role


def refresh_oauth_token(
    db: Session,
    *,
    auth_config: AuthConfig,
    credentials: OAuthClientCredentials,
    refresh_token: str | None,
) -> dict[str, object]:
    """Refresh Token Rotation·180일 슬라이딩 연장 및 재사용 탐지 시 연결 전체 폐기를 수행합니다.

    Args:
        db: SQLAlchemy 세션
        auth_config: 현재 AuthConfig 설정
        credentials: OAuth 클라이언트 ID 및 시크릿 묶음
        refresh_token: 기존 Refresh Token 원문

    Returns:
        새로 발급된 RFC 6749 토큰 응답 딕셔너리

    Raises:
        OAuthTokenError: 클라이언트 인증 실패(401) 또는 토큰 무효·재사용·만료(400)
    """
    current_time = utc_now_naive()
    client_row = _verify_token_client_credentials(db, credentials=credentials)

    cleaned_refresh = (refresh_token or "").strip()
    if not cleaned_refresh:
        raise OAuthTokenError("invalid_grant", "refresh_token이 필요합니다.")

    token_row = (
        db.query(OAuthToken)
        .filter(
            OAuthToken.token_hash == hash_token_sha256(cleaned_refresh),
            OAuthToken.token_type == "refresh",
        )
        .first()
    )
    if token_row is None:
        raise OAuthTokenError("invalid_grant", "유효하지 않은 refresh_token입니다.")

    connection = token_row.connection
    if connection is None or connection.client_id != client_row.client_id:
        raise OAuthTokenError("invalid_grant", "클라이언트와 일치하지 않는 refresh_token입니다.")

    # 이미 교체(회전)된 이전 Refresh Token 재사용 탐지 -> 탈취 시도로 간주하고 연결 전체 폐기
    if token_row.rotated_at is not None:
        revoke_oauth_connection(db, connection, current_time=current_time)
        db.commit()
        raise OAuthTokenError(
            "invalid_grant",
            "이미 사용된 refresh_token 재사용이 탐지되어 연결이 폐기되었습니다.",
        )

    if connection.revoked_at is not None or token_row.revoked_at is not None:
        raise OAuthTokenError("invalid_grant", "이미 폐기된 refresh_token입니다.")

    if token_row.expires_at <= current_time:
        raise OAuthTokenError("invalid_grant", "만료된 refresh_token입니다.")

    if (
        _ensure_whitelisted_connection(
            db,
            connection=connection,
            auth_config=auth_config,
            current_time=current_time,
        )
        is None
    ):
        raise OAuthTokenError("invalid_grant", "화이트리스트에서 제거된 사용자의 연결입니다.")

    token_row.rotated_at = current_time
    token_row.revoked_at = current_time
    connection.last_used_at = current_time
    client_row.last_used_at = current_time

    token_payload = _issue_oauth_token_pair(db, connection=connection, current_time=current_time)
    db.commit()
    return token_payload


def revoke_oauth_token(
    db: Session,
    *,
    token: str | None,
    credentials: OAuthClientCredentials,
) -> bool:
    """RFC 7009에 따라 전달된 Access/Refresh Token 및 소속 OAuth 연결을 즉시 폐기합니다.

    Args:
        db: SQLAlchemy 세션
        token: 폐기할 Access 또는 Refresh Token 원문
        credentials: OAuth 클라이언트 ID 및 시크릿 묶음

    Returns:
        연결을 찾아 폐기했으면 True, 알 수 없거나 이미 폐기된 토큰이면 False

    Raises:
        OAuthTokenError: 클라이언트 인증 정보가 불일치할 때 401 invalid_client
    """
    cleaned_token = (token or "").strip()
    if not cleaned_token:
        return False

    token_row = (
        db.query(OAuthToken)
        .filter(OAuthToken.token_hash == hash_token_sha256(cleaned_token))
        .first()
    )
    if token_row is None or token_row.connection is None:
        return False

    connection = token_row.connection
    if credentials.client_id is not None and credentials.client_id.strip():
        _verify_token_client_credentials(db, credentials=credentials)
        if credentials.client_id.strip() != connection.client_id:
            raise OAuthTokenError("invalid_client", "토큰 소유 클라이언트와 일치하지 않습니다.", status_code=401)
    elif connection.client and connection.client.token_endpoint_auth_method == "client_secret_post":
        if credentials.client_secret is not None:
            _verify_token_client_credentials(
                db,
                credentials=OAuthClientCredentials(
                    client_id=connection.client_id,
                    client_secret=credentials.client_secret,
                ),
            )

    revoke_oauth_connection(db, connection, current_time=utc_now_naive())
    db.commit()
    return True


def authenticate_oauth_access_token(
    db: Session,
    *,
    access_token: str | None,
    auth_config: AuthConfig,
) -> AuthContext | None:
    """OAuth 2.1 Access Token을 검증하고 실시간 화이트리스트 역할을 상속한 AuthContext를 반환합니다.

    화이트리스트에서 제거된 사용자의 토큰이면 소속 연결을 즉시 폐기하고 None을 반환합니다.

    Args:
        db: SQLAlchemy 세션
        access_token: Authorization Bearer 헤더에서 추출한 Access Token 원문
        auth_config: 현재 AuthConfig 설정

    Returns:
        유효한 토큰이면 AuthContext, 만료·폐기·미등록이면 None
    """
    cleaned_token = (access_token or "").strip()
    if not cleaned_token:
        return None

    token_row = (
        db.query(OAuthToken)
        .filter(
            OAuthToken.token_hash == hash_token_sha256(cleaned_token),
            OAuthToken.token_type == "access",
        )
        .first()
    )
    if token_row is None:
        return None

    current_time = utc_now_naive()
    connection = token_row.connection
    if (
        connection is None
        or connection.revoked_at is not None
        or token_row.revoked_at is not None
        or token_row.expires_at <= current_time
    ):
        return None

    role = _ensure_whitelisted_connection(
        db,
        connection=connection,
        auth_config=auth_config,
        current_time=current_time,
    )
    if role is None:
        return None

    connection.last_used_at = current_time
    if connection.client is not None:
        connection.client.last_used_at = current_time
    db.commit()

    return AuthContext(
        authenticated=True,
        email=connection.user_email,
        name=connection.user_email,
        picture=None,
        role=role,
        auth_method="oauth_bearer",
    )


def _filter_connection_query_by_email(query, user_email: str | None):
    """user_email이 지정된 경우 정규화된 이메일로 OAuthConnection 쿼리를 필터링합니다."""
    if user_email is None:
        return query, True
    normalized = normalize_email(user_email)
    if not normalized:
        return query, False
    return query.filter(OAuthConnection.user_email == normalized), True


def list_oauth_connections(
    db: Session,
    *,
    user_email: str | None = None,
) -> list[dict[str, object]]:
    """사용자 또는 전체 OAuth 연결 목록을 클라이언트 이름과 함께 조회합니다.

    Args:
        db: SQLAlchemy 세션
        user_email: 특정 사용자 이메일로 필터링할 경우 전달 (None이면 전체 조회)

    Returns:
        연결 메타데이터 딕셔너리 목록 (최신 생성순)
    """
    query = db.query(OAuthConnection, OAuthClient.client_name, OAuthClient.is_dynamic).join(
        OAuthClient,
        OAuthConnection.client_id == OAuthClient.client_id,
    )
    query, is_valid = _filter_connection_query_by_email(query, user_email)
    if not is_valid:
        return []

    rows = query.order_by(OAuthConnection.created_at.desc(), OAuthConnection.id.desc()).all()
    return [
        {
            "id": conn.id,
            "client_id": conn.client_id,
            "client_name": client_name,
            "is_dynamic": bool(is_dynamic),
            "user_email": conn.user_email,
            "scope": conn.scope or "mcp",
            "created_at": conn.created_at,
            "last_used_at": conn.last_used_at,
            "revoked_at": conn.revoked_at,
            "is_revoked": conn.revoked_at is not None,
        }
        for conn, client_name, is_dynamic in rows
    ]


def revoke_oauth_connection_by_id(
    db: Session,
    *,
    connection_id: int,
    user_email: str | None = None,
) -> OAuthConnection | None:
    """연결 ID로 OAuthConnection과 소속 활성 토큰을 즉시 폐기합니다.

    Args:
        db: SQLAlchemy 세션
        connection_id: 폐기할 연결 ID
        user_email: 본인 소유 검증이 필요한 경우 사용자 이메일 전달

    Returns:
        폐기된 OAuthConnection 객체, 대상이 없거나 소유자가 다르면 None
    """
    query = db.query(OAuthConnection).filter(OAuthConnection.id == connection_id)
    query, is_valid = _filter_connection_query_by_email(query, user_email)
    if not is_valid:
        return None

    connection = query.first()
    if connection is None:
        return None

    revoke_oauth_connection(db, connection, current_time=utc_now_naive())
    db.commit()
    db.refresh(connection)
    return connection
