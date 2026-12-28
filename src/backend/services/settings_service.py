# -*- coding: utf-8 -*-
"""settings.toml 파일 조회, 검증, 주석 보존 수정 및 백업 복원을 담당하는 서비스 모듈입니다."""

import os
import secrets
import shutil
from datetime import datetime
from pathlib import Path
from typing import NamedTuple, Optional

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session
import tomlkit
from tomlkit.items import AoT

from ..config import AuthConfig, _normalize_email_list, get_settings, normalize_email
from ..schemas.settings import (
    AuthSettingSection,
    AuthWhitelistUpdateRequest,
    McpApiKeyRotateResponse,
    SystemSettingsData,
    SystemSettingsResponse,
    SystemSettingsUpdateRequest,
)
from .auth_service import AuthContext, revoke_credentials_for_emails
from ...kiwoom.auth import KiwoomAuthManager


AUTH_SECRET_KEYS: tuple[str, ...] = (
    "google_client_secret",
    "oauth_state_secret",
    "mcp_api_key",
)


def mask_secret(value: str | None) -> str:
    """비밀키 문자열의 앞부분을 마스킹하고 끝 4자리만 노출합니다.

    Args:
        value: 마스킹할 비밀키 원문

    Returns:
        빈 값이면 빈 문자열, 4자 이하이면 '****', 그 외 '****<끝4자리>'
    """
    raw = (value or "").strip()
    if not raw:
        return ""
    if len(raw) <= 4:
        return "****"
    return f"****{raw[-4:]}"


def _build_auth_setting_section(raw_auth: dict) -> AuthSettingSection:
    """TOML [auth] 딕셔너리로부터 비밀키가 마스킹된 AuthSettingSection을 생성합니다."""
    auth_cfg = AuthConfig(
        google_client_id=str(raw_auth.get("google_client_id") or ""),
        google_client_secret=str(raw_auth.get("google_client_secret") or ""),
        google_redirect_uri=str(raw_auth.get("google_redirect_uri") or ""),
        session_cookie_name=str(raw_auth.get("session_cookie_name") or "assetmanager_session"),
        session_ttl_days=raw_auth.get("session_ttl_days", 180),
        session_cookie_secure=raw_auth.get("session_cookie_secure", True),
        oauth_state_secret=str(raw_auth.get("oauth_state_secret") or ""),
        admin_emails=_normalize_email_list(raw_auth.get("admin_emails")),
        viewer_emails=_normalize_email_list(raw_auth.get("viewer_emails")),
        mcp_api_key=str(raw_auth.get("mcp_api_key") or ""),
        dev_auth_bypass=bool(raw_auth.get("dev_auth_bypass", False)),
    )
    oauth_configured = bool(
        auth_cfg.google_client_id.strip()
        and auth_cfg.google_client_secret.strip()
        and auth_cfg.google_redirect_uri.strip()
        and auth_cfg.oauth_state_secret.strip()
    )
    mcp_configured = bool(auth_cfg.mcp_api_key.strip())
    return AuthSettingSection(
        google_client_id=auth_cfg.google_client_id.strip(),
        google_client_secret_masked=mask_secret(auth_cfg.google_client_secret),
        google_redirect_uri=auth_cfg.google_redirect_uri.strip(),
        oauth_configured=oauth_configured,
        session_cookie_name=auth_cfg.session_cookie_name,
        session_ttl_days=auth_cfg.session_ttl_days,
        session_cookie_secure=auth_cfg.session_cookie_secure,
        admin_emails=auth_cfg.admin_emails,
        viewer_emails=auth_cfg.viewer_emails,
        mcp_api_key_masked=mask_secret(auth_cfg.mcp_api_key),
        mcp_api_key_configured=mcp_configured,
        dev_auth_bypass=auth_cfg.dev_auth_bypass,
    )


