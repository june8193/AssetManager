# -*- coding: utf-8 -*-
"""클라이언트(PC·모바일 PWA) 로그 배치 수집 라우터 모듈입니다."""

from fastapi import APIRouter, Depends, HTTPException, Request, status

from ..schemas.client_logs import ClientLogBatchRequest, ClientLogIngestResponse
from ..services.auth_service import AuthContext
from ..services.client_log_service import SlidingWindowRateLimiter, write_client_logs

router = APIRouter(prefix="/api/client-logs", tags=["ClientLogs"])
rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60.0)
MAX_CLIENT_LOG_PAYLOAD_BYTES = 256 * 1024


async def enforce_payload_size_limit(request: Request) -> None:
    """요청 페이로드 전체 크기가 상한(256KB)을 초과하는지 검증합니다."""
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_CLIENT_LOG_PAYLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="클라이언트 로그 페이로드 크기가 허용 상한(256KB)을 초과했습니다.",
                )
        except ValueError:
            pass

    body = await request.body()
    if len(body) > MAX_CLIENT_LOG_PAYLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="클라이언트 로그 페이로드 크기가 허용 상한(256KB)을 초과했습니다.",
        )


def _resolve_rate_limit_key(request: Request, auth_ctx: AuthContext | None) -> str:
    """인증 컨텍스트의 이메일 또는 클라이언트 IP로 Rate Limit 식별 키를 생성합니다."""
    if auth_ctx is not None and auth_ctx.email:
        return f"user:{auth_ctx.email}"
    client_host = request.client.host if request.client else "unknown"
    return f"ip:{client_host}"


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ClientLogIngestResponse,
    dependencies=[Depends(enforce_payload_size_limit)],
    summary="클라이언트 로그 배치 수집",
    description="로그인된 클라이언트(admin/viewer)에서 전송한 에러 및 PWA 진단 로그 배치를 수집합니다.",
)
def ingest_client_logs(
    payload: ClientLogBatchRequest,
    request: Request,
) -> ClientLogIngestResponse:
    """클라이언트 로그 배치를 검증하고 Rate Limit을 확인한 뒤 수용 건수를 반환합니다."""
    auth_ctx = getattr(request.state, "auth", None)
    limit_key = _resolve_rate_limit_key(request, auth_ctx)
    if not rate_limiter.allow(limit_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="클라이언트 로그 전송 요청 한도를 초과했습니다. 잠시 후 다시 시도해 주세요.",
        )

    accepted = write_client_logs(payload.entries, auth_ctx=auth_ctx)
    return ClientLogIngestResponse(accepted=accepted)
