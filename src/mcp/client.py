# -*- coding: utf-8 -*-
"""AssetManager MCP 서버용 단일 원격 HTTP 어댑터 진입점 모듈입니다."""

from src.asset_query import HttpAssetQueryAdapter

# 공용 싱글톤 원격 HTTP 어댑터 인스턴스 (커넥션 풀 재사용 및 백엔드 스키마 공유)
query_adapter = HttpAssetQueryAdapter()