def _mask_raw_toml_auth_secrets(raw_toml: str) -> str:
    """raw_toml 문자열 내 [auth] 섹션의 비밀키 원문을 마스킹 처리하여 반환합니다."""
    try:
        doc = tomlkit.parse(raw_toml)
    except Exception:
        return raw_toml

    auth_table = doc.get("auth")
    if not isinstance(auth_table, dict):
        return raw_toml

    modified = False
    for key in AUTH_SECRET_KEYS:
        val = auth_table.get(key)
        if isinstance(val, str) and val.strip():
            auth_table[key] = mask_secret(val)
            modified = True

    return tomlkit.dumps(doc) if modified else raw_toml


def _preserve_masked_raw_auth_secrets(
    new_raw_toml: str, existing_filepath: Path
) -> str:
    """raw 모드 저장 시 마스킹된 플레이스홀더로 남은 [auth] 비밀키를 기존 원문으로 복원합니다."""
    if not existing_filepath.exists():
        return new_raw_toml

    try:
        old_doc = tomlkit.parse(existing_filepath.read_text(encoding="utf-8"))
        new_doc = tomlkit.parse(new_raw_toml)
    except Exception:
        return new_raw_toml

    old_auth = old_doc.get("auth")
    new_auth = new_doc.get("auth")
    if not isinstance(old_auth, dict) or not isinstance(new_auth, dict):
        return new_raw_toml

    modified = False
    for key in AUTH_SECRET_KEYS:
        old_val = old_auth.get(key)
        new_val = new_auth.get(key)
        if (
            isinstance(old_val, str)
            and old_val.strip()
            and isinstance(new_val, str)
            and new_val == mask_secret(old_val)
        ):
            new_auth[key] = old_val
            modified = True

    return tomlkit.dumps(new_doc) if modified else new_raw_toml


PROJECT_ROOT = Path(__file__).parent.parent.parent.parent.resolve()


def get_settings_filepath() -> Path:
    """현재 활성화된 settings.toml 파일의 절대 경로를 반환합니다.

    환경 변수 SETTINGS_PATH가 설정되어 있으면 해당 경로를 우선 사용하고,
    그렇지 않으면 프로젝트 루트의 settings.toml을 반환합니다.

    Returns:
        Path: 설정 파일의 절대 경로
    """
    env_path = os.getenv("SETTINGS_PATH")
    if env_path:
        return Path(env_path).resolve()
    return (PROJECT_ROOT / "settings.toml").resolve()


def get_backup_filepath(settings_path: Optional[Path] = None) -> Path:
    """설정 파일에 대응하는 백업(.bak) 파일의 절대 경로를 반환합니다.

    Args:
        settings_path (Optional[Path]): 설정 파일 경로 (생략 시 get_settings_filepath 사용)

    Returns:
        Path: 백업 파일의 절대 경로
    """
    base_path = settings_path or get_settings_filepath()
    return base_path.with_name(f"{base_path.name}.bak")


def _validation_error_status(err: Exception) -> int:
    """검증 예외의 오류 위치에 따라 HTTP 상태 코드(422 또는 400)를 반환합니다.

    기존 설정 섹션의 400 계약을 유지하고 rebalancing_alert 검증 오류에는 422를 반환합니다.

    Args:
        err: 검증 단계에서 발생한 예외 객체

    Returns:
        rebalancing_alert 필드 오류면 422, 그 외에는 400 HTTP 상태 코드
    """
    if isinstance(err, ValidationError) and any(
        "rebalancing_alert" in item.get("loc", ()) for item in err.errors()
    ):
        return status.HTTP_422_UNPROCESSABLE_CONTENT
    return status.HTTP_400_BAD_REQUEST


def _validate_toml_doc(doc: tomlkit.TOMLDocument) -> SystemSettingsData:
    """TOMLDocument를 SystemSettingsData로 파싱·검증하고 [auth] 섹션을 마스킹 상태로 변환합니다."""
    parsed_dict = doc.unwrap()
    raw_auth = parsed_dict.pop("auth", None)
    settings_data = SystemSettingsData.model_validate(parsed_dict)
    settings_data.auth = _build_auth_setting_section(
        raw_auth if isinstance(raw_auth, dict) else {}
    )
    return settings_data


