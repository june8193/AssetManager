# -*- coding: utf-8 -*-
"""애플리케이션 전역 설정 관리 모듈입니다.

settings.toml 파일과 환경 변수를 통합하여 텔레그램, 네이버 API, DB 등의 설정을 로드하고 제공합니다.
"""

from dataclasses import dataclass, field
import os
from pathlib import Path
import sys
import tomllib
from typing import Any, Literal


PROJECT_ROOT = Path(__file__).resolve().parents[2]
AppEnv = Literal["production", "development", "e2e", "pytest"]


def is_testing_env() -> bool:
    """현재 실행 환경이 pytest 테스트 환경인지 확인합니다.

    Returns:
        pytest 실행 중이거나 PYTEST_CURRENT_TEST 환경변수가 존재하면 True
    """
    return "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST") is not None


def _read_app_env_raw() -> str:
    """APP_ENV 환경변수를 공백 제거·소문자 형태로 반환합니다."""
    return os.environ.get("APP_ENV", "").strip().lower()


def is_explicit_production_env() -> bool:
    """APP_ENV 환경변수가 명시적으로 'production'으로 설정되었는지 반환합니다."""
    return _read_app_env_raw() == "production"


def resolve_app_env() -> AppEnv:
    """현재 애플리케이션 실행 환경을 판별합니다.

    APP_ENV 환경변수가 명시되지 않은 경우 pytest 실행 중이면 'pytest',
    그 외에는 Fail-Closed 보장을 위해 'production'으로 간주합니다.

    Returns:
        'production', 'development', 'e2e', 'pytest' 중 하나
    """
    app_env = _read_app_env_raw()
    if app_env in ("production", "development", "e2e"):
        return app_env
    if is_testing_env():
        return "pytest"
    return "production"


def resolve_settings_path(filepath: str | Path | None = None) -> Path:
    """활성화된 settings.toml 파일 경로를 해석합니다.

    Args:
        filepath: 명시적 설정 파일 경로. 생략 시 SETTINGS_PATH 환경변수 또는 프로젝트 루트 settings.toml 사용

    Returns:
        해석된 설정 파일 Path 객체
    """
    if filepath is not None:
        return Path(filepath)
    env_path = os.getenv("SETTINGS_PATH")
    if env_path:
        return Path(env_path)
    return PROJECT_ROOT / "settings.toml"


@dataclass
class TelegramConfig:
    """텔레그램 봇 설정 정보를 저장하는 데이터 클래스입니다."""

    bot_token: str = ""
    allowed_user_ids: list[int] = field(default_factory=list)
    enabled: bool = False
    storage_dir: str = "./storage"

    def __post_init__(self) -> None:
        """allowed_user_ids 항목을 정수형으로 정규화하고 storage_dir 경로의 공백과 따옴표를 정규화합니다."""
        normalized: list[int] = []
        for uid in self.allowed_user_ids:
            try:
                normalized.append(int(uid))
            except (ValueError, TypeError):
                continue
        self.allowed_user_ids = normalized

        if self.storage_dir:
            self.storage_dir = self.storage_dir.strip().strip("'\"")


    def is_user_allowed(self, user_id: int | str) -> bool:
        """주어진 사용자 ID가 허용 목록에 포함되어 있는지 검사합니다.

        Args:
            user_id: 텔레그램 사용자 ID (정수 또는 숫자 문자열)

        Returns:
            허용 목록에 존재하면 True, 그렇지 않으면 False
        """
        try:
            target_id = int(user_id)
        except (ValueError, TypeError):
            return False
        return target_id in self.allowed_user_ids


@dataclass
class NaverConfig:
    """네이버 검색 API 인증 정보를 저장하는 데이터 클래스입니다."""

    client_id: str = ""
    client_secret: str = ""


def normalize_email(email: str) -> str:
    """이메일 문자열을 소문자 및 앞뒤 공백 제거 형태로 정규화합니다.

    Args:
        email: 원본 이메일 문자열

    Returns:
        정규화된 이메일 문자열
    """
    return email.strip().lower()


