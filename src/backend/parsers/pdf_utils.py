# -*- coding: utf-8 -*-
"""암호화 PDF 명세서의 단일 복호화 및 페이지 텍스트 캐싱 유틸리티 모듈입니다."""

import io
from typing import Dict, Optional

import pypdf

from src.backend.parsers.exceptions import ExpenseParserError, InvalidPasswordError


class DecryptedPdfDocument:
    """단일 복호화된 pypdf.PdfReader와 페이지별 텍스트 추출 결과를 캐싱하는 래퍼."""

    def __init__(self, reader: pypdf.PdfReader) -> None:
        self.reader = reader
        self._page_text_cache: Dict[int, str] = {}

    @property
    def pages(self):
        """PDF 페이지 목록을 반환합니다."""
        return self.reader.pages

    def get_page_text(self, page_idx: int) -> str:
        """지정된 페이지의 텍스트를 1회만 추출하여 캐싱 후 반환합니다."""
        if page_idx not in self._page_text_cache:
            self._page_text_cache[page_idx] = self.reader.pages[page_idx].extract_text() or ""
        return self._page_text_cache[page_idx]


def open_decrypted_pdf(
    content: bytes | io.BytesIO,
    password: Optional[str] = None,
    institution_label: str = "PDF",
) -> DecryptedPdfDocument:
    """PDF 스트림을 열어 필요 시 1회만 복호화한 DecryptedPdfDocument를 반환합니다.

    Args:
        content: PDF 바이너리 데이터 또는 BytesIO 스트림.
        password: 복호화 비밀번호 (암호화된 PDF인 경우 필수).
        institution_label: 예외 메시지에 표시할 기관명 또는 형식 라벨.

    Returns:
        DecryptedPdfDocument: 복호화 및 텍스트 캐시가 준비된 PDF 문서 객체.

    Raises:
        InvalidPasswordError: 비밀번호가 누락되었거나 일치하지 않는 경우.
        ExpenseParserError: PDF 문서가 손상되어 열 수 없는 경우.
    """
    if isinstance(content, bytes):
        input_stream = io.BytesIO(content)
    else:
        input_stream = content
        input_stream.seek(0)

    try:
        reader = pypdf.PdfReader(input_stream)
    except Exception as exc:
        raise ExpenseParserError(f"PDF 문서를 열 수 없습니다: {exc}") from exc

    if reader.is_encrypted:
        if not password:
            raise InvalidPasswordError(
                f"{institution_label} 명세서 복호화를 위한 비밀번호가 필요합니다."
            )

        try:
            decrypt_result = reader.decrypt(password)
        except Exception as exc:
            raise InvalidPasswordError(
                f"비밀번호 복호화 처리 중 오류가 발생했습니다: {exc}"
            ) from exc

        # pypdf: 0 = NOT_DECRYPTED, 1 = USER_PASSWORD, 2 = OWNER_PASSWORD
        if decrypt_result == pypdf.PasswordType.NOT_DECRYPTED or decrypt_result == 0:
            raise InvalidPasswordError(
                f"{institution_label} PDF 비밀번호가 일치하지 않습니다."
            )

    return DecryptedPdfDocument(reader)
