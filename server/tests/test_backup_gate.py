"""验证在线导出使用同一写入门禁，失败也不清除发布标记。"""

from unittest.mock import Mock

import pytest

from app.common.errors import AppError
from app.common.maintenance.backup import tables
from app.common.maintenance.maintenance_gate import MaintenanceGate
from app.common.maintenance.restore import RestoreError, restore_backup
from app.config.settings import Settings


def test_export_waits_for_writers_and_release_marker_wins(tmp_path):
    gate = MaintenanceGate(tmp_path)
    with gate.writer(), pytest.raises(AppError), gate.backup_window(timeout_seconds=0):
        pytest.fail("写入尚未排空")
    with gate.backup_window():
        with pytest.raises(AppError), gate.writer(timeout_seconds=0):
            pytest.fail("备份期间不能写入")
        gate.set_maintenance(True, release_id="controlled-release")
        marker = gate.marker_path.read_bytes()
        with pytest.raises(TimeoutError), gate.exclusive(timeout_seconds=0):
            pytest.fail("发布独占必须等待导出")
    assert gate.marker_path.read_bytes() == marker
    with pytest.raises(AppError), gate.backup_window(timeout_seconds=0):
        pytest.fail("发布维护期间不能发起导出")
    with gate.exclusive(timeout_seconds=0):
        gate.set_maintenance(False)


def test_failed_export_releases_lock_without_leaving_maintenance(tmp_path):
    gate = MaintenanceGate(tmp_path)
    with pytest.raises(OSError), gate.backup_window():
        raise OSError("模拟磁盘失败")
    with gate.writer(timeout_seconds=0):
        assert not gate.is_maintenance()


@pytest.mark.parametrize("reason", ["production", "mismatched", "occupied"])
def test_wrong_restore_destination_never_opens_database(tmp_path, reason):
    database = Mock()
    gate = MaintenanceGate(tmp_path / "maintenance")
    settings = Settings(
        _env_file=None, instance_id="isolated", environment="test", files_dir=tmp_path / "new-files"
    )
    if reason == "occupied":
        settings.files_dir.mkdir()
    if reason == "production":
        settings.environment = "production"
    with pytest.raises(RestoreError):
        restore_backup(
            database,
            settings,
            gate,
            tmp_path / "example.zip",
            "another" if reason == "mismatched" else "isolated",
        )
    database.engine.begin.assert_not_called()


def test_whitelist_preserves_business_but_excludes_credentials():
    names = {table.name for table in tables()}
    assert names.isdisjoint({"administrators", "auth_sessions", "checkpoint_migrations"})
    assert {
        "adjustments",
        "confirmations",
        "audit_events",
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
        "import_jobs",
        "stored_files",
        "command_records",
    } <= names