def _normalize_email_list(raw_emails: list[Any] | str | None) -> list[str]:
    """이메일 목록 또는 쉼표 구분 문자열을 중복 제거된 정규화 리스트로 변환합니다.

    Args:
        raw_emails: 문자열 리스트 또는 쉼표 구분 문자열

    Returns:
        정규화된 이메일 문자열 리스트
    """
    if raw_emails is None:
        return []
    items = raw_emails.split(",") if isinstance(raw_emails, str) else raw_emails
    if not isinstance(items, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            continue
        cleaned = normalize_email(item)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def _parse_bool(value: Any, default: bool) -> bool:
    """불리언 또는 문자열 표현을 bool 값으로 변환합니다."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "t", "yes", "y")
    return default


@dataclass
class AuthConfig:
    """Google OAuth, 세션 쿠키, 화이트리스트 및 MCP API Key 설정 데이터 클래스입니다."""

    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    session_cookie_name: str = "assetmanager_session"
    session_ttl_days: int = 180
    session_cookie_secure: bool = True
    oauth_state_secret: str = ""
    admin_emails: list[str] = field(default_factory=list)
    viewer_emails: list[str] = field(default_factory=list)
    mcp_api_key: str = ""
    dev_auth_bypass: bool = False
    public_base_url: str = ""

    def __post_init__(self) -> None:
        """이메일 목록과 쿠키·TTL 설정값을 정규화합니다."""
        self.admin_emails = _normalize_email_list(self.admin_emails)
        self.viewer_emails = _normalize_email_list(self.viewer_emails)
        self.session_cookie_name = (self.session_cookie_name or "assetmanager_session").strip()
        try:
            self.session_ttl_days = max(1, int(self.session_ttl_days))
        except (ValueError, TypeError):
            self.session_ttl_days = 180
        self.session_cookie_secure = _parse_bool(self.session_cookie_secure, True)
        self.dev_auth_bypass = _parse_bool(self.dev_auth_bypass, False)
        self.public_base_url = (self.public_base_url or "").strip()

    def resolve_role(self, email: str | None) -> Literal["admin", "viewer"] | None:
        """이메일 주소를 기반으로 현재 화이트리스트상의 역할을 판정합니다.

        동일 이메일이 admin_emails와 viewer_emails에 모두 존재하면 admin을 우선합니다.

        Args:
            email: 판정할 사용자 이메일

        Returns:
            'admin', 'viewer' 또는 화이트리스트 미포함 시 None
        """
        if not email or not isinstance(email, str):
            return None
        normalized = normalize_email(email)
        if not normalized:
            return None
        if normalized in self.admin_emails:
            return "admin"
        if normalized in self.viewer_emails:
            return "viewer"
        return None

    def is_production_configured(self) -> bool:
        """운영 환경(Fail-Closed)에서 요구되는 OAuth 및 화이트리스트 필수 설정 완비 여부를 반환합니다.

        Returns:
            필수 OAuth 4개 항목과 최소 1개 이상의 화이트리스트 이메일이 존재하면 True
        """
        has_oauth = all([
            bool(self.google_client_id.strip()),
            bool(self.google_client_secret.strip()),
            bool(self.google_redirect_uri.strip()),
            bool(self.oauth_state_secret.strip()),
        ])
        has_whitelist = bool(self.admin_emails or self.viewer_emails)
        return has_oauth and has_whitelist


@dataclass
class ExpensesConfig:
    """지출 관리 설정 정보를 저장하는 데이터 클래스입니다."""

    pass


@dataclass
class AccountConfig:
    """증권사 계좌 연동 설정 정보를 저장하는 데이터 클래스입니다."""

    broker: str = ""
    account: str = ""
    app_key: str = ""
    secret_key: str = ""


@dataclass
class DatabaseConfig:
    """데이터베이스 연결 설정 데이터 클래스입니다."""

    url: str = "sqlite:///./src/assets.db"

    def get_sqlite_path(self, project_root: Path | None = None) -> Path | None:
        """SQLite 파일 기반 URL에서 실제 파일 경로를 추출합니다.

        Args:
            project_root: 상대 경로 해석 기준 루트 디렉토리 (생략 시 PROJECT_ROOT 사용)

        Returns:
            파일 기반 SQLite 경로(Path). 메모리 DB이거나 SQLite가 아니면 None
        """
        if not self.url or not self.url.startswith("sqlite:///"):
            return None
        raw_path = self.url[len("sqlite:///"):]
        if not raw_path or raw_path == ":memory:" or raw_path.startswith("file:") or "mode=memory" in raw_path:
            return None
        parsed = Path(raw_path)
        if parsed.is_absolute():
            return parsed
        root = project_root or PROJECT_ROOT
        return (root / parsed).resolve()


@dataclass
class BackupConfig:
    """데이터베이스 백업 설정 데이터 클래스입니다."""

    interval_hours: int = 24
    path: str = "./backups"
    max_files: int = 7


@dataclass
class RebalancingAlertStageConfig:
    """동적 리밸런싱 공포 단계별 임계값 설정 데이터 클래스입니다."""

    stage: int
    name: str
    mdd_threshold: float
    vix_threshold: float
    target_stock_ratio: float


def default_rebalancing_alert_stages() -> list[RebalancingAlertStageConfig]:
    """투자 원칙 정본 기본 공포 1~3단계 설정 목록을 반환합니다."""
    return [
        RebalancingAlertStageConfig(
            stage=1,
            name="조정장",
            mdd_threshold=-9.5,
            vix_threshold=20.0,
            target_stock_ratio=80.0,
        ),
        RebalancingAlertStageConfig(
            stage=2,
            name="약세장",
            mdd_threshold=-19.0,
            vix_threshold=30.0,
            target_stock_ratio=90.0,
        ),
        RebalancingAlertStageConfig(
            stage=3,
            name="패닉/위기",
            mdd_threshold=-29.0,
            vix_threshold=40.0,
            target_stock_ratio=95.0,
        ),
    ]


@dataclass
class RebalancingAlertConfig:
    """동적 리밸런싱 신호 감시 및 텔레그램 알림 설정 데이터 클래스입니다."""

    enabled: bool = True
    check_time: str = "07:30"
    vix_lookback_days: int = 20
    confirm_days: int = 3
    initial_alert_cooldown_days: int = 5
    recovery_mdd_threshold: float = -2.0
    recovery_vix_threshold: float = 20.0
    recovery_confirm_days: int = 20
    stages: list[RebalancingAlertStageConfig] = field(
        default_factory=default_rebalancing_alert_stages
    )


def _parse_rebalancing_alert_config(raw_alert: Any) -> RebalancingAlertConfig:
    """TOML [rebalancing_alert] 딕셔너리를 기본값과 병합하여 RebalancingAlertConfig로 변환합니다.

    Args:
        raw_alert: TOML 파일에서 파싱된 rebalancing_alert 원시 값

    Returns:
        기본값 폴백 및 병합이 완료된 RebalancingAlertConfig 인스턴스
    """
    if not isinstance(raw_alert, dict):
        return RebalancingAlertConfig()

    defaults = RebalancingAlertConfig()
    stages_raw = raw_alert.get("stages")
    if isinstance(stages_raw, list) and stages_raw:
        stages: list[RebalancingAlertStageConfig] = [
            RebalancingAlertStageConfig(
                stage=int(item["stage"]),
                name=str(item["name"]),
                mdd_threshold=float(item["mdd_threshold"]),
                vix_threshold=float(item["vix_threshold"]),
                target_stock_ratio=float(item["target_stock_ratio"]),
            )
            for item in stages_raw
            if isinstance(item, dict)
        ]
    else:
        stages = default_rebalancing_alert_stages()

    if not stages:
        stages = default_rebalancing_alert_stages()

    return RebalancingAlertConfig(
        enabled=_parse_bool(raw_alert.get("enabled"), defaults.enabled),
        check_time=str(raw_alert.get("check_time", defaults.check_time)),
        vix_lookback_days=int(raw_alert.get("vix_lookback_days", defaults.vix_lookback_days)),
        confirm_days=int(raw_alert.get("confirm_days", defaults.confirm_days)),
        initial_alert_cooldown_days=int(
            raw_alert.get("initial_alert_cooldown_days", defaults.initial_alert_cooldown_days)
        ),
        recovery_mdd_threshold=float(
            raw_alert.get("recovery_mdd_threshold", defaults.recovery_mdd_threshold)
        ),
        recovery_vix_threshold=float(
            raw_alert.get("recovery_vix_threshold", defaults.recovery_vix_threshold)
        ),
        recovery_confirm_days=int(
            raw_alert.get("recovery_confirm_days", defaults.recovery_confirm_days)
        ),
        stages=stages,
    )


@dataclass
class Settings:
    """AssetManager 전체 통합 설정 클래스입니다."""

    base_url: str = "https://api.kiwoom.com"
    ws_url: str = ""
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    accounts: list[AccountConfig] = field(default_factory=list)
    backup: BackupConfig = field(default_factory=BackupConfig)
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    naver: NaverConfig = field(default_factory=NaverConfig)
    expenses: ExpensesConfig = field(default_factory=ExpensesConfig)
    auth: AuthConfig = field(default_factory=AuthConfig)
    rebalancing_alert: RebalancingAlertConfig = field(default_factory=RebalancingAlertConfig)

    @classmethod
    def load_from_toml(cls, filepath: str | Path | None = None) -> "Settings":
        """TOML 파일 및 환경 변수로부터 설정을 로드하여 Settings 객체를 반환합니다.

        Args:
            filepath: 설정 파일 경로. 생략 시 SETTINGS_PATH 환경변수 또는 프로젝트 루트 settings.toml 사용

        Returns:
            로드 및 환경변수 오버라이드가 완료된 Settings 객체
        """
        path_obj = resolve_settings_path(filepath)

        data: dict[str, Any] = {}
        if path_obj.exists():
            with open(path_obj, "rb") as f:
                data = tomllib.load(f)

        # 1. Base URL
        base_url = data.get("base_url", "https://api.kiwoom.com")
        ws_url = data.get("ws_url", "")

        # 2. Database
        db_dict = data.get("database", {})
        db_config = DatabaseConfig(
            url=db_dict.get("url", "sqlite:///./src/assets.db")
        )

        # 2-1. Accounts
        accounts_raw = data.get("accounts", [])
        accounts_config: list[AccountConfig] = []
        if isinstance(accounts_raw, list):
            for acc in accounts_raw:
                if isinstance(acc, dict):
                    accounts_config.append(
                        AccountConfig(
                            broker=acc.get("broker", ""),
                            account=acc.get("account", ""),
                            app_key=acc.get("app_key", ""),
                            secret_key=acc.get("secret_key", ""),
                        )
                    )

        # 3. Backup
        backup_dict = data.get("backup", {})
        backup_config = BackupConfig(
            interval_hours=backup_dict.get("interval_hours", 24),
            path=backup_dict.get("path", "./backups"),
            max_files=backup_dict.get("max_files", 7),
        )

        # 4. Telegram
        tg_dict = data.get("telegram", {})
        tg_token = tg_dict.get("bot_token", "")
        tg_users = tg_dict.get("allowed_user_ids", [])
        tg_enabled = tg_dict.get("enabled", False)
        tg_storage = tg_dict.get("storage_dir", "./storage")

        # Telegram 환경변수 오버라이드
        env_token = os.getenv("TELEGRAM_BOT_TOKEN")
        if env_token is not None:
            tg_token = env_token

        env_users = os.getenv("TELEGRAM_ALLOWED_USER_IDS")
        if env_users is not None:
            parsed_users: list[int] = []
            for item in env_users.split(","):
                item_str = item.strip()
                if item_str:
                    try:
                        parsed_users.append(int(item_str))
                    except ValueError:
                        pass
            tg_users = parsed_users

        env_enabled = os.getenv("TELEGRAM_ENABLED")
        if env_enabled is not None:
            tg_enabled = env_enabled.lower() in ("true", "1", "t", "yes", "y")

        env_storage = os.getenv("STORAGE_DIR") or os.getenv("TELEGRAM_STORAGE_DIR")
        if env_storage is not None:
            tg_storage = env_storage

        tg_config = TelegramConfig(
            bot_token=tg_token,
            allowed_user_ids=list(tg_users),
            enabled=tg_enabled,
            storage_dir=tg_storage,
        )

        # 5. Naver
        naver_dict = data.get("naver", {})
        naver_id = naver_dict.get("client_id", "")
        naver_secret = naver_dict.get("client_secret", "")

        # Naver 환경변수 오버라이드
        env_nid = os.getenv("NAVER_CLIENT_ID") or os.getenv("NAVER_API_CLIENT_ID")
        if env_nid is not None:
            naver_id = env_nid

        env_nsecret = os.getenv("NAVER_CLIENT_SECRET") or os.getenv("NAVER_API_CLIENT_SECRET")
        if env_nsecret is not None:
            naver_secret = env_nsecret

        naver_config = NaverConfig(
            client_id=naver_id,
            client_secret=naver_secret,
        )

        # 6. Expenses
        expenses_config = ExpensesConfig()

        # 7. Auth
        auth_dict = data.get("auth", {})
        if not isinstance(auth_dict, dict):
            auth_dict = {}

        auth_google_client_id = auth_dict.get("google_client_id", "")
        auth_google_client_secret = auth_dict.get("google_client_secret", "")
        auth_google_redirect_uri = auth_dict.get("google_redirect_uri", "")
        auth_cookie_name = auth_dict.get("session_cookie_name", "assetmanager_session")
        auth_ttl_days = auth_dict.get("session_ttl_days", 180)
        auth_cookie_secure = auth_dict.get("session_cookie_secure", True)
        auth_state_secret = auth_dict.get("oauth_state_secret", "")
        auth_admin_emails = auth_dict.get("admin_emails", [])
        auth_viewer_emails = auth_dict.get("viewer_emails", [])
        auth_mcp_api_key = auth_dict.get("mcp_api_key", "")
        auth_dev_bypass = auth_dict.get("dev_auth_bypass", False)
        auth_public_base_url = auth_dict.get("public_base_url", "")

        # Auth 환경변수 오버라이드
        if (val := os.getenv("GOOGLE_CLIENT_ID")) is not None:
            auth_google_client_id = val
        if (val := os.getenv("GOOGLE_CLIENT_SECRET")) is not None:
            auth_google_client_secret = val
        if (val := os.getenv("GOOGLE_REDIRECT_URI")) is not None:
            auth_google_redirect_uri = val
        if (val := os.getenv("SESSION_COOKIE_NAME")) is not None:
            auth_cookie_name = val
        if (val := os.getenv("SESSION_TTL_DAYS")) is not None:
            auth_ttl_days = val
        if (val := os.getenv("SESSION_COOKIE_SECURE")) is not None:
            auth_cookie_secure = val
        if (val := os.getenv("OAUTH_STATE_SECRET")) is not None:
            auth_state_secret = val
        if (val := os.getenv("ADMIN_EMAILS")) is not None:
            auth_admin_emails = val
        if (val := os.getenv("VIEWER_EMAILS")) is not None:
            auth_viewer_emails = val
        if (val := os.getenv("MCP_API_KEY")) is not None:
            auth_mcp_api_key = val
        if (val := os.getenv("DEV_AUTH_BYPASS")) is not None:
            auth_dev_bypass = val
        if (val := os.getenv("PUBLIC_BASE_URL")) is not None:
            auth_public_base_url = val

        auth_config = AuthConfig(
            google_client_id=auth_google_client_id,
            google_client_secret=auth_google_client_secret,
            google_redirect_uri=auth_google_redirect_uri,
            session_cookie_name=auth_cookie_name,
            session_ttl_days=auth_ttl_days,
            session_cookie_secure=auth_cookie_secure,
            oauth_state_secret=auth_state_secret,
            admin_emails=auth_admin_emails,
            viewer_emails=auth_viewer_emails,
            mcp_api_key=auth_mcp_api_key,
            dev_auth_bypass=auth_dev_bypass,
            public_base_url=auth_public_base_url,
        )

        # 8. Rebalancing Alert
        rebalancing_alert_config = _parse_rebalancing_alert_config(
            data.get("rebalancing_alert")
        )

        return cls(
            base_url=base_url,
            ws_url=ws_url,
            database=db_config,
            accounts=accounts_config,
            backup=backup_config,
            telegram=tg_config,
            naver=naver_config,
            expenses=expenses_config,
            auth=auth_config,
            rebalancing_alert=rebalancing_alert_config,
        )


_settings_instance: Settings | None = None
_settings_filepath: Path | None = None


def get_settings(filepath: str | Path | None = None, reload: bool = False) -> Settings:
    """전역 캐시된 Settings 인스턴스를 반환합니다.

    Args:
        filepath: 설정 파일 경로 (지정 시 해당 파일에서 로드)
        reload: True일 경우 캐시를 무시하고 새로 로드

    Returns:
        Settings 인스턴스
    """
    global _settings_instance, _settings_filepath
    resolved = resolve_settings_path(filepath)
    if _settings_instance is None or reload or filepath is not None or _settings_filepath != resolved:
        _settings_instance = Settings.load_from_toml(resolved)
        _settings_filepath = resolved
    return _settings_instance


def resolve_settings(
    settings: Settings | None = None,
    settings_path: str | Path | None = None,
) -> Settings:
    """주입된 설정, 명시적 경로, 전역 캐시 순으로 Settings 객체를 해석합니다.

    Args:
        settings: 명시적으로 주입된 Settings 객체
        settings_path: 명시적 settings.toml 파일 경로

    Returns:
        해석된 Settings 인스턴스
    """
    if settings is not None:
        return settings
    if settings_path is not None:
        return Settings.load_from_toml(settings_path)
    return get_settings()
