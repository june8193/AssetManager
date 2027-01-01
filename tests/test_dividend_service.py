# -*- coding: utf-8 -*-
import datetime
import pytest
from src.backend.models import Account, Asset, HistoricalPrice, Transaction
from src.backend.services.dividend_service import DividendService


@pytest.fixture(autouse=True)
def _seed_dividend_data(portfolio_builder):
    """배당 서비스 테스트용 계좌·환율·자산·종가·거래 기초 데이터를 시드합니다."""
    today = datetime.date.today()
    current_year = today.year
    jan_1 = datetime.date(current_year, 1, 1)

    portfolio_builder.with_user("테스트유저")
    acc_kr = portfolio_builder.with_account(name="111-222", provider="키움증권", alias="한국증권")
    acc_us = portfolio_builder.with_account(name="333-444", provider="키움증권", alias="미국증권")
    portfolio_builder.with_exchange_rate(rate=1350.0, rate_date=today, currency="USD")

    samsung = portfolio_builder.with_asset(ticker="005935", name="삼성전자우", major_category="주식", sub_category="알파(성장)", country="KR")
    schd = portfolio_builder.with_asset(ticker="SCHD", name="SCHD", major_category="주식", sub_category="코어(지수)", country="US")
    portfolio_builder.with_asset(ticker="999999", name="신규배당주", major_category="주식", sub_category="알파(성장)", country="KR")
    portfolio_builder.with_historical_price("005935", 58000.0, price_date=today)
    portfolio_builder.with_historical_price("SCHD", 28.0, price_date=today)

    portfolio_builder.with_transaction(
        account=acc_kr, asset=samsung, tx_type="INTEREST",
        transaction_date=max(jan_1, today - datetime.timedelta(days=90)),
        price=70000.0, total_amount=70000.0, currency="KRW", memo="키움 자동저장 (배당금)",
    )
    portfolio_builder.with_transaction(
        account=acc_kr, asset=samsung, tx_type="INTEREST",
        transaction_date=max(jan_1, today - datetime.timedelta(days=30)),
        price=70000.0, total_amount=70000.0, currency="KRW", memo="키움 자동저장 (배당금)",
    )
    portfolio_builder.with_transaction(
        account=acc_kr, asset=samsung, tx_type="INTEREST",
        transaction_date=datetime.date(current_year - 1, 12, 15),
        price=60000.0, total_amount=60000.0, currency="KRW", memo="작년 배당금",
    )
    portfolio_builder.with_transaction(
        account=acc_us, asset=schd, tx_type="INTEREST",
        transaction_date=max(jan_1, today - datetime.timedelta(days=60)),
        price=100.0, total_amount=100.0, currency="USD", memo="SCHD dividend",
    )
    portfolio_builder.with_transaction(
        account=acc_kr, asset=samsung, tx_type="BUY",
        transaction_date=datetime.date(current_year - 1, 1, 10),
        quantity=100.0, price=50000.0, total_amount=5000000.0, currency="KRW", memo="삼성전자우 매수",
    )
    portfolio_builder.with_transaction(
        account=acc_us, asset=schd, tx_type="BUY",
        transaction_date=datetime.date(current_year - 1, 1, 10),
        quantity=50.0, price=25.0, total_amount=1250.0, currency="USD", memo="SCHD 매수",
    )
    portfolio_builder.commit()

def test_get_dividend_summary(db_session):
    """배당 요약 및 시계열 추이 산출 로직 검증"""
    service = DividendService(db_session)
    summary = service.get_dividend_summary()

    # 요약 카드 검증
    # 삼성전자우 올해 14만원, SCHD 올해 $100 (* 1350 = 135,000원) => 올해 총 275,000원
    assert summary["ytd_krw"] == 275000.0
    # 작년 삼성 6만원 포함 총 누적 = 275,000 + 60,000 = 335,000원
    assert summary["total_krw"] == 335000.0
    assert "monthly_data" in summary
    assert "avg_yield" in summary
    assert 0 < summary["avg_yield"] < 100.0

