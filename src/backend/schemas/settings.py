# -*- coding: utf-8 -*-
"""시스템 설정(settings.toml) 관리용 Pydantic 스키마 모듈입니다."""

import re
from typing import List, Union, Optional, Literal, Dict, Any
from pydantic import BaseModel, Field, field_validator, model_validator

from ..config import RebalancingAlertConfig, default_rebalancing_alert_stages

_CHECK_TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _default_rebalancing_alert_stage_settings() -> List["RebalancingAlertStageSetting"]:
    """config.py 정본 기본 공포 1~3단계를 Pydantic 스키마 목록으로 변환합니다."""
    return [
        RebalancingAlertStageSetting(
            stage=s.stage,
            name=s.name,
            mdd_threshold=s.mdd_threshold,
            vix_threshold=s.vix_threshold,
            target_stock_ratio=s.target_stock_ratio,
        )
        for s in default_rebalancing_alert_stages()
    ]


class AccountSettingItem(BaseModel):
    """증권사 계좌 연동 설정 항목 스키마입니다."""

    broker: str = Field(..., min_length=1, description="증권사 명칭")
    account: str = Field(..., min_length=1, description="계좌 번호")
    app_key: str = Field(..., min_length=1, description="발급받은 APP KEY")
    secret_key: str = Field(..., min_length=1, description="발급받은 SECRET KEY")


class DatabaseSettingSection(BaseModel):
    """데이터베이스 설정 섹션 스키마입니다."""

    url: str = Field(..., min_length=1, description="데이터베이스 연결 URL")


class BackupSettingSection(BaseModel):
    """데이터베이스 자동 백업 설정 섹션 스키마입니다."""

    interval_hours: int = Field(..., ge=1, description="백업 주기 (시간)")
    path: str = Field(..., min_length=1, description="백업 저장 경로")
    max_files: int = Field(..., ge=1, description="보관할 최대 백업 파일 개수")


class TelegramSettingSection(BaseModel):
    """텔레그램 봇 연동 설정 섹션 스키마입니다."""

    bot_token: str = Field(default="", description="텔레그램 봇 토큰")
    allowed_user_ids: List[Union[int, str]] = Field(
        default_factory=list, description="허용된 사용자 ID 목록"
    )
    enabled: bool = Field(default=False, description="봇 활성화 여부")
    storage_dir: str = Field(default="./storage", description="스토리지 디렉터리 경로")

    @field_validator("allowed_user_ids")
    @classmethod
    def validate_allowed_user_ids(cls, v: List[Union[int, str]]) -> List[int]:
        """allowed_user_ids의 모든 원소가 정수 변환 가능한지 검증합니다.

        Args:
            v (List[Union[int, str]]): 검증 대상 사용자 ID 목록

        Returns:
            List[int]: 정수형으로 변환된 사용자 ID 목록

        Raises:
            ValueError: 리스트가 아니거나 정수로 변환 불가능한 원소가 포함된 경우
        """
        if not isinstance(v, list):
            raise ValueError("allowed_user_ids는 리스트 형태여야 합니다.")
        result: List[int] = []
        for item in v:
            try:
                result.append(int(item))
            except (ValueError, TypeError):
                raise ValueError(f"allowed_user_ids의 항목은 정수로 변환 가능해야 합니다: {item}")
        return result


class NaverSettingSection(BaseModel):
    """네이버 뉴스 검색 API 연동 설정 섹션 스키마입니다."""

    client_id: str = Field(default="", description="네이버 클라이언트 ID")
    client_secret: str = Field(default="", description="네이버 클라이언트 시크릿")


