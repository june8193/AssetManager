# -*- coding: utf-8 -*-
"""지출(Expense) 관련 MCP 도구 함수 백엔드 도메인 직접 호출 통합 테스트 모듈입니다."""

import datetime
import pytest

from src.backend.models import ExpenseCategory
from src.backend.services import expense_service
from src.mcp.tools.expenses import (
    get_expense_categories,
    get_expense_summary,
    get_expenses,
)


# ==========================================
# get_expense_categories 테스트
# ==========================================

@pytest.mark.asyncio
async def test_get_expense_categories_success(mcp_backend_context, db_session):
    """지출 카테고리 목록 조회 성공 시 실제 백엔드 스키마 그대로 반환하는지 검증합니다."""
    db_session.add_all([
        ExpenseCategory(name="식비", color="#FF5733", is_default=True),
        ExpenseCategory(name="교통", color="#33FF57", is_default=False),
    ])
    db_session.commit()

    res = await get_expense_categories()

    assert "error" not in res
    assert "categories" in res
    names = {c["name"] for c in res["categories"]}
    assert {"식비", "교통"}.issubset(names)
    first = next(c for c in res["categories"] if c["name"] == "식비")
    assert set(["id", "name", "color", "is_default"]).issubset(first.keys())


@pytest.mark.asyncio
async def test_get_expense_categories_api_error(mcp_backend_context, monkeypatch):
    """지출 카테고리 조회 시 도메인 예외 발생 에러 응답 처리 테스트."""
    def _raise(_db):
        raise RuntimeError("Internal Server Error (500)")

    monkeypatch.setattr(expense_service, "list_expense_categories", _raise)

    res = await get_expense_categories()

    assert "error" in res
    assert "500" in res["error"]


@pytest.mark.asyncio
async def test_get_expense_categories_exception(mcp_backend_context, monkeypatch):
    """지출 카테고리 조회 중 예기치 않은 예외 발생 시 에러 딕셔너리 반환 테스트."""
    def _raise(_db):
        raise RuntimeError("DB 조회 실패")

    monkeypatch.setattr(expense_service, "list_expense_categories", _raise)

    res = await get_expense_categories()

    assert "error" in res
    assert "DB 조회 실패" in res["error"] or "오류" in res["error"]


# ==========================================
# get_expense_summary 테스트
# ==========================================

@pytest.mark.asyncio
async def test_get_expense_summary_default(mcp_backend_context, db_session, expense_builder):
    """매개변수 없이 get_expense_summary 호출 시 실제 stats 엔드포인트 스키마를 반환하는지 검증합니다."""
    cat = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
    db_session.add(cat)
    db_session.flush()
    pm = expense_builder.with_payment_method(owner="장준", institution="현대카드", alias="메인")
    expense_builder.with_expense(
        merchant="스타벅스",
        amount=6500.0,
        transaction_date=datetime.datetime.now().replace(hour=12, minute=0, second=0, microsecond=0),
        payment_method=pm,
        category=cat,
    )
    db_session.commit()

    res = await get_expense_summary()

    assert "error" not in res
    assert "start_month" in res
    assert "end_month" in res
    assert "current_total" in res
    assert "period_total" in res
    assert res["period_total"] >= 6500.0
    assert "monthly_trends" in res
    assert "category_breakdown" in res
    assert "payment_method_breakdown" in res


@pytest.mark.asyncio
async def test_get_expense_summary_with_params(mcp_backend_context, db_session, expense_builder):
    """기간 및 소유자 필터 전달 시 실제 백엔드 통계가 필터링되어 반환되는지 검증합니다."""
    cat = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
    db_session.add(cat)
    db_session.flush()
    pm_jang = expense_builder.with_payment_method(owner="장준", institution="현대카드", alias="장준카드")
    pm_other = expense_builder.with_payment_method(owner="가족", institution="신한카드", alias="가족카드")
    expense_builder.with_expense(
        merchant="식당A",
        amount=20000.0,
        transaction_date=datetime.datetime(2026, 8, 10, 12, 0),
        payment_method=pm_jang,
        category=cat,
    )
    expense_builder.with_expense(
        merchant="식당B",
        amount=50000.0,
        transaction_date=datetime.datetime(2026, 8, 11, 12, 0),
        payment_method=pm_other,
        category=cat,
    )
    db_session.commit()

    res = await get_expense_summary(
        year_month="2026-08",
        start_month="2026-01",
        end_month="2026-08",
        owner="장준",
    )

    assert "error" not in res
    assert res["period_total"] == 20000.0


