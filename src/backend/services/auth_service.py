# -*- coding: utf-8 -*-
"""사용자 인증 세션 및 Fail-Closed 접근 제어 서비스 모듈입니다."""

from dataclasses import dataclass
import base64
import datetime
import hashlib
import hmac
import json
import secrets
import time
from typing import Callable, Literal
from urllib.parse import urlencode, urlsplit
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..config import AppEnv, AuthConfig, _normalize_email_list, get_settings, normalize_email, resolve_app_env
from ..database import get_db
from ..models import AuthSession, utc_now_naive


PUBLIC_API_PATHS: frozenset[str] = frozenset({
    "/api/auth/me",
    "/api/auth/logout",
    "/api/auth/google/login",
    "/api/auth/google/callback",
    "/api/auth/dev/role",
    "/api/health",
})

DEV_ROLE_COOKIE_NAME = "assetmanager_dev_role"
DEV_ROLE_HEADER_NAME = "X-Dev-Role"

VIEWER_ALLOWED_POST_PATHS: frozenset[str] = frozenset({
    "/api/simulation/run",
    "/api/simulation/run-recurring",
    "/api/simulation/run-dynamic",
    "/api/client-logs",
})

SYSTEM_API_PREFIXES: tuple[str, ...] = (
    "/api/system",
    "/api/v1/system",
)

ADMIN_ONLY_API_PREFIXES: tuple[str, ...] = (
    "/api/admin",
)

OAUTH_STATE_COOKIE_NAME = "assetmanager_oauth_state"
OAUTH_STATE_TTL_SECONDS = 600
GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"


AuthRole = Literal["admin", "viewer", "mcp"]
AuthMethod = Literal["session", "dev_bypass", "mcp_api_key", "oauth_bearer"]


@dataclass(frozen=True)
class AuthContext:
    """현재 요청의 인증 컨텍스트를 표현하는 불변 데이터 클래스입니다."""

    authenticated: bool
    email: str | None = None
    name: str | None = None
    picture: str | None = None
    role: AuthRole | None = None
    auth_method: AuthMethod | None = None
    session_id: int | None = None


