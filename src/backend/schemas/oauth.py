# -*- coding: utf-8 -*-
"""OAuth 연결 관리 공통 응답 스키마 모듈입니다."""

import datetime

from pydantic import BaseModel


class OAuthConnectionResponse(BaseModel):
    """OAuth 연결 목록 조회 응답 스키마입니다."""

    id: int
    client_id: str
    client_name: str
    is_dynamic: bool
    user_email: str
    scope: str
    created_at: datetime.datetime
    last_used_at: datetime.datetime | None = None
    revoked_at: datetime.datetime | None = None
    is_revoked: bool


class OAuthConnectionRevokeResponse(BaseModel):
    """OAuth 연결 해제 응답 스키마입니다."""

    status: str
    id: int