@pytest.mark.asyncio
async def test_get_expense_summary_api_error(mcp_backend_context, monkeypatch):
    """지출 종합 통계 조회 시 도메인 예외 발생 에러 응답 처리 테스트."""
    def _raise(_db, **_kwargs):
        raise ValueError("Not Found (404)")

    monkeypatch.setattr(expense_service, "get_expense_stats", _raise)

    res = await get_expense_summary(year_month="2026-99")

    assert "error" in res
    assert "404" in res["error"]


@pytest.mark.asyncio
async def test_get_expense_summary_exception(mcp_backend_context, monkeypatch):
    """지출 종합 통계 조회 중 예기치 않은 예외 발생 시 에러 딕셔너리 반환 테스트."""
    def _raise(_db, **_kwargs):
        raise RuntimeError("통계 집계 실패")

    monkeypatch.setattr(expense_service, "get_expense_stats", _raise)

    res = await get_expense_summary()

    assert "error" in res
    assert "통계 집계 실패" in res["error"] or "오류" in res["error"]


# ==========================================
# get_expenses 테스트
# ==========================================

@pytest.mark.asyncio
async def test_get_expenses_default(mcp_backend_context, db_session, expense_builder):
    """기본 인자로 호출 시 실제 /api/expenses 응답(total_count, expenses)을 반환하는지 검증합니다."""
    cat = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
    db_session.add(cat)
    db_session.flush()
    pm = expense_builder.with_payment_method(owner="장준", institution="현대카드", alias="메인")
    expense_builder.with_expense(
        merchant="스타벅스",
        amount=6500.0,
        transaction_date=datetime.datetime(2026, 8, 5, 10, 0),
        payment_method=pm,
        category=cat,
    )
    expense_builder.with_expense(
        merchant="이마트",
        amount=45000.0,
        transaction_date=datetime.datetime(2026, 8, 6, 15, 0),
        payment_method=pm,
        category=cat,
    )
    db_session.commit()

    res = await get_expenses()

    assert res["total_count"] == 2
    assert len(res["expenses"]) == 2
    merchants = {e["merchant"] for e in res["expenses"]}
    assert merchants == {"스타벅스", "이마트"}


@pytest.mark.asyncio
async def test_get_expenses_with_all_filters(mcp_backend_context, db_session, expense_builder):
    """모든 필터 파라미터가 실제 백엔드 필터링과 일치하게 동작하는지 검증합니다."""
    cat_food = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
    cat_shop = ExpenseCategory(name="쇼핑", color="#4ECDC4", is_default=True)
    db_session.add_all([cat_food, cat_shop])
    db_session.flush()
    pm = expense_builder.with_payment_method(owner="장준", institution="현대카드", alias="메인")
    expense_builder.with_expense(
        merchant="스타벅스 카페",
        amount=5500.0,
        transaction_date=datetime.datetime(2026, 8, 10, 14, 0),
        payment_method=pm,
        category=cat_food,
    )
    expense_builder.with_expense(
        merchant="백화점",
        amount=100000.0,
        transaction_date=datetime.datetime(2026, 8, 12, 14, 0),
        payment_method=pm,
        category=cat_shop,
    )
    db_session.commit()

    res = await get_expenses(
        year_month="2026-08",
        start_month="2026-01",
        end_month="2026-08",
        owner="장준",
        category_id=cat_food.id,
        search="카페",
        limit=20,
        offset=0,
    )

    assert res["total_count"] == 1
    assert len(res["expenses"]) == 1
    assert res["expenses"][0]["merchant"] == "스타벅스 카페"


