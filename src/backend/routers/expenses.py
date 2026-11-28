# -*- coding: utf-8 -*-
"""지출 모니터링 HTTP API 라우터(얇은 입출력 변환 어댑터) 모듈입니다."""

from typing import Callable, List, Optional, TypeVar

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.expense import (
    ExpenseBulkDeleteRequest,
    ExpenseBulkDeleteResponse,
    ExpenseCategoryCreate,
    ExpenseCategoryResponse,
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
    PaymentMethodCreate,
    PaymentMethodResponse,
    PaymentMethodUpdate,
)
from ..services import expense_service
from ..services.expense_service import (
    ExpenseConflictError,
    ExpenseDomainError,
    ExpenseNotFoundError,
    ExpensePersistenceError,
    ExpenseValidationError,
)

router = APIRouter(
    prefix="/api/expenses",
    tags=["expenses"],
)

_T = TypeVar("_T")


def _call_domain(
    fn: Callable[..., _T],
    *args,
    conflict_status: int = status.HTTP_409_CONFLICT,
    **kwargs,
) -> _T:
    """도메인 서비스 호출 시 발생하는 도메인 예외를 HTTPException으로 변환합니다."""
    try:
        return fn(*args, **kwargs)
    except ExpenseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ExpenseValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ExpenseConflictError as exc:
        raise HTTPException(status_code=conflict_status, detail=str(exc)) from exc
    except ExpensePersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc
    except ExpenseDomainError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


# ==========================================
# 결제수단 (Payment Methods) 엔드포인트
# ==========================================


@router.get("/payment-methods", response_model=List[PaymentMethodResponse])
def get_payment_methods(
    owner: Optional[str] = Query(None, description="소유주 필터 (예: '장준', '성은')"),
    is_active: Optional[bool] = Query(None, description="활성 여부 필터"),
    db: Session = Depends(get_db),
):
    """등록된 결제수단 목록을 조회합니다."""
    return _call_domain(expense_service.list_payment_methods, db, owner=owner, is_active=is_active)


@router.post("/payment-methods", response_model=PaymentMethodResponse, status_code=status.HTTP_201_CREATED)
def create_payment_method(
    payload: PaymentMethodCreate,
    db: Session = Depends(get_db),
):
    """새로운 결제수단을 등록합니다."""
    return _call_domain(expense_service.create_payment_method, db, payload)


@router.put("/payment-methods/{method_id}", response_model=PaymentMethodResponse)
def update_payment_method(
    method_id: int,
    payload: PaymentMethodUpdate,
    db: Session = Depends(get_db),
):
    """기존 결제수단 정보를 수정합니다."""
    return _call_domain(expense_service.update_payment_method, db, method_id, payload)


@router.delete("/payment-methods/{method_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_payment_method(
    method_id: int,
    db: Session = Depends(get_db),
):
    """결제수단을 삭제합니다."""
    _call_domain(expense_service.delete_payment_method, db, method_id)
    return None


# ==========================================
# 지출 카테고리 (Expense Categories) 엔드포인트
# ==========================================


@router.get("/categories", response_model=List[ExpenseCategoryResponse])
def get_expense_categories(db: Session = Depends(get_db)):
    """등록된 지출 카테고리 목록을 조회합니다."""
    return _call_domain(expense_service.list_expense_categories, db)


@router.post("/categories", response_model=ExpenseCategoryResponse, status_code=status.HTTP_201_CREATED)
def create_expense_category(
    payload: ExpenseCategoryCreate,
    db: Session = Depends(get_db),
):
    """새로운 지출 카테고리를 등록합니다."""
    return _call_domain(
        expense_service.create_expense_category,
        db,
        payload,
        conflict_status=status.HTTP_400_BAD_REQUEST,
    )