def hash_token_sha256(raw_value: str) -> str:
    """원문 토큰 또는 시크릿 문자열을 SHA-256 16진수 다이제스트로 변환합니다.

    Args:
        raw_value: 해시할 원문 문자열

    Returns:
        64자리 SHA-256 해시 문자열
    """
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def create_auth_session(
    db: Session,
    email: str,
    name: str | None,
    picture: str | None,
    ttl_days: int = 180,
    now: datetime.datetime | None = None,
) -> tuple[str, AuthSession]:
    """새로운 DB 인증 세션을 생성하고 원문 토큰과 모델 인스턴스를 반환합니다.

    Args:
        db: SQLAlchemy 세션
        email: 사용자 이메일
        name: 사용자 표시 이름
        picture: 사용자 프로필 이미지 URL
        ttl_days: 세션 유효 기간(일)
        now: 기준 시각 (테스트 주입용, 생략 시 현재 UTC 시각)

    Returns:
        (원문 세션 토큰, 저장된 AuthSession 객체) 튜플
    """
    current_time = now or utc_now_naive()
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token_sha256(raw_token)
    normalized_email = normalize_email(email)
    expires_at = current_time + datetime.timedelta(days=max(1, int(ttl_days)))

    session_row = AuthSession(
        token_hash=token_hash,
        email=normalized_email,
        name=name,
        picture=picture,
        created_at=current_time,
        expires_at=expires_at,
        revoked_at=None,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return raw_token, session_row


def _find_session_by_token(
    db: Session,
    raw_token: str | None,
) -> AuthSession | None:
    """원문 세션 토큰을 검증·해시하여 일치하는 AuthSession 레코드를 조회합니다."""
    if not raw_token or not isinstance(raw_token, str):
        return None
    token_hash = hash_token_sha256(raw_token)
    return db.query(AuthSession).filter(AuthSession.token_hash == token_hash).first()


def authenticate_session_token(
    db: Session,
    raw_token: str | None,
    auth_config: AuthConfig,
    now: datetime.datetime | None = None,
) -> AuthContext | None:
    """원문 세션 토큰을 검증하고 현재 화이트리스트에서 역할을 동적 판정합니다.

    화이트리스트에서 제거된 이메일의 세션은 즉시 DB에서 폐기(revoked_at 기록)하고 거부합니다.

    Args:
        db: SQLAlchemy 세션
        raw_token: 쿠키에서 추출한 원문 세션 토큰
        auth_config: 현재 AuthConfig 설정
        now: 기준 시각 (테스트 주입용)

    Returns:
        유효한 세션이면 AuthContext, 그 외 None
    """
    session_row = _find_session_by_token(db, raw_token)
    if session_row is None:
        return None

    current_time = now or utc_now_naive()
    if session_row.revoked_at is not None or session_row.expires_at <= current_time:
        return None

    role = auth_config.resolve_role(session_row.email)
    if role is None:
        session_row.revoked_at = current_time
        db.commit()
        return None

    return AuthContext(
        authenticated=True,
        email=session_row.email,
        name=session_row.name,
        picture=session_row.picture,
        role=role,
        auth_method="session",
        session_id=session_row.id,
    )


def revoke_session_by_token(
    db: Session,
    raw_token: str | None,
    now: datetime.datetime | None = None,
) -> bool:
    """원문 세션 토큰에 해당하는 활성 세션을 DB에서 즉시 폐기합니다.

    Args:
        db: SQLAlchemy 세션
        raw_token: 폐기할 원문 세션 토큰
        now: 폐기 기준 시각 (테스트 주입용)

    Returns:
        폐기할 세션을 찾아 업데이트했으면 True, 아니면 False
    """
    session_row = _find_session_by_token(db, raw_token)
    if session_row is None or session_row.revoked_at is not None:
        return False

    session_row.revoked_at = now or utc_now_naive()
    db.commit()
    return True


@dataclass(frozen=True)
class RevocationSummary:
    """이메일 기준 연쇄 자격 폐기 결과를 담는 불변 데이터 클래스입니다."""

    sessions: int = 0
    oauth_connections: int = 0


def revoke_credentials_for_emails(
    db: Session,
    emails: set[str] | list[str],
    now: datetime.datetime | None = None,
) -> RevocationSummary:
    """지정된 이메일 목록의 활성 웹 세션과 OAuth 연결·토큰을 단일 트랜잭션으로 폐기합니다.

    중간 오류가 발생하면 전체 트랜잭션을 롤백해 부분 폐기로 인한 상태 불일치를 방지합니다.

    Args:
        db: SQLAlchemy 세션
        emails: 자격을 폐기할 이메일 목록
        now: 폐기 기준 시각 (테스트 주입용)

    Returns:
        폐기된 웹 세션 수와 OAuth 연결 수를 담은 RevocationSummary
    """
    normalized = set(_normalize_email_list(list(emails)))
    if not normalized:
        return RevocationSummary()

    from . import oauth_service

    current_time = now or utc_now_naive()
    try:
        active_sessions = (
            db.query(AuthSession)
            .filter(
                AuthSession.email.in_(normalized),
                AuthSession.revoked_at.is_(None),
            )
            .all()
        )
        for row in active_sessions:
            row.revoked_at = current_time

        revoked_oauth_count = oauth_service.revoke_oauth_connections_for_emails(
            db,
            normalized,
            current_time=current_time,
        )

        if active_sessions or revoked_oauth_count:
            db.commit()
        return RevocationSummary(
            sessions=len(active_sessions),
            oauth_connections=revoked_oauth_count,
        )
    except Exception:
        db.rollback()
        raise


def get_auth_settings() -> AuthConfig:
    """현재 설정에서 AuthConfig 인스턴스를 반환하는 FastAPI 의존성입니다."""
    return get_settings().auth


def is_dev_role_switcher_enabled(
    auth_config: AuthConfig,
    app_env: AppEnv | None = None,
) -> bool:
    """개발/E2E 환경에서 Admin/Viewer 역할 전환기 활성화 여부를 반환합니다."""
    current_env = app_env or resolve_app_env()
    return current_env in ("development", "e2e") and bool(auth_config.dev_auth_bypass)


def _resolve_dev_bypass_role(request: Request) -> Literal["admin", "viewer"]:
    """개발/E2E 우회 요청의 헤더 또는 쿠키에서 전환된 역할을 해석합니다."""
    header_role = (request.headers.get(DEV_ROLE_HEADER_NAME) or "").strip().lower()
    cookie_role = (request.cookies.get(DEV_ROLE_COOKIE_NAME) or "").strip().lower()
    candidate = header_role or cookie_role
    return "viewer" if candidate == "viewer" else "admin"


def _extract_bearer_token(authorization_header: str | None) -> str | None:
    """Authorization 헤더에서 Bearer 토큰 문자열을 추출합니다."""
    if not authorization_header:
        return None
    scheme, _, token = authorization_header.strip().partition(" ")
    if scheme.lower() != "bearer":
        return None
    cleaned = token.strip()
    return cleaned or None


def _authenticate_mcp_api_key(
    provided_key: str | None,
    auth_config: AuthConfig,
) -> AuthContext | None:
    """/mcp Authorization Bearer 정적 키를 상수 시간 비교로 검증하여 MCP 인증 컨텍스트를 반환합니다."""
    expected_key = (auth_config.mcp_api_key or "").strip()
    candidate = (provided_key or "").strip()
    if not expected_key or not candidate:
        return None
    if not hmac.compare_digest(candidate, expected_key):
        return None
    return AuthContext(
        authenticated=True,
        email=None,
        name="MCP API Client",
        picture=None,
        role="mcp",
        auth_method="mcp_api_key",
    )


def authenticate_bearer_token(
    authorization_header: str | None,
    *,
    auth_config: AuthConfig,
    session_factory: Callable[[], Session],
) -> AuthContext | None:
    """Authorization Bearer 헤더를 정적 MCP API 키 또는 OAuth 2.1 액세스 토큰으로 통합 검증합니다.

    정적 mcp_api_key를 우선 상수 시간 비교로 검증하며, 불일치 시에만 DB 세션을 열어
    OAuth 2.1 Access Token을 검증하고 세션을 안전하게 닫습니다.

    Args:
        authorization_header: HTTP Authorization 헤더 원문
        auth_config: 현재 AuthConfig 설정
        session_factory: OAuth 토큰 조회용 SQLAlchemy 세션 팩토리

    Returns:
        유효한 인증 수단이면 AuthContext, 누락·형식 오류·만료·폐기 시 None
    """
    bearer_token = _extract_bearer_token(authorization_header)
    if bearer_token is None:
        return None

    api_key_ctx = _authenticate_mcp_api_key(
        provided_key=bearer_token,
        auth_config=auth_config,
    )
    if api_key_ctx is not None:
        return api_key_ctx

    from . import oauth_service

    db = session_factory()
    try:
        return oauth_service.authenticate_oauth_access_token(
            db,
            access_token=bearer_token,
            auth_config=auth_config,
        )
    finally:
        db.close()


def resolve_auth_context(
    request: Request,
    db: Session,
    auth_config: AuthConfig,
) -> AuthContext:
    """HTTP 요청의 API Key, 세션 쿠키 및 실행 환경에 따라 AuthContext를 해석합니다.

    운영 환경(APP_ENV=production)에서는 어떠한 우회도 허용하지 않으며,
    필수 설정이 누락된 경우 미인증 상태를 반환합니다.

    Args:
        request: FastAPI Request 객체
        db: SQLAlchemy 세션
        auth_config: 현재 AuthConfig 설정

    Returns:
        해석된 AuthContext 객체
    """
    app_env = resolve_app_env()

    # 운영 환경에서 필수 설정이 누락된 경우 Fail-Closed로 미인증 처리
    if app_env == "production" and not auth_config.is_production_configured():
        return AuthContext(authenticated=False)

    # 1. 세션 쿠키 기반 인증 시도 (REST /api/*는 세션 쿠키 전용)
    raw_token = request.cookies.get(auth_config.session_cookie_name)
    if raw_token:
        session_ctx = authenticate_session_token(db=db, raw_token=raw_token, auth_config=auth_config)
        if session_ctx is not None:
            return session_ctx

    # 2. 개발/E2E/pytest 환경 우회 경계 (운영 환경에서는 절대 우회 불가)
    if app_env == "pytest":
        return AuthContext(
            authenticated=True,
            email="dev@local.test",
            name="Test Admin",
            role="admin",
            auth_method="dev_bypass",
        )

    if is_dev_role_switcher_enabled(auth_config, app_env=app_env):
        dev_role = _resolve_dev_bypass_role(request)
        return AuthContext(
            authenticated=True,
            email="dev@local.test",
            name="Developer (Viewer)" if dev_role == "viewer" else "Developer",
            role=dev_role,
            auth_method="dev_bypass",
        )

    return AuthContext(authenticated=False)


def _matches_path_prefix(path: str, prefixes: tuple[str, ...]) -> bool:
    """요청 경로가 주어진 접두사 목록 중 하나와 일치하거나 하위 경로인지 판별합니다."""
    return any(path == prefix or path.startswith(f"{prefix}/") for prefix in prefixes)


def is_system_api_path(path: str) -> bool:
    """요청 경로가 시스템 관리(/api/system/* 또는 /api/v1/system/*) 엔드포인트인지 판별합니다."""
    return _matches_path_prefix(path, SYSTEM_API_PREFIXES)


def enforce_rbac(method: str, path: str, auth_ctx: AuthContext) -> None:
    """인증된 사용자의 역할(admin/viewer)에 따라 API 접근 권한을 강제합니다.

    Args:
        method: HTTP 요청 메서드
        path: 요청 URL 경로
        auth_ctx: 해석된 인증 컨텍스트

    Raises:
        HTTPException: 권한이 없는 요청 시 403 Forbidden
    """
    if auth_ctx.role == "admin":
        return

    if _matches_path_prefix(path, ADMIN_ONLY_API_PREFIXES):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="관리자(Admin) 권한이 필요한 엔드포인트입니다.",
        )

    if auth_ctx.role == "viewer":
        if is_system_api_path(path):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="뷰어(Viewer) 권한으로는 시스템 API에 접근할 수 없습니다.",
            )
        upper_method = method.upper()
        if upper_method in ("GET", "HEAD", "OPTIONS"):
            return
        if upper_method == "POST" and path in VIEWER_ALLOWED_POST_PATHS:
            return
        if upper_method == "DELETE" and path.startswith("/api/oauth/connections/"):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="뷰어(Viewer) 권한으로는 읽기 및 시뮬레이션 계산 외 작업을 수행할 수 없습니다.",
        )

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="유효한 역할 권한이 없습니다.",
    )