def read_system_settings() -> SystemSettingsResponse:
    """현재 settings.toml 파일의 원문 및 구조화된 설정 데이터를 조회합니다.

    Returns:
        SystemSettingsResponse: 구조화된 설정 데이터와 Raw 문자열, 백업 상태를 포함한 응답 객체

    Raises:
        HTTPException: 파일이 없거나 문법 오류로 파싱할 수 없는 경우 500 에러
    """
    filepath = get_settings_filepath()

    # 설정 파일이 없으면 settings.toml.example을 기본으로 읽기 시도
    if not filepath.exists():
        example_path = PROJECT_ROOT / "settings.toml.example"
        if example_path.exists():
            raw_toml = example_path.read_text(encoding="utf-8")
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"설정 파일({filepath.name})을 찾을 수 없습니다.",
            )
    else:
        raw_toml = filepath.read_text(encoding="utf-8")

    try:
        doc = tomlkit.parse(raw_toml)
        settings_data = _validate_toml_doc(doc)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"설정 파일 파싱 또는 유효성 검증 실패: {str(e)}",
        )

    masked_raw_toml = _mask_raw_toml_auth_secrets(raw_toml)

    backup_path = get_backup_filepath(filepath)
    has_backup = backup_path.exists()
    backup_modified_at: Optional[str] = None
    if has_backup:
        backup_modified_at = datetime.fromtimestamp(
            backup_path.stat().st_mtime
        ).isoformat()

    return SystemSettingsResponse(
        settings=settings_data,
        raw_toml=masked_raw_toml,
        has_backup=has_backup,
        backup_modified_at=backup_modified_at,
    )


def _sync_toml_aot(parent, key: str, items: list, assign_fn) -> None:
    """TOML 문서의 AoT(Array of Tables) 항목을 주석을 보존하며 in-place 동기화합니다.

    Args:
        parent: AoT를 소유하는 상위 TOML 문서 또는 테이블
        key: AoT 키 이름
        items: 반영할 도메인 항목 목록
        assign_fn: 개별 TOML 테이블에 항목 필드를 대입하는 콜백
    """
    if key not in parent or not isinstance(parent[key], AoT):
        aot = tomlkit.aot()
        parent[key] = aot
    else:
        aot = parent[key]

    common_len = min(len(aot), len(items))
    for i in range(common_len):
        assign_fn(aot[i], items[i])

    while len(aot) > len(items):
        aot.pop()

    for item in items[common_len:]:
        t = tomlkit.table()
        assign_fn(t, item)
        aot.append(t)


def _apply_form_to_toml_doc(
    doc: tomlkit.TOMLDocument, settings_data: SystemSettingsData
) -> None:
    """구조화된 설정 데이터를 기존 TOMLDocument에 in-place 반영하여 주석과 서식을 보존합니다.

    Args:
        doc (tomlkit.TOMLDocument): 업데이트할 대상 TOML 문서 객체
        settings_data (SystemSettingsData): 반영할 최신 시스템 설정 데이터
    """
    doc["base_url"] = settings_data.base_url

    if settings_data.ws_url or "ws_url" in doc:
        doc["ws_url"] = settings_data.ws_url

    # [database]
    if "database" not in doc:
        doc["database"] = tomlkit.table()
    doc["database"]["url"] = settings_data.database.url

    # [backup]
    if "backup" not in doc:
        doc["backup"] = tomlkit.table()
    doc["backup"]["interval_hours"] = settings_data.backup.interval_hours
    doc["backup"]["path"] = settings_data.backup.path
    doc["backup"]["max_files"] = settings_data.backup.max_files

    # [telegram]
    if "telegram" not in doc:
        doc["telegram"] = tomlkit.table()
    doc["telegram"]["bot_token"] = settings_data.telegram.bot_token
    doc["telegram"]["allowed_user_ids"] = settings_data.telegram.allowed_user_ids
    doc["telegram"]["enabled"] = settings_data.telegram.enabled
    doc["telegram"]["storage_dir"] = settings_data.telegram.storage_dir

    # [naver]
    if "naver" not in doc:
        doc["naver"] = tomlkit.table()
    doc["naver"]["client_id"] = settings_data.naver.client_id
    doc["naver"]["client_secret"] = settings_data.naver.client_secret

    # [rebalancing_alert]
    alert = settings_data.rebalancing_alert
    if "rebalancing_alert" not in doc or not isinstance(doc["rebalancing_alert"], dict):
        doc["rebalancing_alert"] = tomlkit.table()
    alert_table = doc["rebalancing_alert"]
    alert_table["enabled"] = alert.enabled
    alert_table["check_time"] = alert.check_time
    alert_table["vix_lookback_days"] = alert.vix_lookback_days
    alert_table["confirm_days"] = alert.confirm_days
    alert_table["initial_alert_cooldown_days"] = alert.initial_alert_cooldown_days
    alert_table["recovery_mdd_threshold"] = alert.recovery_mdd_threshold
    alert_table["recovery_vix_threshold"] = alert.recovery_vix_threshold
    alert_table["recovery_confirm_days"] = alert.recovery_confirm_days

    def _assign_stage(target, stage) -> None:
        target["stage"] = stage.stage
        target["name"] = stage.name
        target["mdd_threshold"] = stage.mdd_threshold
        target["vix_threshold"] = stage.vix_threshold
        target["target_stock_ratio"] = stage.target_stock_ratio

    _sync_toml_aot(alert_table, "stages", alert.stages, _assign_stage)

    # [[accounts]]
    def _assign_account(target, acc) -> None:
        target["broker"] = acc.broker
        target["account"] = acc.account
        target["app_key"] = acc.app_key
        target["secret_key"] = acc.secret_key

    _sync_toml_aot(doc, "accounts", settings_data.accounts, _assign_account)