@pytest.mark.asyncio
async def test_get_expenses_category_name_direct_param(mcp_backend_context, db_session, expense_builder):
    """category_name 전달 시 백엔드 /api/expenses가 카테고리명으로 필터링하여 반환하는지 검증합니다."""
    cat_food = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
    cat_trans = ExpenseCategory(name="교통", color="#33FF57", is_default=True)
    db_session.add_all([cat_food, cat_trans])
    db_session.flush()
    pm = expense_builder.with_payment_method(owner="장준", institution="현대카드", alias="메인")
    expense_builder.with_expense(
        merchant="맥도날드",
        amount=8000.0,
        transaction_date=datetime.datetime(2026, 8, 15, 12, 0),
        payment_method=pm,
        category=cat_food,
    )
    expense_builder.with_expense(
        merchant="지하철",
        amount=1500.0,
        transaction_date=datetime.datetime(2026, 8, 15, 13, 0),
        payment_method=pm,
        category=cat_trans,
    )
    db_session.commit()

    res = await get_expenses(category_name="식비", year_month="2026-08")

    assert res["total_count"] == 1
    assert len(res["expenses"]) == 1
    assert res["expenses"][0]["merchant"] == "맥도날드"


@pytest.mark.asyncio
async def test_get_expenses_category_id_overrides_category_name(mcp_backend_context, db_session, expense_builder):
    """category_id와 category_name이 둘 다 주어지면 category_id 기준으로 조회하는지 검증합니다."""
    cat_food = ExpenseCategory(name="식비", color="#FF5733", is_default=True)
    cat_trans = ExpenseCategory(name="교통", color="#33FF57", is_default=True)
    db_session.add_all([cat_food, cat_trans])
    db_session.flush()
    pm = expense_builder.with_payment_method(owner="장준", institution="현대카드", alias="메인")
    expense_builder.with_expense(
        merchant="버스",
        amount=1500.0,
        transaction_date=datetime.datetime(2026, 8, 16, 9, 0),
        payment_method=pm,
        category=cat_trans,
    )
    db_session.commit()

    res = await get_expenses(category_name="식비", category_id=cat_trans.id)

    assert res["total_count"] == 1
    assert res["expenses"][0]["merchant"] == "버스"


@pytest.mark.asyncio
async def test_get_expenses_api_error(mcp_backend_context, monkeypatch):
    """지출 내역 조회 시 도메인 예외 발생 에러 응답 처리 테스트."""
    def _raise(_db, **_kwargs):
        raise RuntimeError("Internal Server Error (500)")

    monkeypatch.setattr(expense_service, "list_expenses", _raise)

    res = await get_expenses()

    assert "error" in res
    assert "500" in res["error"]


@pytest.mark.asyncio
async def test_get_expenses_exception(mcp_backend_context, monkeypatch):
    """지출 내역 조회 중 예기치 않은 예외 발생 시 에러 딕셔너리 반환 테스트."""
    def _raise(_db, **_kwargs):
        raise RuntimeError("네트워크 단절")

    monkeypatch.setattr(expense_service, "list_expenses", _raise)

    res = await get_expenses()

    assert "error" in res
    assert "네트워크 단절" in res["error"] or "오류" in res["error"]


# ==========================================
# MCP 서버 등록 테스트
# ==========================================

@pytest.mark.asyncio
async def test_expense_tools_registered_in_mcp():
    """get_expense_categories, get_expense_summary, get_expenses가 FastMCP 인스턴스에 정상 등록되었는지 검증합니다."""
    import src.mcp.main as mcp_main

    tools = await mcp_main.mcp._local_provider.list_tools()
    registered_tool_names = [t.name for t in tools]

    assert "get_expense_categories" in registered_tool_names, (
        "get_expense_categories 도구가 FastMCP 등록 도구 목록에 포함되어야 합니다."
    )
    assert "get_expense_summary" in registered_tool_names, (
        "get_expense_summary 도구가 FastMCP 등록 도구 목록에 포함되어야 합니다."
    )
    assert "get_expenses" in registered_tool_names, (
        "get_expenses 도구가 FastMCP 등록 도구 목록에 포함되어야 합니다."
    )