@router.put("/categories/{category_id}", response_model=ExpenseCategoryResponse)
def update_expense_category(
    category_id: int,
    payload: ExpenseCategoryUpdate,
    db: Session = Depends(get_db),
):
    """기존 지출 카테고리 정보를 수정합니다."""
    return _call_domain(
        expense_service.update_expense_category,
        db,
        category_id,
        payload,
        conflict_status=status.HTTP_400_BAD_REQUEST,
    )


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense_category(
    category_id: int,
    db: Session = Depends(get_db),
):
    """지출 카테고리를 삭제합니다."""
    _call_domain(expense_service.delete_expense_category, db, category_id)
    return None


# ==========================================
# 지출 자동분류 규칙 (Expense Rules) 엔드포인트
# ==========================================


@router.get("/rules", response_model=List[ExpenseRuleResponse])
def get_expense_rules(db: Session = Depends(get_db)):
    """등록된 모든 지출 자동분류 규칙 목록을 조회합니다."""
    return _call_domain(expense_service.list_expense_rules, db)


@router.post("/rules", response_model=ExpenseRuleResponse, status_code=status.HTTP_201_CREATED)
def create_expense_rule(
    payload: ExpenseRuleCreate,
    db: Session = Depends(get_db),
):
    """새로운 지출 자동분류 규칙을 등록합니다."""
    return _call_domain(expense_service.create_expense_rule, db, payload)


@router.put("/rules/{rule_id}", response_model=ExpenseRuleResponse)
def update_expense_rule(
    rule_id: int,
    payload: ExpenseRuleUpdate,
    db: Session = Depends(get_db),
):
    """기존 지출 자동분류 규칙을 수정합니다."""
    return _call_domain(expense_service.update_expense_rule, db, rule_id, payload)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense_rule(
    rule_id: int,
    db: Session = Depends(get_db),
):
    """지출 자동분류 규칙을 삭제합니다."""
    _call_domain(expense_service.delete_expense_rule, db, rule_id)
    return None


# ==========================================
# 명세서 업로드 미리보기 및 커밋 엔드포인트
# ==========================================


@router.post("/upload-preview", response_model=ExpenseUploadPreviewResponse)
async def upload_expense_preview(
    file: UploadFile = File(..., description="업로드할 명세서 파일 (HTML, XLSX 또는 PDF)"),
    password: Optional[str] = Form(None, description="일회성 복호화 비밀번호 (암호화된 명세서의 경우 필수, 미입력 시 비밀번호 없이 시도)"),
    payment_method_id: int = Form(..., description="결제수단 ID (필수)"),
    target_year_month: Optional[str] = Form(None, description="업로드 대상 연월 (예: '2026-08', 미지정 시 파일 기준 연월)"),
    db: Session = Depends(get_db),
):
    """명세서 파일을 업로드받아 복호화 및 파싱한 후 거래 미리보기 데이터를 반환합니다."""
    file_bytes = await file.read()
    filename = file.filename or ""
    return _call_domain(
        expense_service.preview_expense_upload,
        db=db,
        file_bytes=file_bytes,
        filename=filename,
        payment_method_id=payment_method_id,
        password=password,
        target_year_month=target_year_month,
    )


@router.post("/commit", response_model=ExpenseCommitResponse)
@router.post("/batch-commit", response_model=ExpenseCommitResponse)
def commit_expenses(
    payload: ExpenseCommitRequest,
    db: Session = Depends(get_db),
):
    """검토 완료된 지출 거래들을 DB에 확정 적재합니다."""
    return _call_domain(expense_service.commit_expenses, db, payload)


# ==========================================
# 지출 원장 및 대시보드 통계 엔드포인트
# ==========================================