def _load_existing_toml_doc(filepath: Path) -> tomlkit.TOMLDocument:
    """기존 설정 파일 또는 example 파일을 파싱해 TOMLDocument로 반환합니다."""
    if filepath.exists():
        return tomlkit.parse(filepath.read_text(encoding="utf-8"))
    example_path = PROJECT_ROOT / "settings.toml.example"
    if example_path.exists():
        return tomlkit.parse(example_path.read_text(encoding="utf-8"))
    return tomlkit.document()


class AuthWhitelistEmails(NamedTuple):
    """[auth] 섹션의 관리자 및 뷰어 이메일 화이트리스트 쌍입니다."""

    admins: list[str]
    viewers: list[str]

    @property
    def all_emails(self) -> set[str]:
        """관리자 및 뷰어 이메일의 합집합을 반환합니다."""
        return set(self.admins) | set(self.viewers)


def _extract_auth_emails(doc: tomlkit.TOMLDocument) -> AuthWhitelistEmails:
    """TOMLDocument의 [auth] 섹션에서 정규화된 admin_emails, viewer_emails를 추출합니다."""
    auth_table = doc.get("auth")
    if not isinstance(auth_table, dict):
        return AuthWhitelistEmails([], [])
    return AuthWhitelistEmails(
        admins=_normalize_email_list(auth_table.get("admin_emails")),
        viewers=_normalize_email_list(auth_table.get("viewer_emails")),
    )


def _validate_admin_self_lockout(
    auth_ctx: AuthContext | None,
    old_admins: list[str],
    new_admins: list[str],
) -> None:
    """현재 로그인한 Admin 본인이 admin_emails에서 제거되는 자가 잠금을 차단합니다."""
    if auth_ctx is None or not auth_ctx.email:
        return
    current_email = normalize_email(auth_ctx.email)
    if not current_email:
        return
    should_protect = auth_ctx.auth_method == "session" or current_email in old_admins
    if should_protect and current_email not in new_admins:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"현재 로그인한 관리자 본인의 이메일({current_email})은 admin_emails에서 제거할 수 없습니다.",
        )


def _validate_email_format(emails: list[str], field_label: str) -> None:
    """화이트리스트 항목에 기본 이메일 형식(@ 포함)이 갖춰졌는지 검증합니다."""
    for email in emails:
        if "@" not in email or email.startswith("@") or email.endswith("@"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{field_label}에 유효하지 않은 이메일 형식이 포함되어 있습니다: {email}",
            )


def _ensure_auth_table(doc: tomlkit.TOMLDocument) -> dict:
    """TOMLDocument에 [auth] 테이블이 없으면 생성하고 해당 테이블을 반환합니다."""
    if "auth" not in doc or not isinstance(doc["auth"], dict):
        doc["auth"] = tomlkit.table()
    return doc["auth"]


