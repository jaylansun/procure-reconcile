"""桌面备份的真实 PG 往返和故障测试。所有清理仅针对测试夹具。"""

import errno
import json
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import delete, select

from app.common.jobs.runner import run_one
from app.common.maintenance.maintenance_gate import MaintenanceGate
from app.common.maintenance.restore import RestoreError, restore_backup
from app.common.security.passwords import new_session_token
from app.config.settings import Settings
from app.controller import maintenance_controller
from app.entity.administrator_do import AdministratorDO
from app.entity.auth_session_do import AuthSessionDO
from app.entity.checkpoint_migration_do import CheckpointMigrationDO
from app.entity.command_record_do import CommandRecordDO
from app.main import create_app
from app.persistence.model_registry import metadata
from app.persistence.schema import expected_schema_heads
from app.service.administrator_service import AdministratorService

pytestmark = pytest.mark.postgres
BASE = "/api/v1/maintenance/"


def _login(client, username, password):
    login = client.post(
        "/api/v1/auth/login",
        json={
            "username": username,
            "password": password,
            "device_name": "only-local-test",
        },
    )
    client.headers["Authorization"] = "Bearer " + login.json()["token"]


@pytest.fixture
def client(postgres_database, tmp_path):
    password = new_session_token()
    AdministratorService.initialize(postgres_database, "private-user", password)
    settings = Settings(
        _env_file=None,
        environment="test",
        instance_id="backup-source",
        database_url=postgres_database.engine.url.render_as_string(hide_password=False),
        files_dir=tmp_path / "files",
        maintenance_dir=tmp_path / "maintenance",
    )
    with TestClient(create_app(settings)) as api:
        for path in ("diagnostics", "diagnostics-file", "backup"):
            assert api.get(BASE + path).status_code == 401
        _login(api, "private-user", password)
        yield api


def _send(client, path, **fields):
    response = client.post("/api/v1/" + path, json={"command_id": str(uuid4()), **fields})
    assert response.status_code in (201, 200), response.text
    return response.json()


def _prepare_order(client):
    day = "2026-10-12"
    supplier = _send(client, "suppliers", data={"name": "样本供货商"})["id"]
    line = {
        "material_id": _send(client, "materials", data={"name": "螺母"})["id"],
        "unit_id": _send(client, "units", data={"name": "个"})["id"],
        "quantity": "5",
        "unit_price": "10",
        "basis": "tax_inclusive",
        "tax_percent": "13",
    }
    order = _send(client, "orders", supplier_id=supplier, business_date=day, lines=[line])
    path = f"orders/{order['id']}"
    _send(client, path + "/activate", expected_version=1)
    order = _send(
        client,
        path + "/events",
        expected_version=2,
        action="receive",
        business_date=day,
        order_line_id=order["lines"][0]["id"],
        arrived="5",
        accepted="5",
        problem="0",
    )
    receipt = order["receipts"][0]
    bill = _send(
        client,
        "settlements",
        data={
            "kind": "bill",
            "number": "sample",
            "supplier_id": supplier,
            "document_date": day,
            "period_start": "2026-10-01",
            "period_end": "2026-10-31",
            "lines": [line],
        },
    )
    bill_path = "settlements/" + bill["id"]
    checked = _send(
        client,
        bill_path + "/review",
        expected_version=bill["version"],
        allocations=[
            {
                "line_id": bill["lines"][0]["id"],
                "source_id": receipt["id"],
                "source_version": receipt["version"],
                "quantity": "5",
            }
        ],
    )
    frozen = _send(client, bill_path + "/confirm", expected_version=checked["version"], reasons={})
    _send(
        client,
        path + "/events",
        expected_version=3,
        action="return",
        business_date="2026-11-01",
        receipt_id=receipt["id"],
        quantity="1",
        obligation="reduce",
        category="accepted",
        reason="破损",
    )
    return frozen


