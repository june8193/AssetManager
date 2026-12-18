# -*- coding: utf-8 -*-
"""클라이언트(PWA) 로그 수집 API 요청·응답 스키마 모듈입니다."""

import re
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

_CONTROL_CHARS_RE = re.compile(r"[\r\n\t\x00-\x1f\x7f]+")


def sanitize_log_text(value: str) -> str:
    """개행 및 제어문자를 단일 공백으로 정규화하여 1건 1라인 로그 불변식을 보장합니다.

    Args:
        value: 정규화할 원본 문자열

    Returns:
        제어문자가 공백으로 치환되고 양끝 공백이 제거된 문자열
    """
    return _CONTROL_CHARS_RE.sub(" ", value).strip()


class ClientLogEntry(BaseModel):
    """단일 클라이언트 로그 이벤트 스키마입니다.

    Attributes:
        level: 로그 레벨 (INFO, WARN, ERROR)
        device_type: 기기 유형 (pc, mobile, tablet 등)
        display_mode: PWA 실행 모드 (pwa, browser 등)
        app_version: 클라이언트 앱 버전 문자열
        category: 로그 카테고리 (runtime, api, pwa 등)
        path: 이벤트 발생 시점의 URL 경로
        message: 핵심 요약 메시지 (최대 500자)
        detail: 스택 트레이스 또는 상세 컨텍스트 (최대 2,000자)
    """

    level: Literal["INFO", "WARN", "ERROR"] = Field(..., description="로그 레벨 (INFO, WARN, ERROR)")
    device_type: str = Field("unknown", max_length=32, description="기기 유형 (pc, mobile, tablet 등)")
    display_mode: str = Field("unknown", max_length=32, description="실행 모드 (pwa, browser 등)")
    app_version: str = Field("unknown", max_length=64, description="앱 버전")
    category: str = Field("runtime", max_length=64, description="이벤트 카테고리")
    path: str = Field("/", max_length=256, description="발생 경로")
    message: str = Field(..., min_length=1, max_length=500, description="로그 메시지")
    detail: Optional[str] = Field(None, max_length=2000, description="상세 정보 또는 스택")

    @field_validator("level", mode="before")
    @classmethod
    def normalize_level(cls, v: object) -> str:
        """로그 레벨을 대문자로 정규화합니다."""
        if not isinstance(v, str):
            raise ValueError("로그 레벨은 문자열이어야 합니다.")
        return v.strip().upper()

    @field_validator("device_type", "display_mode", "app_version", "category", "path", "message")
    @classmethod
    def sanitize_required_text(cls, v: str) -> str:
        """필수/기본 문자열 필드의 개행 및 제어문자를 정규화합니다."""
        cleaned = sanitize_log_text(v)
        if not cleaned:
            raise ValueError("공백 또는 제어문자만 포함된 값은 허용되지 않습니다.")
        return cleaned

    @field_validator("detail")
    @classmethod
    def sanitize_optional_detail(cls, v: Optional[str]) -> Optional[str]:
        """선택적 상세 정보 필드의 개행 및 제어문자를 정규화합니다."""
        if v is None:
            return None
        cleaned = sanitize_log_text(v)
        return cleaned or None


class ClientLogBatchRequest(BaseModel):
    """클라이언트 로그 배치 수집 요청 스키마입니다.

    Attributes:
        entries: 수집할 로그 이벤트 목록 (최소 1건, 최대 50건)
    """

    entries: List[ClientLogEntry] = Field(
        ...,
        min_length=1,
        max_length=50,
        description="수집할 클라이언트 로그 배치 목록 (최대 50건)",
    )


class ClientLogIngestResponse(BaseModel):
    """클라이언트 로그 배치 수집 응답 스키마입니다.

    Attributes:
        accepted: 서버에 수용된 로그 건수
    """

    accepted: int = Field(..., description="수용된 로그 건수")