def test_get_stock_dividend_analysis_ttm(db_session):
    """종목별 최근 12개월(TTM) 실수령 배당금 및 수량 기반 배당률 산출 검증"""
    service = DividendService(db_session)
    stocks = service.get_stock_dividend_analysis()

    sam = next(s for s in stocks if s["ticker"] == "005935")
    # 삼성전자우: 최근 1년(TTM) 수령액 = 올해 140,000원 (+ 작년 12월 60,000원은 오늘 기준 1년 이내면 포함)
    assert sam["quantity"] == 100.0
    assert sam["buy_price"] == 50000.0
    assert sam["current_price"] == 58000.0
    assert sam["ytd_amount"] == 140000.0
    assert "ttm_amount" in sam
    assert sam["ttm_amount"] >= 140000.0

    # 시가 배당률: (ttm_amount / (58,000 * 100)) * 100 -> 현실적인 2~5% 범위여야 함 (100% 미만)
    assert sam["yield_ttm_current"] < 100.0
    expected_yield = (sam["ttm_amount"] / (58000.0 * 100.0)) * 100
    assert pytest.approx(sam["yield_ttm_current"], 0.01) == round(expected_yield, 2)

    # 매수가 대비 배당률 (YoC): (ttm_amount / (50,000 * 100)) * 100
    expected_yoc = (sam["ttm_amount"] / (50000.0 * 100.0)) * 100
    assert pytest.approx(sam["yield_ttm_cost"], 0.01) == round(expected_yoc, 2)

    # SCHD (달러 자산):
    schd_stock = next(s for s in stocks if s["ticker"] == "SCHD")
    assert schd_stock["quantity"] == 50.0
    assert schd_stock["buy_price"] == 25.0
    assert schd_stock["current_price"] == 28.0
    assert schd_stock["ytd_amount"] == 100.0
    assert schd_stock["ttm_amount"] == 100.0
    # 시가 배당률: (100 / (28.0 * 50)) * 100 = 7.14%
    assert pytest.approx(schd_stock["yield_ttm_current"], 0.01) == 7.14
    # 매수가 배당률: (100 / (25.0 * 50)) * 100 = 8.00%
    assert pytest.approx(schd_stock["yield_ttm_cost"], 0.01) == 8.00

    # 신규배당주 (미보유, 배당실적 0):
    new_st = next(s for s in stocks if s["ticker"] == "999999")
    assert new_st["quantity"] == 0.0
    assert new_st["ttm_amount"] == 0.0
    assert new_st["yield_ttm_current"] == 0.0
    assert new_st["yield_ttm_cost"] == 0.0


def test_get_dividend_summary_with_tax(db_session):
    """배당세(TAX)가 존재할 때 세후 배당금 차감 집계를 검증합니다."""
    # SCHD에 대한 세금 13,500원 (USD 환율 1350 기준 10달러) 차감 적재
    today = datetime.date.today()
    current_year = today.year
    schd = db_session.query(Asset).filter(Asset.ticker == "SCHD").first()
    acc_us = db_session.query(Account).filter(Account.alias == "미국증권").first()

    tax_tx = Transaction(
        account_id=acc_us.id, asset_id=schd.id,
        transaction_date=max(datetime.date(current_year, 1, 1), today - datetime.timedelta(days=60)),
        type="TAX", quantity=0.0, price=0.0, total_amount=13500.0,
        currency="KRW", memo="SCHD 해외배당세출금"
    )
    db_session.add(tax_tx)
    db_session.commit()

    service = DividendService(db_session)
    summary = service.get_dividend_summary()

    # 세전 YTD = 275,000원, 세금 TAX = 13,500원 => 세후 YTD = 261,500원
    assert summary["ytd_krw"] == 261500.0
    # 세전 총 누적 = 335,000원, 세금 TAX = 13,500원 => 세후 총 누적 = 321,500원
    assert summary["total_krw"] == 321500.0
    # 평균 배당률도 음수가 아닌 양수여야 함
    assert summary["avg_yield"] > 0

    # 종목별 배당 분석에서 SCHD의 TTM 배당금이 세금(13,500 KRW / 1350 = 10 USD)이 차감된 90 USD여야 함
    stocks = service.get_stock_dividend_analysis()
    schd_stock = next(s for s in stocks if s["ticker"] == "SCHD")
    assert schd_stock["ttm_amount"] == 90.0
    assert schd_stock["ytd_amount"] == 90.0
    # 시가 배당률: (90 / (28.0 * 50)) * 100 = 6.43%
    assert pytest.approx(schd_stock["yield_ttm_current"], 0.01) == 6.43
    # 매수가 배당률: (90 / (25.0 * 50)) * 100 = 7.20%
    assert pytest.approx(schd_stock["yield_ttm_cost"], 0.01) == 7.20