def _prepare_review(client):
    data = BytesIO()
    book = Workbook()
    book.active.append(["供应商", "样本供货商"])
    book.active.append(["物料", "单位", "数量", "单价"])
    book.active.append(["螺母", "个", 5, 10])
    book.save(data)
    upload = client.post(
        "/api/v1/files?filename=private-sheet.xlsx",
        headers={"X-Command-ID": str(uuid4())},
        content=data.getvalue(),
    )
    file_id = upload.json()["file_id"]
    job = _send(client, "imports", file_id=file_id)
    assert run_one(client.app.state)
    detail = client.get("/api/v1/imports/" + job["id"]).json()
    assert detail["status"] == "review"
    return detail, data.getvalue()


def _empty_target(postgres_database):
    """仅测试夹具模拟相同迁移的空库，更换管理员并删除原有全部会话。"""
    with postgres_database.sessions.begin() as session:
        for table in reversed(metadata.sorted_tables):
            if table.name != "checkpoint_migrations":
                session.execute(delete(table))
    password = new_session_token()
    AdministratorService.initialize(postgres_database, "restore-admin", password)
    return password


def _target(client, tmp_path):
    settings = client.app.state.settings.model_copy(
        update={
            "instance_id": "target",
            "files_dir": tmp_path / "new-files",
            "maintenance_dir": tmp_path / "new-maintenance",
        }
    )
    return settings, MaintenanceGate(settings.maintenance_dir)


def test_restore_order_adjustments_and_interrupted_checkpoint(client, postgres_database, tmp_path):
    frozen = _prepare_order(client)
    job, original = _prepare_review(client)
    diagnostics = client.get(BASE + "diagnostics").json()
    assert diagnostics["contract"] == "purchasing-v1"
    assert diagnostics["api_version"] == client.get("/api/v1/system").json()["api_version"] == "1"
    assert diagnostics["schema"] == sorted(expected_schema_heads())
    assert diagnostics["jobs"] == {"review": 1}
    report = client.get(BASE + "diagnostics-file")
    assert report.json() == diagnostics
    assert "private" not in report.text and "backup-source" not in report.text
    response = client.get(BASE + "backup")
    assert response.status_code == 200, response.text[:100] if not response.is_success else ""
    assert int(response.headers["Content-Length"]) == len(response.content)
    archive = tmp_path / "business.zip"
    archive.write_bytes(response.content)
    with ZipFile(archive) as bundle, postgres_database.sessions() as session:
        assert bundle.testzip() is None
        assert "tables/administrators.copy" not in bundle.namelist()
        assert "tables/auth_sessions.copy" not in bundle.namelist()
        all_content = b"".join(bundle.read(name) for name in bundle.namelist())
        assert b"private-user" not in all_content
        assert session.get(AdministratorDO, 1).password_hash.encode() not in all_content
        assert session.scalar(select(AuthSessionDO.token_hash)).encode() not in all_content
        data = json.loads(bundle.read("manifest.json"))
        assert data["entries"]["tables/checkpoints.copy"]["rows"] > 0
        assert data["entries"]["tables/confirmations.copy"]["rows"] == 1
        assert data["entries"]["tables/adjustments.copy"]["rows"] == 1
    settings, gate = _target(client, tmp_path)
    with pytest.raises(RestoreError, match="拒绝覆盖"):
        restore_backup(postgres_database, settings, gate, archive, "target")
    assert not settings.files_dir.exists()
    password = _empty_target(postgres_database)
    assert restore_backup(postgres_database, settings, gate, archive, "target") == 1
    with TestClient(create_app(settings)) as restored:
        _login(restored, "restore-admin", password)
        assert restored.get(f"/api/v1/settlements/{frozen['id']}").json() == frozen
        adj = restored.get("/api/v1/settlements/adjustments?kind=bill").json()
        assert adj["items"][0]["remaining"] == "1"
        assert restored.get(f"/api/v1/files/{job['file_id']}/content").content == original
        detail = restored.get("/api/v1/imports/" + job["id"]).json()
        assert detail == job
        reviewed = _send(
            restored,
            f"imports/{job['id']}/review",
            expected_version=job["version"],
            data=job["candidate"],
        )
        assert reviewed["status"] == "reviewed"
        assert run_one(restored.app.state)
        assert not run_one(restored.app.state)


