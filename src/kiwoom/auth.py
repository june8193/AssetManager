import asyncio
import httpx
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict
from src.backend.config import Settings, get_settings
from src.utils import format_exception


class KiwoomAuthError(Exception):
    """키움 API 인증(return_code != 0) 실패 시 발생하는 전용 예외입니다."""


class KiwoomAuthManager:
    """키움증권 API 인증 및 모든 설정을 관리하는 싱글톤 클래스입니다.

    통합 설정 모델(Settings)을 통해 인증 정보 및 접속 URL을 관리하며,
    생성자 시점의 파일 I/O 없이 지연 로딩 또는 명시적 설정 주입을 지원합니다.
    """

    _instance: Optional['KiwoomAuthManager'] = None

    @classmethod
    def reset(cls) -> None:
        """싱글톤 인스턴스를 초기화합니다."""
        cls._instance = None

    def __new__(cls, settings: Optional[Settings] = None):
        if cls._instance is None:
            cls._instance = super(KiwoomAuthManager, cls).__new__(cls)
            cls._init_manager(cls._instance, settings=settings)
        elif settings is not None:
            cls._instance._apply_settings(settings)
        return cls._instance

    @staticmethod
    def _init_manager(instance: 'KiwoomAuthManager', settings: Optional[Settings] = None):
        """인스턴스 초기화 로직 (파일 I/O 없이 상태만 초기화)"""
        instance.logger = logging.getLogger("KiwoomAuthManager")
        if not instance.logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
            handler.setFormatter(formatter)
            instance.logger.addHandler(handler)
            instance.logger.setLevel(logging.INFO)

        # 계좌별 토큰 캐싱 딕셔너리: {account_name: {"token": token, "expired_at": expired_at}}
        instance._tokens: Dict[str, Dict] = {}
        instance._settings: Optional[Settings] = None
        instance._base_url: Optional[str] = None
        instance._accounts_config: Dict[str, Dict] = {}
        instance._loaded: bool = False

        if settings is not None:
            instance._apply_settings(settings)

    def _apply_settings(self, settings: Settings) -> None:
        """주입되거나 로드된 Settings 객체를 내부 인증 설정에 반영합니다."""
        self._settings = settings
        self._base_url = settings.base_url
        accounts_map: Dict[str, Dict] = {}
        for acc in settings.accounts:
            if acc.account:
                accounts_map[acc.account] = {
                    "app_key": acc.app_key,
                    "secret_key": acc.secret_key,
                }
        self._accounts_config = accounts_map
        self._loaded = True

    def _ensure_loaded(self) -> None:
        """설정이 아직 로드되지 않은 경우 통합 설정 로더에서 지연 로드합니다."""
        if not self._loaded:
            self._apply_settings(get_settings())

    @property
    def base_url(self) -> str:
        """키움 API 기본 URL을 반환합니다."""
        self._ensure_loaded()
        if not self._base_url:
            raise ValueError("settings.toml에 필수 설정 정보(base_url)가 누락되었습니다.")
        return self._base_url

    @base_url.setter
    def base_url(self, value: Optional[str]) -> None:
        """키움 API 기본 URL을 설정합니다."""
        self._base_url = value
        self._loaded = True

    @property
    def accounts_config(self) -> Dict[str, Dict]:
        """계좌별 인증 정보 맵을 반환합니다."""
        self._ensure_loaded()
        return self._accounts_config

    @accounts_config.setter
    def accounts_config(self, value: Dict[str, Dict]) -> None:
        """계좌별 인증 정보 맵을 설정합니다."""
        self._accounts_config = value
        self._loaded = True

    async def get_valid_token(self, account_name: Optional[str] = None) -> str:
        """유효한 토큰을 반환합니다. 만료되었거나 없을 경우 재발급합니다.
        
        Args:
            account_name (str, optional): 토큰을 발급받을 계좌번호. 생략 시 첫 번째 계좌를 사용합니다.
            
        Returns:
            str: 유효한 Bearer 접근 토큰
        """
        if not account_name:
            if not self.accounts_config:
                raise ValueError("설정된 계좌 정보가 없습니다.")
            account_name = list(self.accounts_config.keys())[0]

        if account_name not in self.accounts_config:
            raise ValueError(f"설정에 등록되지 않은 계좌입니다: {account_name}")

        token_info = self._tokens.get(account_name)
        if token_info and token_info.get("expired_at") and token_info["expired_at"] > datetime.now():
            return token_info["token"]
        
        return await self._refresh_token(account_name)

    async def _refresh_token(self, account_name: str) -> str:
        """키움 API를 호출하여 특정 계좌에 대한 토큰을 새롭게 발급받습니다 (au10001).

        일시적 네트워크/타임아웃 오류 또는 5xx 서버 오류 발생 시 지수 백오프를 적용해
        최대 2회 재시도(총 3회 시도)합니다.
        """
        config = self.accounts_config[account_name]
        app_key = config["app_key"]
        secret_key = config["secret_key"]

        url = f"{self.base_url}/oauth2/token"
        headers = {"Content-Type": "application/json;charset=UTF-8"}
        data = {
            "grant_type": "client_credentials",
            "appkey": app_key,
            "secretkey": secret_key,
        }

        max_attempts = 3
        timeout_seconds = 10.0

        async with httpx.AsyncClient() as client:
            for attempt in range(max_attempts):
                try:
                    response = await client.post(
                        url, headers=headers, json=data, timeout=timeout_seconds
                    )
                    response.raise_for_status()
                    result = response.json()

                    if result.get("return_code") == 0:
                        access_token = result.get("token")
                        expires_in = int(result.get("expires_in", 3600))
                        expired_at = datetime.now() + timedelta(seconds=expires_in - 60)

                        self._tokens[account_name] = {
                            "token": access_token,
                            "expired_at": expired_at,
                        }

                        self.logger.info(f"토큰 발급 성공 (계좌: {account_name})")
                        self.log_token_info(account_name)
                        return access_token

                    error_msg = result.get("return_msg", "알 수 없는 오류")
                    self.logger.error(f"토큰 발급 실패 (계좌: {account_name}): {error_msg}")
                    raise KiwoomAuthError(f"Kiwoom Auth Error: {error_msg}")

                except KiwoomAuthError:
                    raise
                except Exception as e:
                    is_5xx = isinstance(e, httpx.HTTPStatusError) and e.response.status_code >= 500
                    is_transient = isinstance(
                        e,
                        (
                            httpx.TimeoutException,
                            httpx.NetworkError,
                            httpx.RemoteProtocolError,
                            TimeoutError,
                        ),
                    )
                    if (is_5xx or is_transient) and attempt < max_attempts - 1:
                        backoff = 1.0 * (2 ** attempt)
                        self.logger.warning(
                            f"토큰 갱신 중 일시적 오류 (계좌: {account_name}, 시도 {attempt + 1}/{max_attempts}): "
                            f"{format_exception(e)}. {backoff}초 후 재시도합니다."
                        )
                        await asyncio.sleep(backoff)
                        continue
                    self.logger.error(
                        f"토큰 갱신 중 예외 발생 (계좌: {account_name}): {format_exception(e)}"
                    )
                    raise

    def log_token_info(self, account_name: str):
        """본문에 중요한 토큰 정보를 마스킹하여 로그에 출력합니다."""
        token_info = self._tokens.get(account_name)
        if not token_info:
            self.logger.info(f"토큰 정보 없음 (계좌: {account_name})")
            return
            
        token = token_info["token"]
        expired_at = token_info["expired_at"]
        masked_token = f"{token[:2]}***{token[-2:]}"
        self.logger.info(f"현재 토큰 (마스킹, 계좌: {account_name}): {masked_token} (만료 예정: {expired_at})")