@router.get("", response_model=ExpenseListResponse)
def get_expenses(
    start_month: Optional[str] = Query(None, description="조회 시작년월 (YYYY-MM)"),
    end_month: Optional[str] = Query(None, description="조회 종료년월 (YYYY-MM)"),
    year_month: Optional[str] = Query(None, description="단일 정산년월 필터 (예: '2026-08')"),
    owner: Optional[str] = Query(None, description="소유주 필터 (예: '장준', '성은')"),
    category_id: Optional[int] = Query(None, description="카테고리 ID 필터"),
    category_name: Optional[str] = Query(None, description="카테고리명 필터 (category_id 지정 시 무시)"),
    payment_method_id: Optional[int] = Query(None, description="결제수단 ID 필터"),
    institution: Optional[str] = Query(None, description="금융기관 필터 (예: '현대카드')"),
    is_excluded: Optional[bool] = Query(None, description="통계 제외 여부 필터"),
    search: Optional[str] = Query(None, description="검색어 (가맹점명 또는 메모)"),
    limit: int = Query(100, ge=1, le=200, description="조회 건수 (기본 100, 최대 200)"),
    offset: int = Query(0, ge=0, description="페이징 오프셋 (기본 0)"),
    db: Session = Depends(get_db),
):
    """다양한 조건으로 지출 거래 내역 목록과 전체 매칭 건수를 페이징 조회합니다."""
    return _call_domain(
        expense_service.list_expenses,
        db=db,
        start_month=start_month,
        end_month=end_month,
        year_month=year_month,
        owner=owner,
        category_id=category_id,
        category_name=category_name,
        payment_method_id=payment_method_id,
        institution=institution,
        is_excluded=is_excluded,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.get("/stats", response_model=ExpenseStatsResponse)
@router.get("/summary", response_model=ExpenseStatsResponse)
def get_expense_stats(
    start_month: Optional[str] = Query(None, description="조회 시작년월 (YYYY-MM)"),
    end_month: Optional[str] = Query(None, description="조회 종료년월 (YYYY-MM)"),
    year_month: Optional[str] = Query(None, description="기준년월 (단일월 호환용)"),
    owner: Optional[str] = Query(None, description="소유주 필터 ('전체' 또는 None 지정 시 전체)"),
    db: Session = Depends(get_db),
):
    """대시보드 KPI 카드, 월별 추이, 카테고리 및 결제수단 비중 집계 통계를 반환합니다."""
    return _call_domain(
        expense_service.get_expense_stats,
        db=db,
        start_month=start_month,
        end_month=end_month,
        year_month=year_month,
        owner=owner,
    )


# ==========================================
# 지출 거래 내역 일괄 삭제 (Bulk Delete & Clear)
# ==========================================


@router.post("/bulk-delete", response_model=ExpenseBulkDeleteResponse)
def bulk_delete_expenses(
    payload: ExpenseBulkDeleteRequest,
    db: Session = Depends(get_db),
):
    """다중 선택된 지출 내역 ID 목록을 전달받아 원자적으로 일괄 삭제합니다."""
    return _call_domain(expense_service.bulk_delete_expenses, db, payload.ids)


@router.delete("/clear", response_model=ExpenseClearResponse)
def clear_expenses(
    year_month: Optional[str] = Query(None, description="기준 정산년월 (YYYY-MM, 필수)"),
    payment_method_id: Optional[int] = Query(None, description="결제수단 ID 필터"),
    institution: Optional[str] = Query(None, description="금융기관명 필터"),
    owner: Optional[str] = Query(None, description="소유주 필터"),
    db: Session = Depends(get_db),
):
    """지정된 정산년월 및 필터 조건에 부합하는 지출 거래들을 일괄 삭제합니다."""
    return _call_domain(
        expense_service.clear_expenses,
        db=db,
        year_month=year_month,
        payment_method_id=payment_method_id,
        institution=institution,
        owner=owner,
    )


@router.put("/{expense_id:int}", response_model=ExpenseResponse)
@router.patch("/{expense_id:int}", response_model=ExpenseResponse)
def update_expense(
    expense_id: int,
    payload: ExpenseUpdate,
    db: Session = Depends(get_db),
):
    """단일 지출 내역의 필드를 인라인 수정합니다."""
    return _call_domain(expense_service.update_expense, db, expense_id, payload)


@router.delete("/{expense_id:int}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(
    expense_id: int,
    db: Session = Depends(get_db),
):
    """단일 지출 내역을 삭제합니다."""
    _call_domain(expense_service.delete_expense, db, expense_id)
    return None
