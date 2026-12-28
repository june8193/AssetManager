from sqlalchemy import create_engine, MetaData
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool
import os
from pathlib import Path

from .config import Settings, is_testing_env, resolve_app_env

# 프로젝트 루트 디렉토리 계산
BASE_DIR = Path(__file__).parent.parent.parent

IS_TESTING = is_testing_env()

def load_database_url():
    """통합 설정(Settings)에서 데이터베이스 URL을 로드합니다."""
    # 1. 테스트 환경(pytest)인 경우 워커별 격리된 In-memory DB 사용
    if IS_TESTING:
        worker_id = os.getenv("PYTEST_XDIST_WORKER", "master")
        if worker_id != "master":
            return f"sqlite:///file:{worker_id}?mode=memory&cache=shared"
        return "sqlite:///:memory:"

    # 1.5. 명시적 DB URL 환경변수(E2E 격리 등)가 지정된 경우 최우선 적용
    custom_db_url = os.getenv("ASSET_MANAGER_DB_URL")
    if custom_db_url:
        return custom_db_url

    # 2. 개발 환경(APP_ENV=development)인 경우 개발용 DB 사용
    if resolve_app_env() == "development":
        dev_db_path = BASE_DIR / "src" / "dev_assets.db"
        return f"sqlite:///{dev_db_path}"

    # 3. 기본값 설정 (운영용 DB)
    default_db_path = BASE_DIR / "src" / "assets.db"
    default_url = f"sqlite:///{default_db_path}"

    try:
        settings = Settings.load_from_toml()
        return settings.database.url or default_url
    except Exception as e:
        print(f"⚠️ 설정 파일 로드 중 오류 발생, 기본 DB 사용: {e}")
        return default_url

# 데이터베이스 URL 설정
SQLALCHEMY_DATABASE_URL = load_database_url()

# SQLAlchemy 엔진 및 세션 설정
engine_kwargs = {"connect_args": {"check_same_thread": False, "timeout": 30}}
if IS_TESTING:
    engine_kwargs["poolclass"] = StaticPool
    if "file:" in SQLALCHEMY_DATABASE_URL:
        engine_kwargs["connect_args"]["uri"] = True

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, **engine_kwargs
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 모델 정의를 위한 Base 클래스
# SQLite 배치 모드 및 제약조건 명시를 위한 네이밍 컨벤션
naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_`%(constraint_name)s`",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
metadata = MetaData(naming_convention=naming_convention)

Base = declarative_base(metadata=metadata)

def get_db():
    """요청 당 독립적인 DB 세션을 생성하고 닫는 제너레이터 함수입니다."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
