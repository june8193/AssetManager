# -*- coding: utf-8 -*-
"""사용자 인증 세션 및 Fail-Closed 접근 제어 서비스 모듈입니다."""

from dataclasses import dataclass
import datetime
import hashlib
import os
import secrets
import sys
from typing import Literal
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..config import AuthConfig, get_settings, normalize_email
from ..database import get_db
from ..models import AuthSession


PUBLIC_API_PATHS: frozenset[str] = frozenset({
    "/api/auth/me",
    "/api/auth/logout",
    "/api/auth/google/login",
    "/api/auth/google/callback",
    "/api/health",
})


AuthRole = Literal["admin", "viewer"]
AuthMethod = Literal["session", "dev_bypass"]
AppEnv = Literal["production", "development", "e2e", "pytest"]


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


def _utc_now_naive() -> datetime.datetime:
    """SQLite DateTime 컬럼과 호환되는 UTC naive 현재 시각을 반환합니다."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def hash_session_token(raw_token: str) -> str:
    """원문 세션 토큰을 SHA-256 16진수 다이제스트로 변환합니다.

    Args:
        raw_token: 쿠키에 저장되는 원문 세션 토큰

    Returns:
        64자리 SHA-256 해시 문자열
    """
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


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
    current_time = now or _utc_now_naive()
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_session_token(raw_token)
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
    token_hash = hash_session_token(raw_token)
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

    current_time = now or _utc_now_naive()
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

    session_row.revoked_at = now or _utc_now_naive()
    db.commit()
    return True


def resolve_app_env() -> AppEnv:
    """현재 애플리케이션 실행 환경을 판별합니다.

    APP_ENV 환경변수가 명시되지 않은 경우 pytest 실행 중이면 'pytest',
    그 외에는 Fail-Closed 보장을 위해 'production'으로 간주합니다.

    Returns:
        'production', 'development', 'e2e', 'pytest' 중 하나
    """
    app_env = os.environ.get("APP_ENV", "").strip().lower()
    if app_env in ("production", "development", "e2e"):
        return app_env
    if "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST") is not None:
        return "pytest"
    return "production"


def get_auth_settings() -> AuthConfig:
    """현재 설정에서 AuthConfig 인스턴스를 반환하는 FastAPI 의존성입니다."""
    return get_settings().auth


def resolve_auth_context(
    request: Request,
    db: Session,
    auth_config: AuthConfig,
) -> AuthContext:
    """HTTP 요청의 세션 쿠키 및 실행 환경에 따라 AuthContext를 해석합니다.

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

    # 1. 세션 쿠키 기반 인증 시도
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

    if app_env in ("development", "e2e") and auth_config.dev_auth_bypass:
        return AuthContext(
            authenticated=True,
            email="dev@local.test",
            name="Developer",
            role="admin",
            auth_method="dev_bypass",
        )

    return AuthContext(authenticated=False)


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
        HTTPException: 운영 설정 누락 시 503, 미인증 요청 시 401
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

    request.state.auth = auth_ctx
    return auth_ctx