def require_api_auth(
    request: Request,
    db: Session = Depends(get_db),
    auth_config: AuthConfig = Depends(get_auth_settings),
) -> AuthContext | None:
    """모든 /api/* 보호 엔드포인트에 대한 글로벌 Fail-Closed 인증 가드 의존성입니다.

    Args:
        request: FastAPI Request 객체
        db: SQLAlchemy 세션
        auth_config: 현재 AuthConfig 설정

    Returns:
        인증된 경우 AuthContext, 공개 경로 또는 비-API 경로는 None

    Raises:
        HTTPException: 운영 설정 누락 시 503, 미인증 요청 시 401, 권한 부족 시 403
    """
    path = request.url.path
    if not path.startswith("/api/"):
        return None

    if path in PUBLIC_API_PATHS:
        return None

    app_env = resolve_app_env()
    if app_env == "production" and not auth_config.is_production_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="인증 및 화이트리스트 설정이 완료되지 않아 서비스가 차단되었습니다.",
        )

    auth_ctx = resolve_auth_context(request=request, db=db, auth_config=auth_config)
    if not auth_ctx.authenticated:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="인증이 필요합니다.",
        )

    enforce_rbac(method=request.method, path=path, auth_ctx=auth_ctx)

    request.state.auth = auth_ctx
    return auth_ctx