class RebalancingAlertStageSetting(BaseModel):
    """동적 리밸런싱 공포 단계별 임계값 스키마입니다."""

    stage: int = Field(..., ge=1, description="공포 단계 번호")
    name: str = Field(..., min_length=1, description="단계 명칭")
    mdd_threshold: float = Field(
        ..., allow_inf_nan=False, description="진입 MDD 임계값 (%, 이하)"
    )
    vix_threshold: float = Field(
        ..., allow_inf_nan=False, description="진입 VIX 임계값 (이상)"
    )
    target_stock_ratio: float = Field(
        ..., ge=0.0, le=100.0, allow_inf_nan=False, description="목표 주식 비중 (%)"
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """단계 명칭이 공백만으로 이루어지지 않았는지 검증합니다.

        Args:
            v: 검증할 단계 명칭 문자열

        Returns:
            앞뒤 공백이 제거된 단계 명칭
        """
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("단계 명칭(name)은 공백만으로 구성할 수 없습니다.")
        return cleaned


class RebalancingAlertSettingSection(BaseModel):
    """동적 리밸런싱 신호 감시 및 텔레그램 알림 설정 섹션 스키마입니다."""

    enabled: bool = Field(default=RebalancingAlertConfig.enabled, description="알림 활성화 여부")
    check_time: str = Field(
        default=RebalancingAlertConfig.check_time,
        description="일일 검사 시각 (KST, HH:MM)",
    )
    vix_lookback_days: int = Field(
        default=RebalancingAlertConfig.vix_lookback_days,
        ge=1,
        description="최근 N거래일 내 VIX 터치 판정 기간",
    )
    confirm_days: int = Field(
        default=RebalancingAlertConfig.confirm_days,
        ge=1,
        description="공포 단계 확정 연속 거래일수",
    )
    initial_alert_cooldown_days: int = Field(
        default=RebalancingAlertConfig.initial_alert_cooldown_days,
        ge=1,
        description="미확정 1차 알림 재발송 쿨다운 거래일수",
    )
    recovery_mdd_threshold: float = Field(
        default=RebalancingAlertConfig.recovery_mdd_threshold,
        allow_inf_nan=False,
        description="환원 개시 MDD 기준 (%, 초과)",
    )
    recovery_vix_threshold: float = Field(
        default=RebalancingAlertConfig.recovery_vix_threshold,
        allow_inf_nan=False,
        description="환원 개시 VIX 기준 (미만)",
    )
    recovery_confirm_days: int = Field(
        default=RebalancingAlertConfig.recovery_confirm_days,
        ge=1,
        description="환원 안착 연속 거래일수",
    )
    stages: List[RebalancingAlertStageSetting] = Field(
        default_factory=_default_rebalancing_alert_stage_settings,
        description="공포 1~3단계 임계값 목록",
    )

    @field_validator(
        "vix_lookback_days",
        "confirm_days",
        "initial_alert_cooldown_days",
        "recovery_confirm_days",
        mode="before",
    )
    @classmethod
    def validate_strict_positive_int(cls, v: Any) -> Any:
        """거래일수 필드에 불리언 또는 비정수 실수가 암묵 변환되지 않도록 검증합니다.

        Args:
            v: 검증할 거래일수 입력 값

        Returns:
            검증을 통과한 정수 값
        """
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError("거래일수 필드는 1 이상의 정수여야 합니다.")
        return v

    @field_validator("check_time")
    @classmethod
    def validate_check_time(cls, v: str) -> str:
        """검사 시각이 HH:MM(00:00~23:59) 형식인지 검증합니다.

        Args:
            v: 검증할 검사 시각 문자열

        Returns:
            검증을 통과한 HH:MM 문자열
        """
        if not isinstance(v, str) or not _CHECK_TIME_PATTERN.match(v):
            raise ValueError("check_time은 HH:MM(00:00~23:59) 형식이어야 합니다.")
        return v

    @model_validator(mode="after")
    def validate_stages_monotonicity(self) -> "RebalancingAlertSettingSection":
        """공포 1~3단계의 번호 및 임계값 단조성을 검증합니다.

        Returns:
            단조성 검증을 통과한 RebalancingAlertSettingSection 인스턴스
        """
        if len(self.stages) != 3 or [s.stage for s in self.stages] != [1, 2, 3]:
            raise ValueError("stages는 1, 2, 3단계 순서로 정확히 3개여야 합니다.")
        for prev, curr in zip(self.stages, self.stages[1:]):
            if prev.mdd_threshold <= curr.mdd_threshold:
                raise ValueError(
                    "stages의 mdd_threshold는 상위 단계일수록 엄격히 더 낮아야 합니다(내림차순)."
                )
            if prev.vix_threshold >= curr.vix_threshold:
                raise ValueError(
                    "stages의 vix_threshold는 상위 단계일수록 엄격히 더 높아야 합니다(오름차순)."
                )
            if prev.target_stock_ratio >= curr.target_stock_ratio:
                raise ValueError(
                    "stages의 target_stock_ratio는 상위 단계일수록 엄격히 더 높아야 합니다(오름차순)."
                )
        return self


class AuthSettingSection(BaseModel):
    """인증 및 접근 제어([auth]) 상태 스키마입니다(비밀키 원문 미포함)."""

    google_client_id: str = Field(default="", description="Google OAuth 클라이언트 ID")
    google_client_secret_masked: str = Field(
        default="", description="마스킹된 Google 클라이언트 시크릿"
    )
    google_redirect_uri: str = Field(
        default="", description="Google OAuth 리다이렉트 URI"
    )
    oauth_configured: bool = Field(
        default=False, description="Google OAuth 필수 설정 완료 여부"
    )
    session_cookie_name: str = Field(
        default="assetmanager_session", description="세션 쿠키 이름"
    )
    session_ttl_days: int = Field(default=180, ge=1, description="세션 유효 기간(일)")
    session_cookie_secure: bool = Field(default=True, description="Secure 쿠키 여부")
    admin_emails: List[str] = Field(
        default_factory=list, description="관리자 이메일 화이트리스트"
    )
    viewer_emails: List[str] = Field(
        default_factory=list, description="뷰어 이메일 화이트리스트"
    )
    mcp_api_key_masked: str = Field(
        default="", description="마스킹된 MCP API Key"
    )
    mcp_api_key_configured: bool = Field(
        default=False, description="MCP API Key 설정 여부"
    )
    dev_auth_bypass: bool = Field(
        default=False, description="개발/E2E 인증 우회 활성화 여부"
    )


class AuthWhitelistUpdateRequest(BaseModel):
    """이메일 화이트리스트 수정 요청 스키마입니다."""

    admin_emails: List[str] = Field(
        default_factory=list, description="관리자 이메일 목록"
    )
    viewer_emails: List[str] = Field(
        default_factory=list, description="뷰어 이메일 목록"
    )


class McpApiKeyRotateResponse(BaseModel):
    """MCP API Key 발급/재발급 응답 스키마입니다."""

    mcp_api_key: str = Field(
        ..., description="새로 발급된 MCP API Key 원문 (1회 표시용)"
    )
    mcp_api_key_masked: str = Field(
        ..., description="마스킹된 MCP API Key"
    )
    mcp_api_key_configured: bool = Field(
        default=True, description="MCP API Key 설정 여부"
    )


class SystemSettingsData(BaseModel):
    """전체 시스템 설정 구조화 데이터 스키마입니다."""

    base_url: str = Field(..., min_length=1, description="키움 REST API 서비스 URL")
    ws_url: str = Field(default="", description="키움 웹소켓 URL")
    database: DatabaseSettingSection = Field(..., description="데이터베이스 설정")
    accounts: List[AccountSettingItem] = Field(..., min_length=1, description="증권사 계좌 목록")
    backup: BackupSettingSection = Field(..., description="백업 설정")
    telegram: TelegramSettingSection = Field(
        default_factory=TelegramSettingSection, description="텔레그램 봇 설정"
    )
    naver: NaverSettingSection = Field(
        default_factory=NaverSettingSection, description="네이버 API 설정"
    )
    rebalancing_alert: RebalancingAlertSettingSection = Field(
        default_factory=RebalancingAlertSettingSection,
        description="동적 리밸런싱 신호 알림 설정",
    )
    auth: Optional[AuthSettingSection] = Field(
        default=None, description="인증 및 접근 제어 상태 (읽기 전용 마스킹 포함)"
    )


class SystemSettingsResponse(BaseModel):
    """설정 조회 응답 스키마입니다."""

    settings: SystemSettingsData = Field(..., description="구조화된 설정 객체")
    raw_toml: str = Field(..., description="설정 파일 원문 텍스트")
    has_backup: bool = Field(..., description="백업 파일 존재 여부")
    backup_modified_at: Optional[str] = Field(
        None, description="백업 파일 최종 수정 일시 (ISO 포맷)"
    )


class SystemSettingsUpdateRequest(BaseModel):
    """설정 수정 요청 스키마입니다."""

    mode: Literal["form", "raw"] = Field("form", description="편집 모드 (form 또는 raw)")
    settings: Optional[Union[SystemSettingsData, Dict[str, Any]]] = Field(
        None, description="form 모드 시 전달할 설정 객체"
    )
    raw_toml: Optional[str] = Field(
        None, description="raw 모드 시 전달할 TOML 원문"
    )


class SystemRestartResponse(BaseModel):
    """서버 재시작 요청 응답 스키마입니다."""

    status: str = Field(default="restarting", description="재시작 처리 상태")
    message: str = Field(
        default="서버를 재시작합니다. 약 5~8초 정도 소요됩니다...",
        description="사용자 안내 메시지",
    )