def test_get_dividend_summary_ignores_cash_tax_and_interest(db_session):
    """현금 예수금(KRW, USD)에 부과된 일반 양도소득세 출금(TAX) 및 단순 예수금 이자는 배당 분석에서 제외됨을 검증합니다."""
    today = datetime.date.today()
    current_year = today.year
    jan_1 = datetime.date(current_year, 1, 1)
    krw_cash = Asset(name="원화예수금", ticker="KRW", major_category="현금", sub_category="원화예수금", country="KR")
    usd_cash = Asset(name="달러예수금", ticker="USD", major_category="현금", sub_category="달러예수금", country="US")
    db_session.add_all([krw_cash, usd_cash])
    db_session.commit()

    acc_kr = db_session.query(Account).filter(Account.alias == "한국증권").first()

    # 거액의 양도소득세 납부 내역 (예: 3,437,460원)
    cash_tax_tx = Transaction(
        account_id=acc_kr.id, asset_id=krw_cash.id,
        transaction_date=max(jan_1, today - datetime.timedelta(days=45)),
        type="TAX", quantity=1.0, price=3437460.0, total_amount=3437460.0,
        currency="KRW", memo="양도소득세 출금"
    )
    # 예수금 단순 이자 (예: 66원)
    cash_interest_tx = Transaction(
        account_id=acc_kr.id, asset_id=krw_cash.id,
        transaction_date=max(jan_1, today - datetime.timedelta(days=45)),
        type="INTEREST", quantity=1.0, price=66.0, total_amount=66.0,
        currency="KRW", memo="예탁금 이용료 이자"
    )
    db_session.add_all([cash_tax_tx, cash_interest_tx])
    db_session.commit()

    service = DividendService(db_session)
    summary = service.get_dividend_summary()

    # 현금 예수금 세금 343만원이 차감되어 음수가 되지 않고, 투자 자산 배당금(275,000원)만 집계되어야 함
    assert summary["ytd_krw"] == 275000.0
    assert summary["total_krw"] == 335000.0

    # 종목별 배당 분석 목록에도 현금(KRW, USD)은 포함되지 않아야 함
    stocks = service.get_stock_dividend_analysis()
    tickers = [s["ticker"] for s in stocks]
    assert "KRW" not in tickers
    assert "USD" not in tickers


def test_convert_currency_helper():
    """_convert_currency 정적 메서드의 통화 환산 동작을 검증합니다."""
    # 동일 통화
    assert DividendService._convert_currency(100.0, "USD", "USD", 1400.0) == 100.0
    assert DividendService._convert_currency(10000.0, "KRW", "KRW", 1400.0) == 10000.0

    # USD -> KRW
    assert DividendService._convert_currency(10.0, "USD", "KRW", 1400.0) == 14000.0

    # KRW -> USD
    assert DividendService._convert_currency(14000.0, "KRW", "USD", 1400.0) == 10.0
    # 환율이 0 이하일 때
    assert DividendService._convert_currency(14000.0, "KRW", "USD", 0.0) == 0.0