def b64url_encode(data: bytes) -> str:
    """패딩 없는 Base64URL 문자열로 인코딩합니다."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(encoded: str) -> bytes:
    """패딩 없는 Base64URL 문자열을 디코딩합니다."""
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def create_pkce_pair() -> tuple[str, str]:
    """PKCE S256 code_verifier와 code_challenge 쌍을 생성합니다.

    Returns:
        (code_verifier, code_challenge) 튜플
    """
    code_verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = b64url_encode(digest)
    return code_verifier, code_challenge


def sanitize_next_path(next_path: str | None) -> str:
    """Google 로그인 완료 후 복귀할 내부 상대 경로를 검증하고 안전하지 않으면 '/'를 반환합니다.

    오픈 리디렉션 방지를 위해 '/' 또는 '/oauth/authorize?...' 형태만 허용하며,
    외부 URL, 프로토콜 상대 URL('//...'), 백슬래시, 제어문자를 차단합니다.

    Args:
        next_path: 쿼리 파라미터 또는 쿠키에서 전달된 복귀 경로 문자열

    Returns:
        검증된 안전한 내부 상대 경로 (안전하지 않으면 '/')
    """
    if not isinstance(next_path, str):
        return "/"
    cleaned = next_path.strip()
    if not cleaned or any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        return "/"
    if "\\" in cleaned or not cleaned.startswith("/") or cleaned.startswith("//"):
        return "/"

    parsed = urlsplit(cleaned)
    if parsed.scheme or parsed.netloc:
        return "/"

    if cleaned == "/" or parsed.path == "/oauth/authorize":
        return cleaned
    return "/"


def sign_signed_json_token(
    payload: dict[str, object],
    secret: str,
    ttl_seconds: int,
    now_ts: int | None = None,
) -> str:
    """만료 시각(exp)을 포함한 JSON 페이로드를 HMAC-SHA256으로 서명한 토큰을 생성합니다.

    Args:
        payload: 서명할 JSON 직렬화 가능 딕셔너리
        secret: 서명용 HMAC 비밀키
        ttl_seconds: 토큰 유효 시간(초)
        now_ts: 현재 Unix 타임스탬프(초). 생략 시 현재 시각 사용

    Returns:
        `<base64url_payload>.<base64url_signature>` 형식 문자열
    """
    issued_at = int(time.time()) if now_ts is None else int(now_ts)
    token_payload = {**payload, "exp": issued_at + ttl_seconds}
    payload_b64 = b64url_encode(json.dumps(token_payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{b64url_encode(sig)}"


def verify_signed_json_token(
    token: str | None,
    secret: str,
    now_ts: int | None = None,
) -> dict[str, object] | None:
    """HMAC-SHA256으로 서명된 JSON 토큰의 서명과 만료 시각(exp)을 검증해 페이로드를 반환합니다.

    Args:
        token: 검증할 서명 토큰 문자열
        secret: 서명 검증용 HMAC 비밀키
        now_ts: 현재 Unix 타임스탬프(초). 생략 시 현재 시각 사용

    Returns:
        유효한 토큰이면 페이로드 딕셔너리, 실패 시 None
    """
    if not token or not secret or "." not in token:
        return None
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(
            secret.encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(sig_b64, b64url_encode(expected_sig)):
            return None

        payload = json.loads(b64url_decode(payload_b64).decode("utf-8"))
        if not isinstance(payload, dict):
            return None

        current_ts = int(time.time()) if now_ts is None else int(now_ts)
        if int(payload.get("exp", 0)) < current_ts:
            return None
        return payload
    except Exception:
        return None


def sign_oauth_state_payload(
    state: str,
    code_verifier: str,
    secret: str,
    now_ts: int | None = None,
    next_path: str | None = None,
) -> str:
    """OAuth state, PKCE code_verifier 및 안전한 next 경로를 HMAC-SHA256으로 서명한 쿠키 값을 생성합니다.

    Args:
        state: CSRF 방지용 state 문자열
        code_verifier: PKCE code_verifier 원문
        secret: 서명용 HMAC 비밀키
        now_ts: 현재 Unix 타임스탬프(초). 생략 시 현재 시각 사용
        next_path: 로그인 완료 후 복귀할 내부 상대 경로

    Returns:
        `<base64url_payload>.<base64url_signature>` 형식 문자열
    """
    safe_next = sanitize_next_path(next_path)
    payload: dict[str, object] = {
        "state": state,
        "code_verifier": code_verifier,
    }
    if safe_next != "/":
        payload["next"] = safe_next
    return sign_signed_json_token(
        payload=payload,
        secret=secret,
        ttl_seconds=OAUTH_STATE_TTL_SECONDS,
        now_ts=now_ts,
    )


def verify_oauth_state_with_next(
    cookie_value: str | None,
    expected_state: str | None,
    secret: str,
    now_ts: int | None = None,
) -> tuple[str, str] | None:
    """서명된 OAuth state 쿠키를 검증하고 (code_verifier, 안전한 next 경로)를 반환합니다.

    Args:
        cookie_value: 요청 쿠키에서 추출한 서명 문자열
        expected_state: 콜백 쿼리 파라미터로 전달된 state
        secret: 서명 검증용 HMAC 비밀키
        now_ts: 현재 Unix 타임스탬프(초). 생략 시 현재 시각 사용

    Returns:
        검증 성공 시 (code_verifier, 안전한 next 경로) 튜플, 실패 시 None
    """
    if not expected_state:
        return None
    payload = verify_signed_json_token(cookie_value, secret=secret, now_ts=now_ts)
    if payload is None:
        return None

    stored_state = payload.get("state")
    code_verifier = payload.get("code_verifier")
    if not isinstance(stored_state, str) or not isinstance(code_verifier, str):
        return None
    if not hmac.compare_digest(stored_state, expected_state):
        return None
    safe_next = sanitize_next_path(payload.get("next") if isinstance(payload.get("next"), str) else None)
    return code_verifier, safe_next


def verify_oauth_state_payload(
    cookie_value: str | None,
    expected_state: str | None,
    secret: str,
    now_ts: int | None = None,
) -> str | None:
    """서명된 OAuth state 쿠키를 검증하고 일치하는 PKCE code_verifier를 반환합니다.

    Args:
        cookie_value: 요청 쿠키에서 추출한 서명 문자열
        expected_state: 콜백 쿼리 파라미터로 전달된 state
        secret: 서명 검증용 HMAC 비밀키
        now_ts: 현재 Unix 타임스탬프(초). 생략 시 현재 시각 사용

    Returns:
        검증 성공 시 code_verifier 문자열, 실패 시 None
    """
    verified = verify_oauth_state_with_next(
        cookie_value=cookie_value,
        expected_state=expected_state,
        secret=secret,
        now_ts=now_ts,
    )
    return verified[0] if verified is not None else None


def build_google_authorize_url(
    auth_config: AuthConfig,
    state: str,
    code_challenge: str,
) -> str:
    """Google OAuth 2.0 인가 엔드포인트 리다이렉트 URL을 생성합니다.

    Args:
        auth_config: OAuth 클라이언트 설정
        state: CSRF 방지용 state
        code_challenge: PKCE S256 code_challenge

    Returns:
        쿼리 파라미터가 포함된 Google 인가 URL
    """
    params = {
        "client_id": auth_config.google_client_id.strip(),
        "redirect_uri": auth_config.google_redirect_uri.strip(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"
