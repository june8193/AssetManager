# -*- coding: utf-8 -*-
"""백엔드 도메인 서비스를 직접 호출하는 인프로세스 어댑터 패키지입니다."""

from .asset_query import InProcessAssetQueryAdapter

__all__ = ["InProcessAssetQueryAdapter"]
