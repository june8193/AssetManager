# -*- coding: utf-8 -*-
"""Google OAuth 2.0 토큰 교환 및 사용자 정보 조회 어댑터 모듈입니다."""

from dataclasses import dataclass
from typing import Any, Protocol
import httpx


GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"


class GoogleOAuthError(Exception):
    """Google OAuth 서버와의 통신 또는 응답 검증 실패 시 발생하는 예외입니다."""


@dataclass(frozen=True)
class GoogleUserInfo:
    """Google OIDC userinfo 엔드포인트에서 조회한 사용자 프로필 정보입니다."""

    email: str
    email_verified: bool
    name: str | None = None
    picture: str | None = None


class GoogleOAuthClient(Protocol):
    """테스트 가능성을 위해 추상화된 Google OAuth 클라이언트 포트입니다."""

    async def exchange_code(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
        client_id: str,
        client_secret: str,
    ) -> dict[str, Any]:
        """인가 코드와 PKCE code_verifier를 토큰으로 교환합니다."""
        ...

    async def fetch_userinfo(self, *, access_token: str) -> GoogleUserInfo:
        """액세스 토큰으로 Google 사용자 프로필 정보를 조회합니다."""
        ...


class HttpxGoogleOAuthClient:
    """httpx 기반 운영용 Google OAuth 2.0 클라이언트 어댑터입니다."""

    def __init__(self, timeout_seconds: float = 10.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def _request_json(
        self,
        method: str,
        url: str,
        *,
        error_prefix: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Google OAuth HTTP 요청을 수행하고 JSON 딕셔너리 응답을 반환합니다."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.request(method, url, **kwargs)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise GoogleOAuthError(f"{error_prefix}: {exc}") from exc

        if not isinstance(data, dict):
            raise GoogleOAuthError(f"{error_prefix}: 올바르지 않은 JSON 응답 형식입니다.")
        return data

    async def exchange_code(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
        client_id: str,
        client_secret: str,
    ) -> dict[str, Any]:
        """Google 토큰 엔드포인트에 Authorization Code + PKCE 교환을 요청합니다."""
        payload = {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "client_secret": client_secret,
        }
        data = await self._request_json(
            "POST",
            GOOGLE_TOKEN_ENDPOINT,
            error_prefix="Google 토큰 교환 요청 실패",
            data=payload,
        )
        if not data.get("access_token"):
            raise GoogleOAuthError("Google 토큰 응답에 access_token이 누락되었습니다.")
        return data

    async def fetch_userinfo(self, *, access_token: str) -> GoogleUserInfo:
        """Google OIDC userinfo 엔드포인트에서 사용자 이메일·검증 여부를 조회합니다."""
        data = await self._request_json(
            "GET",
            GOOGLE_USERINFO_ENDPOINT,
            error_prefix="Google 사용자 정보 조회 실패",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if not data.get("email"):
            raise GoogleOAuthError("Google 사용자 정보에 email이 누락되었습니다.")

        return GoogleUserInfo(
            email=str(data["email"]),
            email_verified=bool(data.get("email_verified", False)),
            name=data.get("name"),
            picture=data.get("picture"),
        )


def get_google_oauth_client() -> GoogleOAuthClient:
    """FastAPI 의존성 주입용 Google OAuth 클라이언트 팩토리입니다."""
    return HttpxGoogleOAuthClient()
