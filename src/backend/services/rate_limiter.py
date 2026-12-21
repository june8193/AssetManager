# -*- coding: utf-8 -*-
"""IP 기반 슬라이딩 윈도우 Rate Limiting 서비스 모듈입니다."""

from collections import defaultdict, deque
import threading
import time
from typing import Callable

from fastapi import Depends, HTTPException, Request, status


class SlidingWindowRateLimiter:
    """클라이언트 키별 슬라이딩 윈도우 요청 횟수를 제한하는 인메모리 Rate Limiter입니다."""

    def __init__(
        self,
        max_requests: int = 60,
        window_seconds: float = 60.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_seconds = max(0.1, float(window_seconds))
        self._clock = clock or time.monotonic
        self._lock = threading.Lock()
        self._requests: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        """주어진 키(IP)의 요청 허용 여부를 판정하고 허용 시 타임스탬프를 기록합니다.

        Args:
            key: 클라이언트 식별 키 (예: IP 주소)

        Returns:
            요청이 제한 이내이면 True, 초과 시 False
        """
        now = float(self._clock())
        cutoff = now - self.window_seconds

        with self._lock:
            timestamps = self._requests[key]
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= self.max_requests:
                return False

            timestamps.append(now)
            return True

    def reset(self) -> None:
        """저장된 모든 요청 기록을 초기화합니다."""
        with self._lock:
            self._requests.clear()


_default_auth_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60.0)
_default_mcp_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60.0)
_default_oauth_rate_limiter = SlidingWindowRateLimiter(max_requests=60, window_seconds=60.0)


def get_auth_rate_limiter() -> SlidingWindowRateLimiter:
    """인증 라우터용 기본 Rate Limiter 인스턴스를 반환하는 FastAPI 의존성입니다."""
    return _default_auth_rate_limiter


def get_mcp_rate_limiter() -> SlidingWindowRateLimiter:
    """원격 /mcp 엔드포인트용 기본 Rate Limiter 인스턴스를 반환하는 FastAPI 의존성입니다."""
    return _default_mcp_rate_limiter


def get_oauth_rate_limiter() -> SlidingWindowRateLimiter:
    """OAuth 2.1 공개 엔드포인트용 기본 Rate Limiter 인스턴스를 반환하는 FastAPI 의존성입니다."""
    return _default_oauth_rate_limiter


def extract_client_ip(request: Request) -> str:
    """프록시 헤더(X-Forwarded-For) 또는 소켓 정보에서 클라이언트 IP를 추출합니다."""
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        first_ip = xff.split(",")[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _enforce_rate_limit(
    request: Request,
    limiter: SlidingWindowRateLimiter,
    detail: str,
) -> None:
    """클라이언트 IP 기준 슬라이딩 윈도우 Rate Limit을 검사하고 초과 시 429를 발생시킵니다."""
    client_ip = extract_client_ip(request)
    if not limiter.allow(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
        )


def require_auth_rate_limit(
    request: Request,
    limiter: SlidingWindowRateLimiter = Depends(get_auth_rate_limiter),
) -> None:
    """인증 엔드포인트(/api/auth/*)에 IP 기반 Rate Limiting을 적용하는 의존성입니다.

    Raises:
        HTTPException: 허용 횟수 초과 시 429 Too Many Requests
    """
    _enforce_rate_limit(
        request,
        limiter,
        "인증 요청이 너무 많습니다. 잠시 후 다시 시도해주세요.",
    )


def require_oauth_rate_limit(
    request: Request,
    limiter: SlidingWindowRateLimiter = Depends(get_oauth_rate_limiter),
) -> None:
    """OAuth 2.1 공개 엔드포인트(/oauth/*)에 IP 기반 Rate Limiting을 적용하는 의존성입니다.

    Raises:
        HTTPException: 허용 횟수 초과 시 429 Too Many Requests
    """
    _enforce_rate_limit(
        request,
        limiter,
        "OAuth 요청이 너무 많습니다. 잠시 후 다시 시도해주세요.",
    )