def test_mixed_currency_dividend_and_tax_detailed(db_session):
    """미국 배당주에 원화 세금이 부과된 경우와 한국 배당주에 원화 세금이 부과된 경우의 정확한 실효 배당률을 검증합니다."""
    today = datetime.date.today()
    current_year = today.year
    tx_div_date = max(datetime.date(current_year, 1, 1), today - datetime.timedelta(days=10))
    tx_buy_date = today - datetime.timedelta(days=30)

    # 1. 미국 배당주 O (Realty Income)
    realty = Asset(name="Realty Income", ticker="O", major_category="주식", sub_category="알파(성장)", country="US")
    # 2. 한국 배당주 배당맥스
    kr_div = Asset(name="맥쿼리인프라", ticker="088980", major_category="주식", sub_category="알파(성장)", country="KR")
    db_session.add_all([realty, kr_div])
    db_session.commit()

    acc_us = db_session.query(Account).filter(Account.alias == "미국증권").first()
    acc_kr = db_session.query(Account).filter(Account.alias == "한국증권").first()

    # O 매수: 100주, 단가 50 USD, 현재가 60 USD
    tx_buy_o = Transaction(
        account_id=acc_us.id, asset_id=realty.id,
        transaction_date=tx_buy_date,
        type="BUY", quantity=100.0, price=50.0, total_amount=5000.0, currency="USD"
    )
    # O 배당: 100 USD (INTEREST), 세금 13,500 KRW (TAX) -> 환율 1350 기준 10 USD 세금
    tx_div_o = Transaction(
        account_id=acc_us.id, asset_id=realty.id,
        transaction_date=tx_div_date,
        type="INTEREST", quantity=0.0, price=0.0, total_amount=100.0, currency="USD"
    )
    tx_tax_o = Transaction(
        account_id=acc_us.id, asset_id=realty.id,
        transaction_date=tx_div_date,
        type="TAX", quantity=0.0, price=0.0, total_amount=13500.0, currency="KRW"
    )
    # 현재가 등록 (60 USD)
    hp_o = HistoricalPrice(ticker="O", price_date=today, close_price=60.0)

    # 맥쿼리 매수: 100주, 단가 10,000 KRW, 현재가 12,000 KRW
    tx_buy_kr = Transaction(
        account_id=acc_kr.id, asset_id=kr_div.id,
        transaction_date=tx_buy_date,
        type="BUY", quantity=100.0, price=10000.0, total_amount=1000000.0, currency="KRW"
    )
    # 맥쿼리 배당: 50,000 KRW (INTEREST), 세금 7,700 KRW (TAX)
    tx_div_kr = Transaction(
        account_id=acc_kr.id, asset_id=kr_div.id,
        transaction_date=tx_div_date,
        type="INTEREST", quantity=0.0, price=0.0, total_amount=50000.0, currency="KRW"
    )
    tx_tax_kr = Transaction(
        account_id=acc_kr.id, asset_id=kr_div.id,
        transaction_date=tx_div_date,
        type="TAX", quantity=0.0, price=0.0, total_amount=7700.0, currency="KRW"
    )
    hp_kr = HistoricalPrice(ticker="088980", price_date=today, close_price=12000.0)

    db_session.add_all([tx_buy_o, tx_div_o, tx_tax_o, hp_o, tx_buy_kr, tx_div_kr, tx_tax_kr, hp_kr])
    db_session.commit()

    service = DividendService(db_session)
    stocks = service.get_stock_dividend_analysis()

    o_stat = next(s for s in stocks if s["ticker"] == "O")
    # O의 실효 TTM 배당금 = 100 USD - (13,500 KRW / 1350 = 10 USD) = 90 USD
    assert o_stat["currency"] == "USD"
    assert o_stat["ttm_amount"] == 90.0
    # 시가배당률: (90 / (60 * 100)) * 100 = 1.5%
    assert pytest.approx(o_stat["yield_ttm_current"], 0.01) == 1.50
    # 매수가배당률: (90 / (50 * 100)) * 100 = 1.8%
    assert pytest.approx(o_stat["yield_ttm_cost"], 0.01) == 1.80

    kr_stat = next(s for s in stocks if s["ticker"] == "088980")
    # 맥쿼리의 실효 TTM 배당금 = 50,000 KRW - 7,700 KRW = 42,300 KRW
    assert kr_stat["currency"] == "KRW"
    assert kr_stat["ttm_amount"] == 42300.0
    # 시가배당률: (42300 / (12000 * 100)) * 100 = 3.525% => 3.53%
    assert pytest.approx(kr_stat["yield_ttm_current"], 0.01) == 3.53


