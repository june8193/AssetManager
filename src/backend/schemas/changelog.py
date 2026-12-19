# -*- coding: utf-8 -*-
"""업데이트 내역(Changelog) 조회 API 응답 스키마 모듈입니다."""

from typing import Literal

from pydantic import BaseModel, Field

ChangelogSectionType = Literal["Added", "Changed", "Fixed", "Improved", "Removed"]


class ChangelogItem(BaseModel):
    """릴리즈 섹션 내 개별 변경 항목 스키마입니다."""

    title: str = Field(..., description="변경 항목 제목")
    details: list[str] = Field(default_factory=list, description="하위 상세 설명 목록")


class ChangelogSection(BaseModel):
    """릴리즈 내 Keep a Changelog 섹션 스키마입니다."""

    type: ChangelogSectionType = Field(..., description="섹션 유형")
    items: list[ChangelogItem] = Field(default_factory=list, description="변경 항목 목록")


class ChangelogRelease(BaseModel):
    """단일 버전 릴리즈 스키마입니다."""

    version: str = Field(..., description="버전 문자열 (예: 2.16.0)")
    date: str = Field(..., description="릴리즈 일자 (YYYY-MM-DD)")
    is_latest: bool = Field(False, description="최신 릴리즈 여부")
    sections: list[ChangelogSection] = Field(default_factory=list, description="섹션 목록")


class ChangelogResponse(BaseModel):
    """GET /api/changelog 응답 스키마입니다."""

    current_version: str = Field(..., description="현재 앱 버전")
    releases: list[ChangelogRelease] = Field(default_factory=list, description="릴리즈 목록")
