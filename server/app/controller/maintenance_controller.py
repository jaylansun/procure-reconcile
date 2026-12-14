"""采购契约握手、脱敏诊断包及只读备份。"""

import errno
import tempfile
from collections.abc import Iterator

from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse
from psycopg import Error as DriverError
from starlette.background import BackgroundTask

from app.common.dependencies import ActorDep, AuthDep, SessionDep
from app.common.errors import AppError
from app.common.maintenance.backup import CHUNK, write_backup
from app.common.maintenance.diagnostics import diagnostics
from app.common.storage.file_store import StorageError
from app.domain.vo.diagnostics_vo import DiagnosticsVO

router = APIRouter(prefix="/api/v1/maintenance", tags=["诊断与备份"])


@router.get("/diagnostics", response_model=DiagnosticsVO)
def read_diagnostics(request: Request, session: SessionDep, _auth: AuthDep) -> DiagnosticsVO:
    """认证后检查完整兼容性，不返回账号、文件名、原文或配置。"""
    return diagnostics(
        session.connection(), request.app.state.settings.environment, request.app.version
    )


@router.get("/diagnostics-file", response_model=DiagnosticsVO)
def download_diagnostics(request: Request, session: SessionDep, _auth: AuthDep) -> Response:
    """提供与在线检查相同的最小诊断信息。"""
    report = read_diagnostics(request, session, _auth)
    return Response(
        report.model_dump_json(indent=2, by_alias=True),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="procure-diagnostics.json"'},
    )


@router.get(
    "/backup",
    response_class=StreamingResponse,
    responses={
        200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
def backup(request: Request, _actor: ActorDep) -> Response:
    """认证结束后再独占维护锁。临时 ZIP 成功封存后才返回 200。"""
    state = request.app.state
    try:
        stream = tempfile.TemporaryFile(mode="w+b")
        try:
            write_backup(state.database, state.settings, state.maintenance_gate, stream)
            stream.flush()
            size = stream.tell()
            stream.seek(0)
        except BaseException:
            stream.close()
            raise
    except OSError as exc:
        if exc.errno in (errno.ENOSPC, errno.EDQUOT):
            raise AppError(
                507, "backup_storage_full", "服务端备份空间不足，请检查可用空间"
            ) from None
        raise AppError(503, "backup_storage", "备份写入失败，请检查服务端存储") from None
    except StorageError:
        raise AppError(503, "backup_integrity", "原件缺失或损坏，请核对附件存储") from None
    except DriverError:
        raise AppError(503, "backup_database", "备份中断，请检查数据库兼容性和连接") from None

    def content() -> Iterator[bytes]:
        with stream:
            while chunk := stream.read(CHUNK):
                yield chunk

    return StreamingResponse(
        content(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="procure-backup.zip"',
            "Content-Length": str(size),
            "X-Content-Type-Options": "nosniff",
        },
        background=BackgroundTask(stream.close),
    )