def _revoke_removed_whitelist_sessions(
    db: Session | None,
    old_whitelist: AuthWhitelistEmails,
    new_whitelist: AuthWhitelistEmails,
) -> None:
    """화이트리스트에서 제거된 이메일들의 활성 웹 세션 및 OAuth 연결을 즉시 폐기합니다."""
    if db is None:
        return
    removed_emails = old_whitelist.all_emails - new_whitelist.all_emails
    if removed_emails:
        revoke_credentials_for_emails(db, removed_emails)


def _backup_and_write_toml(filepath: Path, new_raw_toml: str) -> None:
    """직전 settings.toml을 .bak으로 백업한 뒤 새 내용을 저장하고 캐시를 갱신합니다."""
    backup_path = get_backup_filepath(filepath)
    if filepath.exists():
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(filepath, backup_path)

    filepath.parent.mkdir(parents=True, exist_ok=True)
    filepath.write_text(new_raw_toml, encoding="utf-8")

    get_settings(reload=True)
    KiwoomAuthManager.reset()


def update_system_settings(
    request: SystemSettingsUpdateRequest,
    db: Session | None = None,
    auth_ctx: AuthContext | None = None,
) -> SystemSettingsResponse:
    """설정을 수정하고 주석을 보존한 채 파일로 저장하며 직전 설정을 자동 백업합니다.

    Args:
        request (SystemSettingsUpdateRequest): form 또는 raw 모드의 수정 요청 페이로드
        db (Optional[Session]): 제거된 이메일 세션 폐기용 DB 세션
        auth_ctx (Optional[AuthContext]): 현재 요청자의 인증 컨텍스트

    Returns:
        SystemSettingsResponse: 수정 완료 후 갱신된 설정 응답 객체

    Raises:
        HTTPException: 문법 오류, 필수 키 누락, 유효성 검증 실패 시 400 에러
    """
    filepath = get_settings_filepath()
    old_whitelist = AuthWhitelistEmails([], [])
    if filepath.exists():
        try:
            old_whitelist = _extract_auth_emails(
                tomlkit.parse(filepath.read_text(encoding="utf-8"))
            )
        except Exception:
            pass

    if request.mode == "raw":
        if request.raw_toml is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="raw 모드에서는 raw_toml 값이 필수입니다.",
            )
        # 1. TOML 문법 파싱 검증
        try:
            doc = tomlkit.parse(request.raw_toml)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"TOML 문법 오류: {str(e)}",
            )
        # 2. 스키마 검증
        try:
            _validate_toml_doc(doc)
        except Exception as e:
            raise HTTPException(
                status_code=_validation_error_status(e),
                detail=f"설정 유효성 검증 실패: {str(e)}",
            )
        new_whitelist = _extract_auth_emails(doc)
        if "auth" in doc:
            _validate_admin_self_lockout(auth_ctx, old_whitelist.admins, new_whitelist.admins)
        new_raw_toml = _preserve_masked_raw_auth_secrets(request.raw_toml, filepath)

    elif request.mode == "form":
        if request.settings is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="form 모드에서는 settings 객체가 필수입니다.",
            )
        if isinstance(request.settings, SystemSettingsData):
            settings_data = request.settings
        else:
            try:
                settings_data = SystemSettingsData.model_validate(request.settings)
            except Exception as e:
                raise HTTPException(
                    status_code=_validation_error_status(e),
                    detail=f"설정 유효성 검증 실패: {str(e)}",
                )

        # 기존 파일이 존재하면 로드하여 주석 및 서식 보존, 없으면 새로 생성
        doc = _load_existing_toml_doc(filepath)

        # 각 섹션 in-place 업데이트
        _apply_form_to_toml_doc(doc, settings_data)

        new_raw_toml = tomlkit.dumps(doc)

        # 직렬화 후 교차 검증
        try:
            verify_doc = tomlkit.parse(new_raw_toml)
            _validate_toml_doc(verify_doc)
        except Exception as e:
            raise HTTPException(
                status_code=_validation_error_status(e),
                detail=f"설정 직렬화 후 검증 실패: {str(e)}",
            )
        new_whitelist = _extract_auth_emails(doc)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"지원하지 않는 편집 모드입니다: {request.mode}",
        )

    _backup_and_write_toml(filepath, new_raw_toml)
    _revoke_removed_whitelist_sessions(db, old_whitelist, new_whitelist)

    return read_system_settings()


