"""将桌面导出的可信备份恢复至同版本、已迁移且业务为空的隔离实例。"""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from psycopg import sql
from sqlalchemy import Connection, func, select

from app.common.maintenance.backup import (
    CHUNK,
    FORMAT,
    MANIFEST,
    MAX_MANIFEST,
    MAX_UNPACKED,
    configure_copy,
    copy_statement,
    file_index,
    tables,
)
from app.common.maintenance.diagnostics import versions
from app.common.maintenance.maintenance_gate import MaintenanceGate
from app.common.storage.file_store import FileStore
from app.config.settings import Settings
from app.entity.administrator_do import AdministratorDO
from app.persistence.database import DatabaseManager
from app.persistence.model_registry import metadata


class RestoreError(ValueError):
    """可显示给管理员的受控失败原因，绝不回显备份内容或连接参数。"""


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RestoreError("清单包含重复字段")
        result[key] = value
    return result


def _manifest(archive: ZipFile, settings: Settings, conn: Connection) -> dict:
    infos = archive.infolist()
    names = {info.filename for info in infos}
    if (
        MANIFEST not in names
        or len(names) != len(infos)
        or archive.getinfo(MANIFEST).file_size > MAX_MANIFEST
        or sum(info.file_size for info in infos) > MAX_UNPACKED
        or any(
            info.compress_type not in (ZIP_DEFLATED, ZIP_STORED) or info.flag_bits & 1
            for info in infos
        )
    ):
        raise RestoreError("压缩包格式或容量不受支持")
    manifest = json.loads(archive.read(MANIFEST), object_pairs_hook=_unique)
    if (
        not isinstance(manifest, dict)
        or manifest.get("format") != FORMAT
        or any(manifest.get(k) != v for k, v in versions(conn).items())
    ):
        raise RestoreError("备份格式、迁移、检查点或 PostgreSQL 版本不匹配")
    if (
        not manifest.get("origin")
        or manifest["origin"] == hashlib.sha256(settings.instance_id.encode()).hexdigest()
    ):
        raise RestoreError("恢复目标须使用独立实例标识")
    entries = manifest.get("entries")
    if not isinstance(entries, dict) or set(entries) != names - {MANIFEST}:
        raise RestoreError("压缩包与清单不符")
    for name, entry in entries.items():
        if (
            not isinstance(entry, dict)
            or type(entry.get("bytes")) is not int
            or entry["bytes"] != archive.getinfo(name).file_size
        ):
            raise RestoreError("清单长度不匹配")
    return entries


def _checked_chunks(archive: ZipFile, name: str, entry: dict) -> Iterator[bytes]:
    digest = hashlib.sha256()
    size = 0
    with archive.open(name) as stream:
        while chunk := stream.read(CHUNK):
            size += len(chunk)
            digest.update(chunk)
            yield chunk
    if size != entry["bytes"] or digest.hexdigest() != entry.get("sha256"):
        raise RestoreError("备份条目长度或摘要不匹配")


def _copy_tables(conn: Connection, archive: ZipFile, entries: dict) -> None:
    selected = tables()
    with conn.connection.driver_connection.cursor() as cursor:
        # 空库检查和导入同一事务持锁，不能在检查后被其他客户端抢先写入。
        locks = sql.SQL(", ").join(sql.Identifier("public", t.name) for t in metadata.sorted_tables)
        cursor.execute(sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE NOWAIT").format(locks))
        if conn.scalar(select(AdministratorDO.id)) != 1:
            raise RestoreError("请在隔离库中先初始化管理员")
        for table in [*selected, metadata.tables["auth_sessions"]]:
            if conn.execute(select(1).select_from(table).limit(1)).first():
                raise RestoreError("恢复目标已有业务数据或会话，拒绝覆盖")
        for table in selected:
            name = f"tables/{table.name}.copy"
            entry = entries.get(name)
            if not entry or type(entry.get("rows")) is not int:
                raise RestoreError("缺少必需数据表或行数")
            with cursor.copy(copy_statement(table, importing=True)) as data:
                for chunk in _checked_chunks(archive, name, entry):
                    data.write(chunk)
            if conn.scalar(select(func.count()).select_from(table)) != entry["rows"]:
                raise RestoreError("导入行数校验失败")
        conn.exec_driver_sql("SET CONSTRAINTS ALL IMMEDIATE")


def _copy_files(conn: Connection, settings: Settings, archive: ZipFile, entries: dict) -> int:
    files = file_index(conn)
    names = {f"tables/{table.name}.copy" for table in tables()}
    if set(entries) != names | {f"objects/{digest}" for digest in files}:
        raise RestoreError("附件清单与数据库登记不一致")
    # 仅创建全新目录。遇到提交结果不明的连接异常，也不删除可能已被引用的原件。
    settings.files_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    store = FileStore(settings.files_dir, settings.max_file_bytes)
    for digest, size in files.items():
        name = f"objects/{digest}"
        staged = store.stage(_checked_chunks(archive, name, entries[name]))
        try:
            if staged.sha256 != digest or staged.size_bytes != size:
                raise RestoreError("附件摘要与数据库登记不一致")
            store.publish(staged)
        finally:
            store.discard(staged)
    return len(files)


def restore_backup(
    database: DatabaseManager,
    settings: Settings,
    gate: MaintenanceGate,
    path: Path,
    target_instance: str,
) -> int:
    """仅离线 CLI 使用。同版本全量恢复，禁止更改正式库或复用已有附件目录。"""
    if (
        not database.engine
        or settings.environment == "production"
        or not settings.instance_id
        or settings.instance_id != target_instance
    ):
        raise RestoreError("请显式指定独立的非生产目标实例")
    if settings.files_dir.exists() or settings.files_dir.is_symlink():
        raise RestoreError("目标附件目录必须尚未创建")
    with gate.backup_window(), ZipFile(path) as archive, database.engine.begin() as conn:
        configure_copy(conn)
        entries = _manifest(archive, settings, conn)
        _copy_tables(conn, archive, entries)
        return _copy_files(conn, settings, archive, entries)
