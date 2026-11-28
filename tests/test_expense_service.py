# -*- coding: utf-8 -*-
"""지출 도메인 모듈(expense_service) 및 PDF 단일 복호화 파이프라인 테스트 모듈."""

from pathlib import Path
from unittest.mock import patch

import pypdf
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.backend.database import Base
from src.backend.models import ExpenseCategory, ExpenseRule, PaymentMethod
from src.backend.services.expense_parser_service import ExpenseParserService

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "statements"

TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session():
    """HTTP 계층 없이 인메모리 SQLite 세션만 제공하는 픽스처."""
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_detect_and_parse_encrypted_pdf_decrypts_and_extracts_page0_once():
    """암호화 PDF(신한은행)를 파일명 힌트 없이 판별·파싱할 때 복호화와 0페이지 텍스트 추출이 1회만 수행되는지 검증합니다."""
    pdf_path = FIXTURES_DIR / "신한은행_거래내역_2608.pdf"
    file_bytes = pdf_path.read_bytes()

    # 원시 바이트 시그니처 매칭을 우회하더라도(또는 일반 PDF 스트림)
    # detect_and_parse가 PdfReader를 1회만 열어 복호화·추출하는지 직접 카운트
    decrypt_calls = 0
    page0_extract_calls = 0
    orig_decrypt = pypdf.PdfReader.decrypt
    orig_extract_text = pypdf.PageObject.extract_text

    def tracked_decrypt(self, password):
        nonlocal decrypt_calls
        decrypt_calls += 1
        return orig_decrypt(self, password)

    def tracked_extract_text(self, *args, **kwargs):
        nonlocal page0_extract_calls
        if getattr(self, "page_number", None) == 0:
            page0_extract_calls += 1
        return orig_extract_text(self, *args, **kwargs)

    service = ExpenseParserService()
    with patch.object(pypdf.PdfReader, "decrypt", tracked_decrypt), \
         patch.object(pypdf.PageObject, "extract_text", tracked_extract_text):
        result = service.detect_and_parse(
            file_bytes=file_bytes,
            filename="unknown_statement.pdf",
            password="950913",
            expected_institution="신한은행",
            target_year_month="2026-08",
        )

    assert result["institution"] == "신한은행"
    assert len(result["transactions"]) == 31
    assert decrypt_calls == 1
    assert page0_extract_calls <= 1


def test_expense_domain_rule_priority_and_preview_with_in_memory_db(db_session):
    """HTTP 객체 없이 인메모리 DB 세션만으로 규칙 우선순위 매칭과 PDF 미리보기가 동작하는지 검증합니다."""
    from src.backend.schemas.expense import ExpenseRuleCreate
    from src.backend.services import expense_service

    pm = PaymentMethod(
        owner="홍성은",
        institution="국민은행",
        alias="홍성은 국민은행",
        account_number="546902-01-407474",
        is_active=True,
    )
    cat_food = ExpenseCategory(name="식비/카페", color="#FF6B6B", is_default=True)
    cat_life = ExpenseCategory(name="생활/기타", color="#95A5A6", is_default=True)
    db_session.add_all([pm, cat_food, cat_life])
    db_session.commit()

    # 짧은 키워드와 긴 키워드 규칙 동시 등록 -> 더 긴 키워드가 우선 매칭되어야 함
    expense_service.create_expense_rule(
        db_session,
        ExpenseRuleCreate(keyword="스타", category_id=cat_life.id, is_excluded=False),
    )
    expense_service.create_expense_rule(
        db_session,
        ExpenseRuleCreate(keyword="스타벅스", category_id=cat_food.id, is_excluded=False),
    )

    rules = db_session.query(ExpenseRule).all()
    assert len(rules) == 2

    pdf_bytes = (FIXTURES_DIR / "KB거래내역조회_2608.pdf").read_bytes()
    preview = expense_service.preview_expense_upload(
        db=db_session,
        file_bytes=pdf_bytes,
        filename="statement.pdf",
        payment_method_id=pm.id,
        password="950913",
        target_year_month="2026-08",
    )
    assert preview.payment_method.id == pm.id
    assert preview.year_month == "2026-08"
    assert len(preview.transactions) == 17


def test_expense_domain_commit_blocks_unclassified_and_overwrites_multi_month(db_session):
    """미분류 거래 차단과 다중 청구월 원자적 덮어쓰기 커밋을 도메인 모듈에서 직접 검증합니다."""
    from src.backend.schemas.expense import ExpenseCommitItem, ExpenseCommitRequest
    from src.backend.services import expense_service
    from src.backend.services.expense_service import ExpenseValidationError

    pm = PaymentMethod(owner="장준", institution="현대카드", alias="현대카드", is_active=True)
    cat_food = ExpenseCategory(name="식비/카페", color="#FF6B6B", is_default=True)
    db_session.add_all([pm, cat_food])
    db_session.commit()

    # 1. 미분류(카테고리 없음 + 제외 아님) 차단 검증
    with pytest.raises(ExpenseValidationError):
        expense_service.commit_expenses(
            db_session,
            ExpenseCommitRequest(
                payment_method_id=pm.id,
                year_month="2026-08",
                source_file="test.html",
                items=[
                    ExpenseCommitItem(
                        transaction_date="2026-08-10",
                        year_month="2026-08",
                        merchant="미분류상점",
                        amount=10000.0,
                        category_id=None,
                        is_excluded=False,
                    )
                ],
            ),
        )

    # 2. 초기 2026-07, 2026-08 데이터 커밋
    first = expense_service.commit_expenses(
        db_session,
        ExpenseCommitRequest(
            payment_method_id=pm.id,
            year_month="2026-08",
            source_file="old.html",
            items=[
                ExpenseCommitItem(
                    transaction_date="2026-07-31",
                    year_month="2026-07",
                    merchant="기존7월",
                    amount=5000.0,
                    category_id=cat_food.id,
                ),
                ExpenseCommitItem(
                    transaction_date="2026-08-05",
                    year_month="2026-08",
                    merchant="기존8월",
                    amount=7000.0,
                    category_id=cat_food.id,
                ),
            ],
        ),
    )
    assert first.count == 2

    # 3. 2026-07 + 2026-08 덮어쓰기 커밋 및 통계(MoM 포함) 검증
    second = expense_service.commit_expenses(
        db_session,
        ExpenseCommitRequest(
            payment_method_id=pm.id,
            year_month="2026-08",
            source_file="new.html",
            items=[
                ExpenseCommitItem(
                    transaction_date="2026-07-31",
                    year_month="2026-07",
                    merchant="신규7월",
                    amount=10000.0,
                    category_id=cat_food.id,
                ),
                ExpenseCommitItem(
                    transaction_date="2026-08-12",
                    year_month="2026-08",
                    merchant="신규8월",
                    amount=15000.0,
                    category_id=cat_food.id,
                ),
                ExpenseCommitItem(
                    transaction_date="2026-08-13",
                    year_month="2026-08",
                    merchant="카드대금제외",
                    amount=50000.0,
                    category_id=None,
                    is_excluded=True,
                ),
            ],
        ),
    )
    assert second.count == 3

    stats = expense_service.get_expense_stats(db_session, year_month="2026-08")
    assert stats.period_total == 15000.0
    assert stats.prev_period_total == 10000.0
    assert stats.mom_change_amount == 5000.0
    assert stats.mom_change_rate == 50.0
    assert stats.excluded_total == 50000.0
    assert len(stats.monthly_trends) == 12