def update_auth_whitelist(
    payload: AuthWhitelistUpdateRequest,
    db: Session,
    auth_ctx: AuthContext | None = None,
) -> SystemSettingsResponse:
    """admin_emails 및 viewer_emails 화이트리스트를 수정하고 제거된 이메일 세션을 즉시 폐기합니다.

    Args:
        payload (AuthWhitelistUpdateRequest): 새 admin_emails, viewer_emails 목록
        db (Session): 제거된 이메일 세션 폐기용 DB 세션
        auth_ctx (Optional[AuthContext]): 현재 요청자 인증 컨텍스트 (자가 잠금 방지용)

    Returns:
        SystemSettingsResponse: 갱신된 시스템 설정 응답 객체

    Raises:
        HTTPException: 이메일 형식 오류 또는 본인 Admin 이메일 제거 시도 시 400 에러
    """
    new_whitelist = AuthWhitelistEmails(
        admins=_normalize_email_list(payload.admin_emails),
        viewers=_normalize_email_list(payload.viewer_emails),
    )
    _validate_email_format(new_whitelist.admins, "admin_emails")
    _validate_email_format(new_whitelist.viewers, "viewer_emails")

    filepath = get_settings_filepath()
    doc = _load_existing_toml_doc(filepath)
    old_whitelist = _extract_auth_emails(doc)

    _validate_admin_self_lockout(auth_ctx, old_whitelist.admins, new_whitelist.admins)

    auth_table = _ensure_auth_table(doc)
    auth_table["admin_emails"] = new_whitelist.admins
    auth_table["viewer_emails"] = new_whitelist.viewers

    new_raw_toml = tomlkit.dumps(doc)
    _backup_and_write_toml(filepath, new_raw_toml)
    _revoke_removed_whitelist_sessions(db, old_whitelist, new_whitelist)

    return read_system_settings()


def rotate_mcp_api_key() -> McpApiKeyRotateResponse:
    """새로운 MCP API Key를 생성해 settings.toml에 저장하고 1회 원문을 반환합니다.

    Returns:
        McpApiKeyRotateResponse: 생성된 원문 키(1회 표시용) 및 마스킹 문자열
    """
    new_key = secrets.token_urlsafe(32)
    filepath = get_settings_filepath()
    doc = _load_existing_toml_doc(filepath)

    auth_table = _ensure_auth_table(doc)
    auth_table["mcp_api_key"] = new_key

    new_raw_toml = tomlkit.dumps(doc)
    _backup_and_write_toml(filepath, new_raw_toml)

    return McpApiKeyRotateResponse(
        mcp_api_key=new_key,
        mcp_api_key_masked=mask_secret(new_key),
        mcp_api_key_configured=True,
    )


def restore_system_settings() -> SystemSettingsResponse:
    """settings.toml.bak 백업 파일로부터 설정을 복원합니다.

    Returns:
        SystemSettingsResponse: 복원 완료 후 갱신된 설정 응답 객체

    Raises:
        HTTPException: 백업 파일이 없으면 404, 백업 파일 검증 실패 시 400 에러
    """
    filepath = get_settings_filepath()
    backup_path = get_backup_filepath(filepath)

    if not backup_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="백업 설정 파일(settings.toml.bak)이 존재하지 않습니다.",
        )

    bak_content = backup_path.read_text(encoding="utf-8")
    try:
        doc = tomlkit.parse(bak_content)
        _validate_toml_doc(doc)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"백업 파일 TOML 유효성 검증 실패: {str(e)}",
        )

    filepath.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(backup_path, filepath)

    # 인메모리 캐시 갱신
    get_settings(reload=True)
    KiwoomAuthManager.reset()

    return read_system_settings()
