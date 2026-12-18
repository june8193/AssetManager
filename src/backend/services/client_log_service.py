# -*- coding: utf-8 -*-
"""클라이언트(PWA) 로그 수집 Rate Limiter 및 파일 저장 서비스 모듈입니다."""

from collections import defaultdict, deque
import datetime
from pathlib import Path
import threading
import time
from typing import Callable, Sequence

from ..schemas.client_logs import ClientLogEntry
from .auth_service import AuthContext

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LOGS_DIR = PROJECT_ROOT / "backups" / "logs"
CLIENT_LOG_FILENAME = "client-pwa.log"
DEFAULT_MAX_BYTES = 5 * 1024 * 1024
DEFAULT_BACKUP_COUNT = 5

_WRITE_LOCK = threading.Lock()


class SlidingWindowRateLimiter:
    """키(사용자 이메일 또는 IP) 기반 인메모리 슬라이딩 윈도우 Rate Limiter입니다."""

    def __init__(
        self,
        max_requests: int = 30,
        window_seconds: float = 60.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        """Rate Limiter를 초기화합니다.

        Args:
            max_requests: 윈도우 내 허용되는 최대 요청 횟수
            window_seconds: 슬라이딩 윈도우 길이(초)
            clock: 현재 단조 시각을 반환하는 함수 (테스트 주입용)
        """
        self._max_requests = max(1, int(max_requests))
        self._window_seconds = max(1.0, float(window_seconds))
        self._clock = clock or time.monotonic
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """주어진 키의 요청 허용 여부를 판정하고 허용 시 현재 시각을 기록합니다.

        Args:
            key: 사용자 식별 키 (이메일 또는 IP 주소)

        Returns:
            요청을 허용하면 True, Rate Limit 초과 시 False
        """
        now = self._clock()
        cutoff = now - self._window_seconds

        with self._lock:
            timestamps = self._hits[key]
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= self._max_requests:
                return False

            timestamps.append(now)
            return True


def format_client_log_line(
    entry: ClientLogEntry,
    auth_ctx: AuthContext | None,
    timestamp: datetime.datetime | None = None,
) -> str:
    """클라이언트 로그 항목을 시스템 로그 뷰어와 호환되는 1줄 구조화 포맷으로 변환합니다.

    포맷:
        YYYY-MM-DD HH:MM:SS | LEVEL | [device_type/display_mode] [email(role)] [app_version] [category] path | message | detail

    Args:
        entry: 검증·정규화된 클라이언트 로그 항목
        auth_ctx: 서버 세션에서 추출한 인증 컨텍스트
        timestamp: 기록 기준 시각 (생략 시 현재 로컬 시각)

    Returns:
        개행 문자가 없는 단일 로그 라인 문자열
    """
    ts = (timestamp or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
    email = (auth_ctx.email if auth_ctx and auth_ctx.email else "unknown").strip()
    role = (auth_ctx.role if auth_ctx and auth_ctx.role else "unknown").strip()
    detail_part = f" | {entry.detail}" if entry.detail else ""

    return (
        f"{ts} | {entry.level} | [{entry.device_type}/{entry.display_mode}] "
        f"[{email}({role})] [{entry.app_version}] [{entry.category}] "
        f"{entry.path} | {entry.message}{detail_part}"
    )


def _rotate_log_files_safely(log_path: Path, backup_count: int) -> None:
    """크기 초과 시 백업 파일(.1 ~ .N)을 순차 회전하며 Windows 파일 잠금 오류 시 안전하게 폴백합니다."""
    if backup_count <= 0:
        return

    try:
        for index in range(backup_count, 0, -1):
            src = log_path if index == 1 else log_path.with_name(f"{log_path.name}.{index - 1}")
            dst = log_path.with_name(f"{log_path.name}.{index}")
            if src.exists():
                src.replace(dst)
    except (PermissionError, OSError):
        # Windows 환경에서 조회/백업 프로세스가 파일을 점유 중일 때 API 크래시 방지
        return


def write_client_logs(
    entries: Sequence[ClientLogEntry],
    auth_ctx: AuthContext | None,
    *,
    log_dir: Path | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
    backup_count: int = DEFAULT_BACKUP_COUNT,
) -> int:
    """클라이언트 로그 배치를 스레드 안전하게 `client-pwa.log`에 기록하고 크기 기반 로테이션을 수행합니다.

    Args:
        entries: 기록할 클라이언트 로그 항목 시퀀스
        auth_ctx: 요청 사용자의 서버 인증 컨텍스트
        log_dir: 로그 저장 디렉터리 (생략 시 DEFAULT_LOGS_DIR)
        max_bytes: 단일 로그 파일 최대 바이트 크기 (기본 5MB)
        backup_count: 보관할 로테이션 백업 파일 수 (기본 5개)

    Returns:
        파일에 기록된 로그 라인 수
    """
    if not entries:
        return 0

    target_dir = (log_dir or DEFAULT_LOGS_DIR).resolve()
    log_path = target_dir / CLIENT_LOG_FILENAME
    now = datetime.datetime.now()
    payload_text = "\n".join(
        format_client_log_line(entry, auth_ctx=auth_ctx, timestamp=now)
        for entry in entries
    ) + "\n"
    incoming_size = len(payload_text.encode("utf-8"))

    with _WRITE_LOCK:
        target_dir.mkdir(parents=True, exist_ok=True)
        if log_path.exists():
            try:
                current_size = log_path.stat().st_size
            except OSError:
                current_size = 0
            if current_size > 0 and current_size + incoming_size > max_bytes:
                _rotate_log_files_safely(log_path, backup_count=backup_count)

        with open(log_path, "a", encoding="utf-8") as f:
            f.write(payload_text)

    return len(entries)
