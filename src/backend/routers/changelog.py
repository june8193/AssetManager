# -*- coding: utf-8 -*-
"""업데이트 내역(Changelog) 조회 라우터 모듈입니다."""

from fastapi import APIRouter

from ..schemas.changelog import ChangelogResponse
from ..services.changelog_service import get_changelog

router = APIRouter(prefix="/api/changelog", tags=["Changelog"])


@router.get(
    "",
    response_model=ChangelogResponse,
    summary="업데이트 내역(Changelog) 조회",
    description="로그인된 사용자(admin/viewer)에게 루트 CHANGELOG.md 기반 릴리즈 노트를 반환합니다.",
)
def read_changelog() -> ChangelogResponse:
    """파싱된 프로젝트 업데이트 내역을 반환합니다."""
    return get_changelog()
