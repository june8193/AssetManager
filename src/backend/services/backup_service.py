import os
import shutil
import datetime
import glob
from pathlib import Path
from typing import Optional

from ..config import PROJECT_ROOT, Settings, resolve_settings


def backup_database_file(
    db_path: str | Path,
    settings_path: Optional[str | Path] = None,
    settings: Optional[Settings] = None,
) -> Path:
    """지정된 SQLite DB 파일을 설정된 백업 디렉토리에 assets_YYYYMMDD_HHMMSS.db 형식으로 복사 백업합니다.

    Args:
        db_path (str | Path): 백업 대상 SQLite DB 파일 경로.
        settings_path (Optional[str | Path]): 설정 파일 경로 (생략 시 통합 설정 로더 사용).
        settings (Optional[Settings]): 주입할 통합 설정 객체.

    Returns:
        Path: 생성된 백업 파일 경로.

    Raises:
        FileNotFoundError: 대상 DB 파일이 존재하지 않는 경우.
    """
    src_file = Path(db_path)
    if not src_file.exists() or not src_file.is_file():
        raise FileNotFoundError(f"백업 대상 DB 파일을 찾을 수 없습니다: {db_path}")

    backup_config = resolve_settings(settings=settings, settings_path=settings_path).backup
    backup_dir = Path(backup_config.path)
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_path = backup_dir / f"assets_{timestamp}.db"

    shutil.copy2(src_file, dest_path)
    return dest_path


class BackupService:
    """데이터베이스 파일의 주기적인 백업을 관리하는 서비스 클래스입니다."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        settings_path: Optional[str | Path] = None,
        db_path: Optional[str | Path] = None,
    ):
        """BackupService를 초기화합니다 (생성자에서 파일 I/O를 수행하지 않습니다).

        Args:
            settings: 주입할 통합 설정 객체 (생략 시 지연 로드).
            settings_path: 명시적 설정 파일 경로 (생략 시 통합 설정 로더 사용).
            db_path: 명시적 DB 파일 경로 (생략 시 settings.database.url에서 해석).
        """
        self._settings: Optional[Settings] = settings
        self._settings_path: Optional[str | Path] = settings_path
        self._db_path_override: Optional[str] = str(db_path) if db_path is not None else None

    def _get_settings(self) -> Settings:
        """통합 설정(Settings) 객체를 반환합니다."""
        if self._settings is None:
            self._settings = resolve_settings(settings_path=self._settings_path)
        return self._settings

    @property
    def db_path(self) -> str:
        """백업 대상 SQLite DB 파일 경로를 반환합니다."""
        if self._db_path_override is not None:
            return self._db_path_override
        resolved = self._get_settings().database.get_sqlite_path()
        if resolved is not None:
            return str(resolved)
        return str(PROJECT_ROOT / "src" / "assets.db")

    @db_path.setter
    def db_path(self, value: str | Path) -> None:
        """백업 대상 DB 파일 경로를 명시적으로 설정합니다."""
        self._db_path_override = str(value)

    @property
    def backup_dir(self) -> Path:
        """백업 저장 디렉토리 경로를 반환합니다."""
        return Path(self._get_settings().backup.path)

    @property
    def interval_hours(self) -> int:
        """백업 주기(시간)를 반환합니다."""
        return self._get_settings().backup.interval_hours

    @property
    def max_files(self) -> int:
        """보관할 최대 백업 파일 개수를 반환합니다."""
        return self._get_settings().backup.max_files

    @staticmethod
    def backup_database_file(
        db_path: str | Path,
        settings_path: Optional[str | Path] = None,
        settings: Optional[Settings] = None,
    ) -> Path:
        """지정된 SQLite DB 파일을 즉시 백업합니다."""
        return backup_database_file(db_path, settings_path=settings_path, settings=settings)

    def check_and_backup(self):
        """백업 주기를 확인하고 필요한 경우 백업을 수행합니다."""
        if self._should_backup():
            print(f"[INFO] 백업 주기가 도래하여 백업을 시작합니다. (대상: {self.db_path})")
            try:
                self._perform_backup()
                self._rotate_backups()
                print("[INFO] 백업 및 로테이션이 완료되었습니다.")
            except Exception as e:
                print(f"[ERROR] 백업 중 오류 발생: {e}")
        else:
            print("[INFO] 최근 백업이 최신 상태입니다. 백업을 건너뜁니다.")

    def _should_backup(self) -> bool:
        """마지막 백업 시간과 비교하여 백업이 필요한지 확인합니다.

        Returns:
            bool: 백업이 필요하면 True, 아니면 False.
        """
        if not self.backup_dir.exists():
            return True

        # assets_*.db 형식의 파일 중 가장 최근 파일 찾기
        backups = glob.glob(str(self.backup_dir / "assets_*.db"))
        if not backups:
            return True

        latest_backup = max(backups, key=os.path.getmtime)
        last_backup_time = datetime.datetime.fromtimestamp(os.path.getmtime(latest_backup))

        # 현재 시간과 비교
        diff = datetime.datetime.now() - last_backup_time
        return diff.total_seconds() >= (self.interval_hours * 3600)

    def _perform_backup(self):
        """실제 파일 복사를 통해 백업을 생성합니다."""
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"DB 파일을 찾을 수 없습니다: {self.db_path}")

        if not self.backup_dir.exists():
            self.backup_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dest_path = self.backup_dir / f"assets_{timestamp}.db"

        shutil.copy2(self.db_path, dest_path)

    def _rotate_backups(self):
        """최대 백업 개수를 초과한 오래된 파일을 삭제합니다."""
        backups = sorted(glob.glob(str(self.backup_dir / "assets_*.db")), key=os.path.getmtime)

        if len(backups) > self.max_files:
            num_to_delete = len(backups) - self.max_files
            for i in range(num_to_delete):
                try:
                    os.remove(backups[i])
                    print(f"[INFO] 오래된 백업 파일을 삭제했습니다: {backups[i]}")
                except Exception as e:
                    print(f"[WARN] 백업 파일 삭제 실패: {e}")

if __name__ == "__main__":
    # 직접 실행 시 테스트
    service = BackupService()
    service.check_and_backup()
