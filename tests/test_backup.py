import pytest
import os
import datetime
from pathlib import Path
from src.backend.config import BackupConfig, DatabaseConfig, Settings
from src.backend.services.backup_service import BackupService

@pytest.fixture
def temp_backup_dir(tmp_path):
    """임시 백업 디렉토리를 생성합니다."""
    d = tmp_path / "backups"
    d.mkdir()
    return d

@pytest.fixture
def mock_db_file(tmp_path):
    """임시 DB 파일을 생성합니다."""
    f = tmp_path / "assets.db"
    f.write_text("dummy database content")
    return f

@pytest.fixture
def backup_service(temp_backup_dir, mock_db_file):
    """테스트용 설정을 주입한 BackupService 인스턴스를 생성합니다."""
    settings = Settings(
        database=DatabaseConfig(url=f"sqlite:///{mock_db_file}"),
        backup=BackupConfig(
            interval_hours=24,
            path=str(temp_backup_dir),
            max_files=3,
        ),
    )
    return BackupService(settings=settings)

def test_should_backup_initially(backup_service, temp_backup_dir):
    """백업이 하나도 없을 때 백업을 수행해야 함을 확인합니다."""
    assert backup_service._should_backup() is True

def test_should_not_backup_within_interval(backup_service, temp_backup_dir):
    """백업 주기가 지나지 않았을 때 백업을 수행하지 않아야 함을 확인합니다."""
    # 현재 시간으로 백업 파일 생성
    now = datetime.datetime.now()
    latest_backup = temp_backup_dir / f"assets_{now.strftime('%Y%m%d_%H%M%S')}.db"
    latest_backup.write_text("old backup")
    
    assert backup_service._should_backup() is False

def test_should_backup_after_interval(backup_service, temp_backup_dir):
    """백업 주기가 지났을 때 백업을 수행해야 함을 확인합니다."""
    # 25시간 전 시간으로 백업 파일 생성 (주기 24시간)
    past = datetime.datetime.now() - datetime.timedelta(hours=25)
    past_timestamp = past.timestamp()
    old_backup = temp_backup_dir / f"assets_{past.strftime('%Y%m%d_%H%M%S')}.db"
    old_backup.write_text("old backup")
    
    # 윈도우에서는 ctime 변경이 어려우므로 mtime을 과거로 돌리고 
    # BackupService 로직에서 mtime을 사용하도록 유도하거나 utime으로 조정
    os.utime(str(old_backup), (past_timestamp, past_timestamp))
    
    assert backup_service._should_backup() is True

def test_perform_backup_creates_file(backup_service, temp_backup_dir):
    """백업 수행 시 파일이 생성되는지 확인합니다."""
    backup_service._perform_backup()
    
    backups = list(temp_backup_dir.glob("assets_*.db"))
    assert len(backups) == 1
    assert backups[0].read_text() == "dummy database content"

def test_rotate_backups_keeps_limit(backup_service, temp_backup_dir):
    """백업 파일 개수가 한도를 초과하면 가장 오래된 것을 삭제하는지 확인합니다."""
    # 3개 파일 미리 생성 (한도가 3개)
    for i in range(3):
        dt = datetime.datetime.now() - datetime.timedelta(days=i)
        f = temp_backup_dir / f"assets_{dt.strftime('%Y%m%d_%H%M%S')}.db"
        f.write_text(f"backup {i}")
        # 생성 시간 조정을 위해 파일 시간 수정 (필요 시)
    
    assert len(list(temp_backup_dir.glob("assets_*.db"))) == 3
    
    # 새로운 백업 수행 (4번째)
    backup_service._perform_backup()
    backup_service._rotate_backups()
    
    # 여전히 3개여야 함
    backups = sorted(list(temp_backup_dir.glob("assets_*.db")))
    assert len(backups) == 3


def test_backup_service_default_db_path():
    """BackupService의 기본 DB 경로가 src/assets.db를 가리키는지 확인합니다."""
    service = BackupService()
    db_path = Path(service.db_path)
    assert db_path.name == "assets.db"
    assert db_path.parent.name == "src"


def test_backup_database_file_creates_backup(tmp_path):
    """backup_database_file 함수가 지정된 DB 파일을 백업 디렉토리에 복사하는지 확인합니다."""
    from src.backend.services.backup_service import backup_database_file

    db_file = tmp_path / "custom.db"
    db_file.write_text("custom db data")

    backup_dir = tmp_path / "backups"
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text(f'[backup]\npath = "{backup_dir.as_posix()}"\n')

    backup_path = backup_database_file(db_file, settings_path=settings_file)

    assert backup_path.exists()
    assert backup_path.parent == backup_dir
    assert backup_path.name.startswith("assets_")
    assert backup_path.name.endswith(".db")
    assert backup_path.read_text() == "custom db data"


def test_backup_database_file_raises_if_file_not_found(tmp_path):
    """존재하지 않는 DB 파일을 백업하려고 하면 FileNotFoundError가 발생하는지 확인합니다."""
    from src.backend.services.backup_service import backup_database_file

    non_existent = tmp_path / "not_found.db"
    with pytest.raises(FileNotFoundError):
        backup_database_file(non_existent)


def test_backup_service_respects_settings_path_and_database_url(tmp_path, monkeypatch):
    """BackupService가 SETTINGS_PATH 환경변수와 database.url을 존중하는지 검증합니다."""
    custom_db = tmp_path / "custom_dir" / "my_assets.db"
    custom_db.parent.mkdir(parents=True)
    custom_db.write_text("custom db")
    custom_backups = tmp_path / "custom_backups"

    settings_file = tmp_path / "custom_settings.toml"
    settings_file.write_text(
        f'[database]\nurl = "sqlite:///{custom_db.as_posix()}"\n'
        f'[backup]\ninterval_hours = 12\npath = "{custom_backups.as_posix()}"\nmax_files = 5\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("SETTINGS_PATH", str(settings_file))

    service = BackupService()
    assert Path(service.db_path) == custom_db
    assert service.backup_dir == custom_backups
    assert service.interval_hours == 12
    assert service.max_files == 5


def test_backup_database_file_accepts_injected_settings_without_toml(tmp_path, monkeypatch):
    """settings.toml 파일이 없어도 backup_database_file이 주입된 Settings로 동작하는지 검증합니다."""
    from src.backend.services.backup_service import backup_database_file

    monkeypatch.setenv("SETTINGS_PATH", str(tmp_path / "missing.toml"))
    db_file = tmp_path / "injected.db"
    db_file.write_text("injected db data")
    backup_dir = tmp_path / "injected_backups"

    injected = Settings(
        database=DatabaseConfig(url=f"sqlite:///{db_file}"),
        backup=BackupConfig(path=str(backup_dir)),
    )
    backup_path = backup_database_file(db_file, settings=injected)

    assert backup_path.exists()
    assert backup_path.parent == backup_dir
    assert backup_path.read_text() == "injected db data"
