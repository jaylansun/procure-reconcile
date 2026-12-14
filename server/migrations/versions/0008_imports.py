"""原件任务与 LangGraph PostgreSQL 受控检查点迁移。"""

import sqlalchemy as sa
from alembic import op
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008_imports"
down_revision = "0007_reconciliation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """使用适配器固定的前十版结构，空表在本次 DDL 事务内建普通索引。"""
    op.create_table(
        "import_jobs",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "file_id", sa.UUID(), sa.ForeignKey("stored_files.file_id"), unique=True, nullable=False
        ),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("attempt_id", sa.UUID()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("document_id", sa.UUID(), unique=True),
        sa.Column("error", sa.String(500)),
        sa.Column("events", JSONB, nullable=False),
        sa.Column("history", JSONB, nullable=False),
        sa.Column("reviewed", JSONB),
        sa.Column("result", JSONB, nullable=False),
        sa.Column("previews", JSONB, nullable=False),
        sa.Column("pending_resume", sa.Boolean(), nullable=False),
        sa.CheckConstraint("version >= 1", name="ck_job_version"),
        sa.CheckConstraint(
            "status in ('queued','running','failed','cancelled','review','reviewed','linked')",
            name="ck_job_status",
        ),
    )
    op.create_index("ix_import_jobs_status", "import_jobs", ["status"])
    for version, statement in enumerate(PostgresSaver.MIGRATIONS[:10]):
        op.execute(statement.replace("CONCURRENTLY ", "").replace("IF NOT EXISTS ", ""))
        op.execute(f"INSERT INTO checkpoint_migrations(v) VALUES ({version})")


def downgrade() -> None:
    """回退前须由发布控制器验证备份。"""
    for name in (
        "checkpoint_writes",
        "checkpoint_blobs",
        "checkpoints",
        "checkpoint_migrations",
        "import_jobs",
    ):
        op.drop_table(name)
