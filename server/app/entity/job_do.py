"""持久化导入任务。"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.entity.base_do import BaseDO


class JobDO(BaseDO):
    """原件批次、当前尝试、证据与人审历史。大字段按需加载。"""

    __tablename__ = "import_jobs"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_job_version"),
        CheckConstraint(
            "status in ('queued','running','failed','cancelled','review','reviewed','linked')",
            name="ck_job_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    file_id: Mapped[UUID] = mapped_column(ForeignKey("stored_files.file_id"), unique=True)
    filename: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), index=True)
    version: Mapped[int] = mapped_column(BigInteger, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    attempt_id: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    document_id: Mapped[UUID | None] = mapped_column(unique=True)
    error: Mapped[str | None] = mapped_column(String(500))
    events: Mapped[list] = mapped_column(JSONB, default=list)
    history: Mapped[list] = deferred(mapped_column(JSONB, default=list, nullable=False))
    reviewed: Mapped[dict | None] = mapped_column(JSONB)
    result: Mapped[dict] = deferred(mapped_column(JSONB, default=dict, nullable=False))
    previews: Mapped[dict] = deferred(mapped_column(JSONB, default=dict, nullable=False))
    pending_resume: Mapped[bool] = mapped_column(default=False)
