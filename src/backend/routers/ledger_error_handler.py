"""거래·스냅샷 라우터 공용 도메인 예외 → HTTPException 변환 모듈입니다."""

from typing import NoReturn

from fastapi import HTTPException, status

from ..services.ledger_errors import (
    DomainEntityNotFoundError,
    DomainRuleViolationError,
    InvalidDomainInputError,
    LedgerDomainError,
    RequiredSystemAssetMissingError,
)

_LEDGER_ERROR_STATUS_MAP: tuple[tuple[type[LedgerDomainError], int], ...] = (
    (InvalidDomainInputError, status.HTTP_400_BAD_REQUEST),
    (DomainEntityNotFoundError, status.HTTP_404_NOT_FOUND),
    (DomainRuleViolationError, status.HTTP_422_UNPROCESSABLE_CONTENT),
    (RequiredSystemAssetMissingError, status.HTTP_500_INTERNAL_SERVER_ERROR),
)


def raise_ledger_http_error(err: LedgerDomainError) -> NoReturn:
    """타입화된 거래·스냅샷 도메인 예외를 HTTP 상태 코드 기반 HTTPException으로 변환합니다.

    오류 메시지 문자열은 검사하지 않고 예외 클래스 타입으로만 상태 코드를 결정합니다.

    Args:
        err (LedgerDomainError): 거래·스냅샷 서비스에서 발생한 도메인 예외.

    Raises:
        HTTPException: 예외 타입에 매핑된 HTTP 상태 코드(미분류 기본값 422)를 가진 예외.
    """
    for error_type, http_status in _LEDGER_ERROR_STATUS_MAP:
        if isinstance(err, error_type):
            raise HTTPException(status_code=http_status, detail=str(err)) from err
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(err)) from err
