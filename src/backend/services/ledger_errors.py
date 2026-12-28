"""거래·스냅샷 도메인 계층의 타입화된 예외 클래스 모듈입니다."""


class LedgerDomainError(ValueError):
    """거래·스냅샷 도메인 계층에서 발생하는 기본 예외 클래스입니다.

    기존 ``ValueError`` 기반 호출자 및 테스트와의 하위 호환성을 유지하면서,
    라우터가 오류 메시지 문자열이 아닌 예외 타입으로 HTTP 상태 코드를 매핑할 수 있도록 합니다.
    """


class InvalidDomainInputError(LedgerDomainError):
    """잘못된 입력값(동일 계좌 이체, 동일 환전 자산, 음수 식별자 등)으로 HTTP 400에 매핑되는 예외입니다."""


class CashAssetValidationError(InvalidDomainInputError):
    """현금 전용 거래 유형에 비현금 자산이 지정되었을 때 발생하는 예외입니다."""


class DomainEntityNotFoundError(LedgerDomainError):
    """요청한 거래·자산 등 도메인 엔티티가 존재하지 않아 HTTP 404에 매핑되는 예외입니다."""


class DomainRuleViolationError(LedgerDomainError):
    """필수 필드 조합 누락, 빈 일괄 요청, 미지원 통화 등 도메인 규칙 위반(HTTP 422) 예외입니다."""


class RequiredSystemAssetMissingError(LedgerDomainError):
    """시스템 필수 기준 현금 자산(KRW/USD)이 DB에 존재하지 않아 HTTP 500에 매핑되는 예외입니다."""