@pytest.mark.parametrize("field", ["sha256", "checkpoint_versions", "extra"])
def test_changed_archive_cannot_commit(client, postgres_database, tmp_path, field):
    _send(client, "suppliers", data={"name": "隔离"})
    source = client.get(BASE + "backup")
    path = tmp_path / "fault.zip"
    with ZipFile(BytesIO(source.content)) as original, ZipFile(path, "w") as broken:
        manifest = json.loads(original.read("manifest.json"))
        for name in original.namelist():
            if name != "manifest.json":
                broken.writestr(name, original.read(name))
        if field == "sha256":
            manifest["entries"]["tables/suppliers.copy"]["sha256"] = "0" * 64
        elif field == "extra":
            broken.writestr("../other", b"not-a-member")
        else:
            manifest["checkpoint_versions"] = []
        broken.writestr("manifest.json", json.dumps(manifest))
    _empty_target(postgres_database)
    settings, gate = _target(client, tmp_path)
    with pytest.raises(RestoreError):
        restore_backup(postgres_database, settings, gate, path, "target")
    with postgres_database.sessions() as session:
        assert session.scalar(select(CommandRecordDO.command_id)) is None
    assert not settings.files_dir.exists() and not (tmp_path / "other").exists()


def test_missing_object_and_disk_full_are_reported_before_success(client, monkeypatch):
    upload = client.post(
        "/api/v1/files?filename=sample.pdf",
        headers={"X-Command-ID": str(uuid4())},
        content=b"test-doc",
    ).json()
    (client.app.state.settings.files_dir / "objects" / upload["sha256"]).unlink()
    assert client.get(BASE + "backup").status_code == 503

    def full(*args, **kwargs):
        raise OSError(errno.ENOSPC, "private path")

    monkeypatch.setattr(maintenance_controller, "write_backup", full)
    response = client.get(BASE + "backup")
    assert response.status_code == 507 and "private path" not in response.text
    assert not client.app.state.maintenance_gate.is_maintenance()


def test_wrong_checkpoint_version_blocks_diagnostics_and_backup(client, postgres_database):
    with postgres_database.sessions.begin() as session:
        session.add(CheckpointMigrationDO(v=9999))
    try:
        for name in ("diagnostics", "backup"):
            response = client.get(BASE + name)
            assert response.status_code == 503
    finally:
        with postgres_database.sessions.begin() as session:
            session.execute(delete(CheckpointMigrationDO).where(CheckpointMigrationDO.v == 9999))


def test_failed_upgrade_preserves_prior_business_before_safe_retry(
    client, postgres_database, monkeypatch
):
    """旧版确认和退货调整先持久化，模拟建检查点中途失败后验证 DDL 整体回滚。"""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from langgraph.checkpoint.postgres import PostgresSaver
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import DBAPIError

    from app.entity.adjustment_do import AdjustmentDO
    from app.entity.confirmation_do import ConfirmationDO

    frozen = _prepare_order(client)
    engine = postgres_database.engine
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    config.attributes["database_url"] = engine.url.render_as_string(hide_password=False)
    try:
        command.downgrade(config, "0007_reconciliation")
        with monkeypatch.context() as patch:
            # 仅替换本次测试进程中的一条检查点 DDL，触发真实 PostgreSQL 事务失败。
            statements = list(PostgresSaver.MIGRATIONS)
            statements[3] = "SELECT 1/0"
            patch.setattr(PostgresSaver, "MIGRATIONS", statements)
            with pytest.raises(DBAPIError):
                command.upgrade(config, "head")
        inspector = inspect(engine)
        assert not inspector.has_table("import_jobs")
        assert not inspector.has_table("checkpoint_migrations")
        with postgres_database.sessions() as session:
            assert (
                session.scalar(text("SELECT version_num FROM public.alembic_version"))
                == "0007_reconciliation"
            )
            assert session.scalar(select(ConfirmationDO.snapshot)) == frozen
            assert session.scalar(select(AdjustmentDO.quantity)) == -1
    finally:
        command.upgrade(config, "head")
    assert client.get(f"/api/v1/settlements/{frozen['id']}").json() == frozen
    assert client.get(BASE + "diagnostics").json()["schema"] == sorted(expected_schema_heads())
