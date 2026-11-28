# -*- coding: utf-8 -*-
"""격리된 E2E SQLite DB 및 FakeMarketAdapter 기반 백엔드 서버 기동 스크립트."""

import datetime
import os
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def _resolve_e2e_db_path() -> Path:
    """환경변수 또는 기본 격리 경로에서 E2E SQLite DB 파일 경로를 계산합니다."""
    db_url = os.environ.get("ASSET_MANAGER_DB_URL", "")
    if db_url.startswith("sqlite:///"):
        raw_path = db_url[len("sqlite:///"):]
        return Path(raw_path).resolve()
    default_path = ROOT_DIR / ".e2e" / "e2e_assets.db"
    os.environ["ASSET_MANAGER_DB_URL"] = f"sqlite:///{default_path}"
    return default_path


def _reset_sqlite_files(db_path: Path) -> None:
    """매 E2E 실행마다 격리 SQLite DB 파일을 깨끗하게 초기화합니다."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm", "-journal"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()


def _seed_e2e_database() -> None:
    """격리 E2E DB에 결정론적 기본 포트폴리오/환율/지출 카테고리 시드 데이터를 적재합니다."""
    from src.backend.database import SessionLocal, engine
    from src.backend.migrations import run_migrations
    from tests.builders import PortfolioScenarioBuilder, seed_expense_categories

    run_migrations(engine)

    with SessionLocal() as db:
        today = datetime.date.today()
        builder = PortfolioScenarioBuilder(db)
        builder.with_user("E2E사용자")
        account = builder.with_account(
            name="999-0001-01",
            provider="키움증권",
            alias="E2E 종합계좌",
            account_type="BROKERAGE",
        )
        krw_cash = builder.with_cash_asset("KRW")
        builder.with_cash_asset("USD")
        samsung = builder.with_asset(
            ticker="005930",
            name="삼성전자",
            major_category="주식",
            sub_category="코어(지수)",
            country="KR",
        )
        builder.with_exchange_rate(rate=1350.0, rate_date=today, currency="USD")
        builder.with_transaction(
            account=account,
            asset=krw_cash,
            tx_type="DEPOSIT",
            transaction_date=today,
            quantity=16_500_000.0,
            price=1.0,
            total_amount=16_500_000.0,
            currency="KRW",
            memo="E2E 초기 입금",
        )
        builder.with_transaction(
            account=account,
            asset=samsung,
            tx_type="BUY",
            transaction_date=today,
            quantity=100.0,
            price=65_000.0,
            total_amount=6_500_000.0,
            currency="KRW",
            memo="E2E 삼성전자 매수",
        )
        builder.commit()
        seed_expense_categories(db)


def main() -> None:
    """격리 E2E 백엔드 서버를 초기화하고 Uvicorn으로 실행합니다."""
    os.environ.setdefault("APP_ENV", "e2e")
    os.environ.setdefault("ASSET_MANAGER_MARKET_ADAPTER", "fake")
    db_path = _resolve_e2e_db_path()
    if "dev_assets.db" in str(db_path) or db_path.name == "assets.db":
        raise RuntimeError(f"안전 가드 위반: E2E DB 경로에 개발/운영 DB를 사용할 수 없습니다 ({db_path}).")

    _reset_sqlite_files(db_path)
    _seed_e2e_database()

    import uvicorn
    from src.backend.main import app

    port = int(os.environ.get("ASSET_MANAGER_BACKEND_PORT", "18000"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
