"""可移植业务备份，使用受控的 PG COPY 流和按摘要寻址的原件。"""

import hashlib
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import BinaryIO
from zipfile import ZIP_DEFLATED, ZipFile

from psycopg import sql
from sqlalchemy import Connection, Table, func, select

from app.common.errors import AppError
from app.common.maintenance.diagnostics import versions
from app.common.maintenance.maintenance_gate import MaintenanceGate
from app.common.storage.file_store import FileStore
from app.config.settings import Settings
from app.entity.stored_file_do import StoredFileDO
from app.persistence.database import DatabaseManager
from app.persistence.model_registry import metadata

FORMAT = "procure-copy-v1"
MANIFEST = "manifest.json"
MAX_MANIFEST = 8 * 1024 * 1024
MAX_UNPACKED = 64 * 1024**3
CHUNK = 1024 * 1024
# 新版本新增表须显式决定是否能带出，避免自动把凭据装进桌面备份。
_DATA = frozenset(
    {
        "suppliers",
        "materials",
        "units",
        "conversions",
        "orders",
        "order_lines",
        "receipts",
        "fulfilment_events",
        "settlements",
        "allocations",
        "confirmations",
        "adjustments",
        "command_records",
        "audit_events",
        "stored_files",
        "import_jobs",
        "checkpoints",
        "checkpoint_blobs",
        "checkpoint_writes",
    }
)
_EXCLUDED = frozenset({"administrators", "auth_sessions", "checkpoint_migrations"})


def tables() -> list[Table]:
    """固定表、列及外键拓扑，恢复时绝不使用外部提供的 SQL 名称。"""
    if set(metadata.tables) != _DATA | _EXCLUDED:
        raise AppError(503, "backup_schema", "备份清单与当前业务表不一致，请检查服务版本")
    return [table for table in metadata.sorted_tables if table.name in _DATA]


def copy_statement(table: Table, *, importing: bool = False) -> sql.Composed:
    direction = sql.SQL("FROM STDIN" if importing else "TO STDOUT")
    return sql.SQL("COPY {} ({}) {} WITH (FORMAT TEXT, ENCODING 'UTF8')").format(
        sql.Identifier("public", table.name),
        sql.SQL(", ").join(sql.Identifier(col.name) for col in table.columns),
        direction,
    )


def configure_copy(connection: Connection) -> None:
    """固定日期、时区与二进制表示，避免客户端本地格式产生歧义。"""
    connection.exec_driver_sql("SET LOCAL DateStyle TO ISO, YMD")
    connection.exec_driver_sql("SET LOCAL TIME ZONE 'UTC'")
    connection.exec_driver_sql("SET LOCAL bytea_output = 'hex'")


def file_index(connection: Connection) -> dict[str, int]:
    rows = connection.execute(select(StoredFileDO.sha256, StoredFileDO.size_bytes))
    return {digest: size for digest, size in rows}


def _add(archive: ZipFile, name: str, chunks: Iterable[bytes]) -> dict:
    digest = hashlib.sha256()
    size = 0
    with archive.open(name, "w", force_zip64=True) as output:
        for chunk in chunks:
            digest.update(chunk)
            size += len(chunk)
            output.write(chunk)
    return {"sha256": digest.hexdigest(), "bytes": size}


def write_backup(
    database: DatabaseManager, settings: Settings, gate: MaintenanceGate, stream: BinaryIO
) -> None:
    """排空写者后导出一致视图，生成完整 ZIP 才放行，客户端下载不占用锁。"""
    if not database.engine or not settings.instance_id:
        raise AppError(503, "backup_configuration", "服务尚未配置完成")
    with gate.backup_window(), database.engine.connect() as conn:
        conn.execution_options(isolation_level="REPEATABLE READ")
        with (
            conn.begin(),
            ZipFile(stream, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive,
        ):
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            configure_copy(conn)
            manifest = {
                **versions(conn),
                "format": FORMAT,
                "created_at": datetime.now(UTC).isoformat(),
                "origin": hashlib.sha256(settings.instance_id.encode()).hexdigest(),
                "entries": {},
            }
            entries = manifest["entries"]
            with conn.connection.driver_connection.cursor() as cursor:
                for table in tables():
                    name = f"tables/{table.name}.copy"
                    count = conn.scalar(select(func.count()).select_from(table))
                    with cursor.copy(copy_statement(table)) as data:
                        entries[name] = {**_add(archive, name, data), "rows": count}
            store = FileStore(settings.files_dir, settings.max_file_bytes)
            for digest, size in file_index(conn).items():
                name = f"objects/{digest}"
                with store.open(digest) as source:
                    record = _add(archive, name, iter(lambda: source.read(CHUNK), b""))
                if record["sha256"] != digest or record["bytes"] != size:
                    raise AppError(503, "backup_file_integrity", "原件校验失败，请检查附件存储")
                entries[name] = record
            data = json.dumps(manifest, sort_keys=True).encode()
            total = sum(record["bytes"] for record in entries.values()) + len(data)
            if len(data) > MAX_MANIFEST or total > MAX_UNPACKED:
                raise AppError(413, "backup_limit", "超出桌面备份容量，请改用受控服务备份")
            archive.writestr(MANIFEST, data)
