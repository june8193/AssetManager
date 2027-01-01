# -*- coding: utf-8 -*-
"""백엔드 HTTP 응답 공통 검증 헬퍼 모듈입니다."""

SECURITY_HEADERS: dict[str, str] = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
}


def assert_security_headers(resp) -> None:
    """응답에 필수 보안 헤더 3종이 모두 포함되어 있는지 검증합니다."""
    for header, expected in SECURITY_HEADERS.items():
        assert resp.headers.get(header) == expected
