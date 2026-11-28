# -*- coding: utf-8 -*-
"""지출 원장·결제수단·카테고리·자동분류 규칙·통계 집계 도메인 모듈.

HTTP 계층(FastAPI, UploadFile, Form, HTTPException)과 완전히 분리되어
SQLAlchemy Session만으로 미리보기·커밋·통계·규칙 관리를 수행합니다.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from src.backend.models import Expense, ExpenseCategory, ExpenseRule, PaymentMethod
from src.backend.parsers.exceptions import ExpenseParserError
from src.backend.schemas.expense import (
    CategoryBreakdownItem,
    ExpenseBulkDeleteResponse,
    ExpenseCategoryCreate,
    ExpenseCategoryUpdate,
    ExpenseClearResponse,
    ExpenseCommitRequest,
    ExpenseCommitResponse,
    ExpenseListResponse,
    ExpenseResponse,
    ExpenseRuleCreate,
    ExpenseRuleResponse,
    ExpenseRuleUpdate,
    ExpenseStatsResponse,
    ExpenseUpdate,
    ExpenseUploadPreviewResponse,
    ExpenseUploadPreviewTransaction,
    MonthlyTrendItem,
    PaymentMethodBreakdownItem,
    PaymentMethodCreate,
    PaymentMethodResponse,
    PaymentMethodUpdate,
)
from src.backend.services.expense_parser_service import ExpenseParserService


class ExpenseDomainError(Exception):
    """지출 도메인 계층에서 발생하는 기본 예외 클래스."""


class ExpenseNotFoundError(ExpenseDomainError):
    """요청한 지출 도메인 엔티티를 찾을 수 없을 때 발생하는 예외 클래스."""


class ExpenseValidationError(ExpenseDomainError):
    """비즈니스 규칙 또는 입력값 검증에 실패했을 때 발생하는 예외 클래스."""


class ExpenseConflictError(ExpenseDomainError):
    """중복된 키워드·카테고리 등 리소스 충돌이 발생했을 때의 예외 클래스."""


class ExpensePersistenceError(ExpenseDomainError):
    """원자적 DB 커밋 처리 중 예기치 않은 오류가 발생했을 때의 예외 클래스."""


def _get_or_raise(db: Session, model, entity_id: int, entity_label: str):
    """단일 엔티티를 ID로 조회하고 없으면 ExpenseNotFoundError를 발생시킵니다."""
    obj = db.query(model).filter(model.id == entity_id).first()
    if not obj:
        raise ExpenseNotFoundError(f"ID가 {entity_id}인 {entity_label}을(를) 찾을 수 없습니다.")
    return obj


# ==========================================
# 결제수단 (Payment Methods)
# ==========================================


def list_payment_methods(
    db: Session,
    owner: Optional[str] = None,
    is_active: Optional[bool] = None,
) -> List[PaymentMethod]:
    """등록된 결제수단 목록을 조회합니다."""
    query = db.query(PaymentMethod)
    if owner:
        query = query.filter(PaymentMethod.owner == owner)
    if is_active is not None:
        query = query.filter(PaymentMethod.is_active == is_active)
    return query.order_by(PaymentMethod.id.asc()).all()


def create_payment_method(db: Session, payload: PaymentMethodCreate) -> PaymentMethod:
    """새로운 결제수단을 등록합니다."""
    new_method = PaymentMethod(**payload.model_dump())
    db.add(new_method)
    db.commit()
    db.refresh(new_method)
    return new_method


def update_payment_method(
    db: Session, method_id: int, payload: PaymentMethodUpdate
) -> PaymentMethod:
    """기존 결제수단 정보를 수정합니다."""
    method = _get_or_raise(db, PaymentMethod, method_id, "결제수단")
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(method, key, value)
    db.commit()
    db.refresh(method)
    return method


def delete_payment_method(db: Session, method_id: int) -> None:
    """결제수단을 삭제합니다."""
    method = _get_or_raise(db, PaymentMethod, method_id, "결제수단")
    db.delete(method)
    db.commit()


# ==========================================
# 지출 카테고리 (Expense Categories)
# ==========================================


def list_expense_categories(db: Session) -> List[ExpenseCategory]:
    """등록된 지출 카테고리 목록을 기본 카테고리 우선순으로 조회합니다."""
    return (
        db.query(ExpenseCategory)
        .order_by(ExpenseCategory.is_default.desc(), ExpenseCategory.id.asc())
        .all()
    )


def _ensure_unique_category_name(
    db: Session, name: str, exclude_id: Optional[int] = None
) -> None:
    """카테고리 이름 중복 여부를 검증하고 중복 시 ExpenseConflictError를 발생시킵니다."""
    query = db.query(ExpenseCategory).filter(ExpenseCategory.name == name)
    if exclude_id is not None:
        query = query.filter(ExpenseCategory.id != exclude_id)
    if query.first():
        raise ExpenseConflictError(f"카테고리 '{name}'(이)가 이미 존재합니다.")


def create_expense_category(
    db: Session, payload: ExpenseCategoryCreate
) -> ExpenseCategory:
    """새로운 지출 카테고리를 등록합니다."""
    _ensure_unique_category_name(db, payload.name)
    new_cat = ExpenseCategory(**payload.model_dump())
    db.add(new_cat)
    db.commit()
    db.refresh(new_cat)
    return new_cat


def update_expense_category(
    db: Session, category_id: int, payload: ExpenseCategoryUpdate
) -> ExpenseCategory:
    """기존 지출 카테고리 정보를 수정합니다."""
    category = _get_or_raise(db, ExpenseCategory, category_id, "카테고리")
    update_data = payload.model_dump(exclude_unset=True)
    if "name" in update_data and update_data["name"] != category.name:
        _ensure_unique_category_name(db, update_data["name"], exclude_id=category_id)

    for key, value in update_data.items():
        setattr(category, key, value)

    db.commit()
    db.refresh(category)
    return category


def delete_expense_category(db: Session, category_id: int) -> None:
    """지출 카테고리를 삭제합니다."""
    category = _get_or_raise(db, ExpenseCategory, category_id, "카테고리")
    db.delete(category)
    db.commit()


# ==========================================
# 지출 자동분류 규칙 (Expense Rules)
# ==========================================


def _get_ordered_rules(db: Session, with_category: bool = False) -> List[ExpenseRule]:
    """키워드 길이 내림차순, 최신순으로 정렬된 자동분류 규칙 목록을 조회합니다."""
    query = db.query(ExpenseRule)
    if with_category:
        query = query.options(joinedload(ExpenseRule.category))
    return query.order_by(
        func.length(ExpenseRule.keyword).desc(),
        ExpenseRule.created_at.desc(),
        ExpenseRule.id.desc(),
    ).all()


def _serialize_rule(
    rule: ExpenseRule, category: Optional[ExpenseCategory] = None
) -> ExpenseRuleResponse:
    """ExpenseRule ORM 인스턴스를 응답 스키마로 변환합니다."""
    cat = category if category is not None else rule.category
    return ExpenseRuleResponse(
        id=rule.id,
        keyword=rule.keyword,
        category_id=rule.category_id,
        category_name=cat.name if cat else None,
        category_color=cat.color if cat else None,
        is_excluded=rule.is_excluded,
        created_at=rule.created_at,
    )


def list_expense_rules(db: Session) -> List[ExpenseRuleResponse]:
    """등록된 모든 지출 자동분류 규칙 목록을 우선순위 순으로 조회합니다."""
    rules = _get_ordered_rules(db, with_category=True)
    return [_serialize_rule(r) for r in rules]


def _ensure_unique_rule_keyword(
    db: Session, keyword: str, exclude_id: Optional[int] = None
) -> None:
    """자동분류 규칙 키워드 중복 여부를 검증하고 중복 시 ExpenseConflictError를 발생시킵니다."""
    query = db.query(ExpenseRule).filter(func.lower(ExpenseRule.keyword) == keyword.lower())
    if exclude_id is not None:
        query = query.filter(ExpenseRule.id != exclude_id)
    if query.first():
        raise ExpenseConflictError(f"이미 등록된 키워드입니다: '{keyword}'")


def _resolve_rule_category(
    db: Session, category_id: Optional[int]
) -> ExpenseCategory:
    """자동분류 규칙에 연결할 카테고리 존재 여부를 검증하고 반환합니다."""
    if category_id is None:
        raise ExpenseValidationError("카테고리 자동분류 규칙은 category_id가 필수입니다.")
    category = (
        db.query(ExpenseCategory).filter(ExpenseCategory.id == category_id).first()
    )
    if not category:
        raise ExpenseValidationError(f"존재하지 않는 카테고리 ID입니다: {category_id}")
    return category


def create_expense_rule(
    db: Session, payload: ExpenseRuleCreate
) -> ExpenseRuleResponse:
    """새로운 지출 자동분류 규칙을 등록합니다."""
    _ensure_unique_rule_keyword(db, payload.keyword)
    category = (
        None if payload.is_excluded else _resolve_rule_category(db, payload.category_id)
    )

    new_rule = ExpenseRule(
        keyword=payload.keyword,
        category_id=None if payload.is_excluded else payload.category_id,
        is_excluded=payload.is_excluded,
    )
    db.add(new_rule)
    db.commit()
    db.refresh(new_rule)
    return _serialize_rule(new_rule, category=category)


def update_expense_rule(
    db: Session, rule_id: int, payload: ExpenseRuleUpdate
) -> ExpenseRuleResponse:
    """기존 지출 자동분류 규칙을 수정합니다."""
    rule = db.query(ExpenseRule).filter(ExpenseRule.id == rule_id).first()
    if not rule:
        raise ExpenseNotFoundError(f"규칙을 찾을 수 없습니다. (ID: {rule_id})")

    if payload.keyword is not None and payload.keyword != rule.keyword:
        _ensure_unique_rule_keyword(db, payload.keyword, exclude_id=rule_id)
        rule.keyword = payload.keyword

    new_is_excluded = (
        payload.is_excluded if payload.is_excluded is not None else rule.is_excluded
    )
    new_category_id = (
        payload.category_id if payload.category_id is not None else rule.category_id
    )

    category = None
    if new_is_excluded:
        rule.is_excluded = True
        rule.category_id = None
    else:
        category = _resolve_rule_category(db, new_category_id)
        rule.is_excluded = False
        rule.category_id = new_category_id

    db.commit()
    db.refresh(rule)
    return _serialize_rule(rule, category=category)


def delete_expense_rule(db: Session, rule_id: int) -> None:
    """지출 자동분류 규칙을 삭제합니다."""
    rule = db.query(ExpenseRule).filter(ExpenseRule.id == rule_id).first()
    if not rule:
        raise ExpenseNotFoundError(f"규칙을 찾을 수 없습니다. (ID: {rule_id})")
    db.delete(rule)
    db.commit()


def match_expense_rule(
    merchant: Optional[str],
    rules: List[ExpenseRule],
) -> tuple[Optional[int], bool]:
    """가맹점명에 등록된 자동분류 규칙들을 순차 평가하여 (category_id, is_excluded)를 반환합니다.

    - 대소문자 구분 없이 가맹점명(merchant)에 규칙 키워드가 부분 일치하는지 검사합니다.
    - 규칙 목록은 키워드 길이 내림차순 및 최신순으로 정렬되어 전달되어야 합니다.
    """
    if not merchant:
        return None, False

    merchant_lower = merchant.strip().lower()
    for rule in rules:
        if rule.keyword:
            keyword_lower = rule.keyword.strip().lower()
            if keyword_lower and keyword_lower in merchant_lower:
                if rule.is_excluded:
                    return None, True
                return rule.category_id, False

    return None, False


# ==========================================
# 명세서 업로드 미리보기 및 커밋
# ==========================================


def preview_expense_upload(
    db: Session,
    file_bytes: bytes,
    filename: str,
    payment_method_id: int,
    password: Optional[str] = None,
    target_year_month: Optional[str] = None,
    parser_service: Optional[ExpenseParserService] = None,
) -> ExpenseUploadPreviewResponse:
    """명세서 바이너리를 단일 파이프라인으로 판별·복호화·파싱하고 자동분류 규칙을 적용합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션.
        file_bytes: 업로드된 명세서 파일 바이너리.
        filename: 원본 파일명.
        payment_method_id: 선택한 결제수단 ID.
        password: 일회성 복호화 비밀번호 (선택).
        target_year_month: 추출 대상 연월 ('YYYY-MM', 선택).
        parser_service: 테스트 또는 주입용 파서 서비스 인스턴스 (선택).

    Returns:
        ExpenseUploadPreviewResponse: 결제수단 정보 및 규칙 매칭된 미리보기 거래 목록.

    Raises:
        ExpenseNotFoundError: 결제수단을 찾을 수 없는 경우.
        ExpenseValidationError: 파일이 비어 있거나 파싱·기관 검증에 실패한 경우.
    """
    if not file_bytes:
        raise ExpenseValidationError("업로드된 파일이 비어 있습니다.")

    selected_pm = _get_or_raise(db, PaymentMethod, payment_method_id, "결제수단")

    clean_password = password.strip() if password and password.strip() else None
    clean_target_ym = (
        target_year_month.strip()
        if target_year_month and target_year_month.strip()
        else None
    )

    service = parser_service or ExpenseParserService()
    try:
        parse_result = service.detect_and_parse(
            file_bytes=file_bytes,
            filename=filename,
            password=clean_password,
            expected_institution=selected_pm.institution,
            target_year_month=clean_target_ym,
        )
    except ExpenseParserError as exc:
        raise ExpenseValidationError(str(exc)) from exc

    active_rules = _get_ordered_rules(db)
    raw_transactions = parse_result.get("transactions", [])

    preview_transactions = []
    for tx in raw_transactions:
        merchant_name = tx.get("merchant") or ""
        matched_category_id, is_excluded = match_expense_rule(
            merchant_name, active_rules
        )
        preview_transactions.append(
            ExpenseUploadPreviewTransaction(
                transaction_date=tx["transaction_date"],
                year_month=tx.get("year_month") or parse_result.get("year_month", ""),
                merchant=merchant_name,
                amount=tx["amount"],
                original_type=tx.get("original_type"),
                memo=tx.get("memo"),
                category_id=matched_category_id,
                is_excluded=is_excluded,
            )
        )

    return ExpenseUploadPreviewResponse(
        payment_method=PaymentMethodResponse.model_validate(selected_pm),
        year_month=parse_result.get("year_month", clean_target_ym or ""),
        source_file=filename,
        transactions=preview_transactions,
        other_month_count=parse_result.get("other_month_count", 0),
    )


def _parse_datetime_flexible(val: str | datetime) -> datetime:
    """다양한 형식의 날짜/시간 문자열을 안전하게 datetime 객체로 파싱합니다."""
    if isinstance(val, datetime):
        return val

    dt_str = str(val).strip()
    date_formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y.%m.%d %H:%M:%S",
        "%Y.%m.%d %H:%M",
        "%Y.%m.%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d",
    )
    for fmt in date_formats:
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            pass

    try:
        return datetime.fromisoformat(dt_str)
    except ValueError:
        return datetime.now()


def commit_expenses(
    db: Session, payload: ExpenseCommitRequest
) -> ExpenseCommitResponse:
    """검토 완료된 지출 거래들을 다중 청구월 기준 원자적으로 덮어쓰기 커밋합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션.
        payload: 확정 등록 요청 스키마.

    Returns:
        ExpenseCommitResponse: 저장 건수 및 대상 연월 결과 응답.

    Raises:
        ExpenseNotFoundError: 결제수단을 찾을 수 없는 경우.
        ExpenseValidationError: 통계 반영 거래 중 미분류 항목이 포함된 경우.
        ExpensePersistenceError: DB 트랜잭션 커밋 중 오류가 발생한 경우.
    """
    pm = _get_or_raise(db, PaymentMethod, payload.payment_method_id, "결제수단")

    unclassified_items = [
        it
        for it in payload.items
        if not it.is_excluded and (not it.category_id or it.category_id <= 0)
    ]
    if unclassified_items:
        raise ExpenseValidationError(
            f"미분류된 거래가 {len(unclassified_items)}건 있습니다. 모든 유효 지출에 카테고리를 지정해야 저장할 수 있습니다."
        )

    try:
        target_months = {payload.year_month} | {
            it.year_month for it in payload.items if it.year_month
        }

        db.query(Expense).filter(
            Expense.payment_method_id == payload.payment_method_id,
            Expense.year_month.in_(target_months),
        ).delete(synchronize_session="fetch")
        db.flush()

        new_expenses = [
            Expense(
                transaction_date=_parse_datetime_flexible(it.transaction_date),
                year_month=it.year_month or payload.year_month,
                merchant=it.merchant,
                amount=it.amount,
                payment_method_id=payload.payment_method_id,
                owner=pm.owner,
                institution=pm.institution,
                category_id=it.category_id,
                is_excluded=it.is_excluded,
                memo=it.memo,
                source_file=payload.source_file,
            )
            for it in payload.items
        ]

        if new_expenses:
            db.add_all(new_expenses)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise ExpensePersistenceError(f"지출 데이터 커밋 중 오류 발생: {exc}") from exc

    return ExpenseCommitResponse(
        status="success",
        message=f"{len(new_expenses)}건의 거래가 성공적으로 등록 및 덮어쓰기되었습니다.",
        count=len(new_expenses),
        year_month=payload.year_month,
        payment_method_id=payload.payment_method_id,
    )


# ==========================================
# 지출 원장 및 대시보드 통계
# ==========================================


def _serialize_expense(exp: Expense) -> ExpenseResponse:
    """Expense ORM 인스턴스를 응답 스키마로 직렬화합니다."""
    category_name = exp.category.name if exp.category else "미분류"
    payment_method_alias = (
        exp.payment_method.alias
        if exp.payment_method and exp.payment_method.alias
        else (exp.payment_method.institution if exp.payment_method else exp.institution)
    )
    return ExpenseResponse(
        id=exp.id,
        transaction_date=exp.transaction_date,
        year_month=exp.year_month,
        merchant=exp.merchant,
        amount=exp.amount,
        payment_method_id=exp.payment_method_id,
        owner=exp.owner,
        institution=exp.institution,
        category_id=exp.category_id,
        is_excluded=exp.is_excluded,
        memo=exp.memo,
        source_file=exp.source_file,
        created_at=exp.created_at,
        category_name=category_name,
        payment_method_alias=payment_method_alias,
    )


def _get_month_range(start_ym: str, end_ym: str) -> list[str]:
    """시작년월부터 종료년월까지의 모든 년월 리스트를 오름차순으로 반환합니다."""
    try:
        start_dt = datetime.strptime(start_ym, "%Y-%m")
        end_dt = datetime.strptime(end_ym, "%Y-%m")
    except Exception:
        return [start_ym]

    if start_dt > end_dt:
        start_dt, end_dt = end_dt, start_dt

    months = []
    y, m = start_dt.year, start_dt.month
    while (y, m) <= (end_dt.year, end_dt.month):
        months.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return months


def _step_months_backward(
    ym: str, count: int, *, include_start: bool
) -> list[str]:
    """기준 년월로부터 과거 방향으로 count개월의 'YYYY-MM' 목록을 오름차순 반환합니다."""
    try:
        dt = datetime.strptime(ym, "%Y-%m")
    except Exception:
        dt = datetime.now()

    months = []
    y, m = dt.year, dt.month
    for _ in range(count):
        if include_start:
            months.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
        if not include_start:
            months.append(f"{y:04d}-{m:02d}")
    months.reverse()
    return months


def _get_prev_period_months(start_ym: str, count: int) -> tuple[str, str, list[str]]:
    """시작년월 기준 직전 동기간(count 개월)의 년월 목록을 반환합니다."""
    months = _step_months_backward(start_ym, count, include_start=False)
    prev_start = months[0] if months else start_ym
    prev_end = months[-1] if months else start_ym
    return prev_start, prev_end, months


def _get_recent_months(ym: str, count: int = 12) -> list[str]:
    """기준 년월을 포함하여 직전 N개월의 년월 문자열 리스트를 과거순으로 반환합니다."""
    return _step_months_backward(ym, count, include_start=True)


def list_expenses(
    db: Session,
    start_month: Optional[str] = None,
    end_month: Optional[str] = None,
    year_month: Optional[str] = None,
    owner: Optional[str] = None,
    category_id: Optional[int] = None,
    category_name: Optional[str] = None,
    payment_method_id: Optional[int] = None,
    institution: Optional[str] = None,
    is_excluded: Optional[bool] = None,
    search: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> ExpenseListResponse:
    """필터 조건에 부합하는 지출 거래 내역 목록과 페이징 이전 전체 매칭 건수를 조회합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션.
        start_month: 조회 시작년월 ('YYYY-MM').
        end_month: 조회 종료년월 ('YYYY-MM').
        year_month: 단일 정산년월 필터 ('YYYY-MM').
        owner: 소유주 필터 ('전체' 지정 시 전체).
        category_id: 카테고리 ID 필터 (category_name보다 우선).
        category_name: 카테고리명 필터 (대소문자/양끝 공백 무시).
        payment_method_id: 결제수단 ID 필터.
        institution: 금융기관명 필터.
        is_excluded: 통계 제외 여부 필터.
        search: 가맹점명 또는 메모 검색어.
        limit: 조회 건수 제한.
        offset: 페이징 시작 오프셋.

    Returns:
        ExpenseListResponse: 전체 매칭 건수(`total_count`)와 최신순 정렬된 지출 거래 목록(`expenses`).
    """
    query = db.query(Expense).options(
        joinedload(Expense.category),
        joinedload(Expense.payment_method),
    )

    if start_month:
        query = query.filter(Expense.year_month >= start_month)
    if end_month:
        query = query.filter(Expense.year_month <= end_month)
    if year_month and not start_month and not end_month:
        query = query.filter(Expense.year_month == year_month)

    if owner and owner != "전체":
        query = query.filter(Expense.owner == owner)
    if category_id is not None:
        query = query.filter(Expense.category_id == category_id)
    elif category_name is not None and category_name.strip():
        normalized_cat = category_name.strip().lower()
        query = query.filter(
            Expense.category.has(
                func.lower(func.trim(ExpenseCategory.name)) == normalized_cat
            )
        )
    if payment_method_id is not None:
        query = query.filter(Expense.payment_method_id == payment_method_id)
    if institution:
        query = query.filter(Expense.institution == institution)
    if is_excluded is not None:
        query = query.filter(Expense.is_excluded == is_excluded)
    if search:
        search_pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Expense.merchant.ilike(search_pattern),
                Expense.memo.ilike(search_pattern),
            )
        )

    total_count = query.count()
    expenses = (
        query.order_by(Expense.transaction_date.desc(), Expense.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return ExpenseListResponse(
        total_count=total_count,
        expenses=[_serialize_expense(exp) for exp in expenses],
    )


def get_expense_stats(
    db: Session,
    start_month: Optional[str] = None,
    end_month: Optional[str] = None,
    year_month: Optional[str] = None,
    owner: Optional[str] = None,
) -> ExpenseStatsResponse:
    """대시보드 KPI 카드, 월별 추이, 카테고리 및 결제수단 비중 집계 통계를 산출합니다.

    Args:
        db: SQLAlchemy 데이터베이스 세션.
        start_month: 조회 시작년월 ('YYYY-MM').
        end_month: 조회 종료년월 ('YYYY-MM').
        year_month: 기준년월 (단일월 하위 호환용).
        owner: 소유주 필터 ('전체' 또는 None 지정 시 전체).

    Returns:
        ExpenseStatsResponse: 동기간 대비 증감률·월별 추이·분류 비중을 포함한 종합 통계.
    """
    is_explicit_period = bool(start_month or end_month)

    if start_month and end_month:
        if start_month > end_month:
            start_month, end_month = end_month, start_month
        resolved_start, resolved_end = start_month, end_month
    elif start_month:
        resolved_start = resolved_end = start_month
    elif end_month:
        resolved_start = resolved_end = end_month
    elif year_month:
        resolved_start = resolved_end = year_month
    else:
        latest_row = db.query(Expense.year_month).order_by(Expense.year_month.desc()).first()
        target_ym = (
            latest_row[0]
            if (latest_row and latest_row[0])
            else datetime.now().strftime("%Y-%m")
        )
        resolved_start = resolved_end = target_ym

    period_months_list = _get_month_range(resolved_start, resolved_end)
    period_months = len(period_months_list)
    prev_start, prev_end, _ = _get_prev_period_months(resolved_start, period_months)

    base_query = db.query(Expense)
    if owner and owner != "전체":
        base_query = base_query.filter(Expense.owner == owner)

    def _sum_period(s_ym: str, e_ym: str, excluded: bool) -> float:
        return float(
            base_query.filter(
                Expense.year_month >= s_ym,
                Expense.year_month <= e_ym,
                Expense.is_excluded == excluded,
            )
            .with_entities(func.coalesce(func.sum(Expense.amount), 0.0))
            .scalar()
            or 0.0
        )

    period_total = _sum_period(resolved_start, resolved_end, excluded=False)
    excluded_total = _sum_period(resolved_start, resolved_end, excluded=True)
    prev_period_total = _sum_period(prev_start, prev_end, excluded=False)

    monthly_average = (
        round(period_total / period_months, 2) if period_months > 0 else 0.0
    )
    prev_change_amount = float(period_total - prev_period_total)
    prev_change_rate = (
        round((prev_change_amount / prev_period_total) * 100, 2)
        if prev_period_total > 0
        else 0.0
    )

    trend_months = (
        period_months_list
        if is_explicit_period
        else _get_recent_months(resolved_end, 12)
    )
    trend_rows = (
        base_query.filter(
            Expense.year_month.in_(trend_months),
            Expense.is_excluded == False,
        )
        .with_entities(
            Expense.year_month,
            func.coalesce(func.sum(Expense.amount), 0.0).label("total_amount"),
        )
        .group_by(Expense.year_month)
        .all()
    )
    trend_map = {row[0]: float(row[1]) for row in trend_rows}
    monthly_trends = [
        MonthlyTrendItem(year_month=m, total_amount=trend_map.get(m, 0.0))
        for m in trend_months
    ]

    cat_rows = (
        base_query.filter(
            Expense.year_month >= resolved_start,
            Expense.year_month <= resolved_end,
            Expense.is_excluded == False,
        )
        .outerjoin(ExpenseCategory, Expense.category_id == ExpenseCategory.id)
        .with_entities(
            Expense.category_id,
            ExpenseCategory.name,
            ExpenseCategory.color,
            func.coalesce(func.sum(Expense.amount), 0.0).label("amount"),
        )
        .group_by(Expense.category_id, ExpenseCategory.name, ExpenseCategory.color)
        .order_by(func.sum(Expense.amount).desc())
        .all()
    )
    category_breakdown = [
        CategoryBreakdownItem(
            category_id=cat_id,
            category_name=cat_name or "미분류",
            color=cat_color or "#94A3B8",
            amount=float(amount),
            percentage=round((float(amount) / period_total) * 100, 1)
            if period_total > 0
            else 0.0,
        )
        for cat_id, cat_name, cat_color, amount in cat_rows
    ]

    pm_rows = (
        base_query.filter(
            Expense.year_month >= resolved_start,
            Expense.year_month <= resolved_end,
            Expense.is_excluded == False,
        )
        .outerjoin(PaymentMethod, Expense.payment_method_id == PaymentMethod.id)
        .with_entities(
            Expense.payment_method_id,
            PaymentMethod.alias,
            Expense.institution,
            Expense.owner,
            func.coalesce(func.sum(Expense.amount), 0.0).label("amount"),
        )
        .group_by(
            Expense.payment_method_id,
            PaymentMethod.alias,
            Expense.institution,
            Expense.owner,
        )
        .order_by(func.sum(Expense.amount).desc())
        .all()
    )
    payment_method_breakdown = [
        PaymentMethodBreakdownItem(
            payment_method_id=pm_id,
            alias=alias or f"{own} {inst}",
            institution=inst,
            owner=own,
            amount=float(amount),
            percentage=round((float(amount) / period_total) * 100, 1)
            if period_total > 0
            else 0.0,
        )
        for pm_id, alias, inst, own, amount in pm_rows
    ]

    return ExpenseStatsResponse(
        year_month=resolved_end,
        start_month=resolved_start,
        end_month=resolved_end,
        period_months=period_months,
        period_total=period_total,
        monthly_average=monthly_average,
        prev_period_total=prev_period_total,
        prev_period_change_amount=prev_change_amount,
        prev_period_change_rate=prev_change_rate,
        current_total=period_total,
        prev_total=prev_period_total,
        mom_change_amount=prev_change_amount,
        mom_change_rate=prev_change_rate,
        excluded_total=excluded_total,
        monthly_trends=monthly_trends,
        category_breakdown=category_breakdown,
        payment_method_breakdown=payment_method_breakdown,
    )


def bulk_delete_expenses(
    db: Session, ids: List[int]
) -> ExpenseBulkDeleteResponse:
    """다중 선택된 지출 내역 ID 목록을 원자적으로 일괄 삭제합니다."""
    if not ids:
        raise ExpenseValidationError("삭제할 지출 ID 목록(ids)이 비어있습니다.")

    deleted_count = (
        db.query(Expense)
        .filter(Expense.id.in_(ids))
        .delete(synchronize_session=False)
    )
    db.commit()
    return ExpenseBulkDeleteResponse(status="success", deleted_count=deleted_count)


def clear_expenses(
    db: Session,
    year_month: Optional[str],
    payment_method_id: Optional[int] = None,
    institution: Optional[str] = None,
    owner: Optional[str] = None,
) -> ExpenseClearResponse:
    """지정된 정산년월 및 필터 조건에 부합하는 지출 거래들을 일괄 삭제합니다."""
    if not year_month or not year_month.strip():
        raise ExpenseValidationError("기준 년월(year_month)은 필수 입력 항목입니다.")

    trimmed_ym = year_month.strip()
    if not re.match(r"^\d{4}-\d{2}$", trimmed_ym):
        raise ExpenseValidationError(
            "기준 년월(year_month)은 'YYYY-MM' 형식이어야 합니다."
        )

    try:
        datetime.strptime(trimmed_ym, "%Y-%m")
    except ValueError as exc:
        raise ExpenseValidationError("유효하지 않은 년월(year_month) 값입니다.") from exc

    query = db.query(Expense).filter(Expense.year_month == trimmed_ym)
    if payment_method_id is not None:
        query = query.filter(Expense.payment_method_id == payment_method_id)
    if institution:
        query = query.filter(Expense.institution == institution)
    if owner and owner != "전체":
        query = query.filter(Expense.owner == owner)

    deleted_count = query.delete(synchronize_session=False)
    db.commit()
    return ExpenseClearResponse(status="success", deleted_count=deleted_count)


def update_expense(
    db: Session, expense_id: int, payload: ExpenseUpdate
) -> ExpenseResponse:
    """단일 지출 내역의 필드를 인라인 수정합니다."""
    expense = (
        db.query(Expense)
        .options(
            joinedload(Expense.category),
            joinedload(Expense.payment_method),
        )
        .filter(Expense.id == expense_id)
        .first()
    )
    if not expense:
        raise ExpenseNotFoundError(
            f"ID가 {expense_id}인 지출 내역을 찾을 수 없습니다."
        )

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(expense, key, value)

    db.commit()
    db.refresh(expense)
    return _serialize_expense(expense)


def delete_expense(db: Session, expense_id: int) -> None:
    """단일 지출 내역을 삭제합니다."""
    expense = _get_or_raise(db, Expense, expense_id, "지출 내역")
    db.delete(expense)
    db.commit()
