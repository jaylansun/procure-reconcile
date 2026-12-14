"""检查应用、Alembic 与工作流兼容性，不采集连接、凭据和单据内容。"""

from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import Connection, func, select, text

from app.common.api_contract import API_VERSION, PURCHASING_CONTRACT
from app.common.errors import AppError
from app.domain.vo.diagnostics_vo import DiagnosticsVO
from app.entity.checkpoint_migration_do import CheckpointMigrationDO
from app.entity.job_do import JobDO
from app.persistence.schema import expected_schema_heads


def versions(connection: Connection) -> dict:
    """数据库版本必须与本次运行的服务代码和锁定适配器完全匹配。"""
    schema = sorted(connection.scalars(text("SELECT version_num FROM public.alembic_version")))
    checkpoints = sorted(connection.scalars(select(CheckpointMigrationDO.v)))
    if schema != sorted(expected_schema_heads()) or checkpoints != list(
        range(len(PostgresSaver.MIGRATIONS))
    ):
        raise AppError(503, "schema_mismatch", "数据库或检查点版本不匹配，请先核对迁移记录")
    return {
        "schema": schema,
        "checkpoint_versions": checkpoints,
        "postgres_major": connection.dialect.server_version_info[0],
        "contract": PURCHASING_CONTRACT,
        "api_version": API_VERSION,
    }


def diagnostics(connection: Connection, environment: str, app_version: str) -> DiagnosticsVO:
    """只聚合任务状态，错误数取 failed 分组，不返回原始错误信息。"""
    groups = connection.execute(select(JobDO.status, func.count()).group_by(JobDO.status))
    return DiagnosticsVO(
        **versions(connection),
        environment=environment,
        app_version=app_version,
        jobs={status: count for status, count in groups},
    )
