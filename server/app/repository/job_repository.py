"""导入任务的查询、锁定与调度。"""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.common.errors import AppError
from app.entity.job_do import JobDO


class JobRepository:
    """写操作用同一个 Session 持有行锁，后台领取跳过已锁定任务。"""

    @staticmethod
    def get(session: Session, job_id: UUID, *, lock=False) -> JobDO:
        job = session.get(JobDO, job_id, with_for_update=lock)
        if job is None:
            raise AppError(404, "job_not_found", "导入任务不存在")
        return job

    @staticmethod
    def matching(session: Session, status: str | None, offset: int, limit: int):
        stmt = select(JobDO).order_by(JobDO.created_at.desc(), JobDO.id.desc())
        if status:
            stmt = stmt.where(JobDO.status == status)
        return session.scalars(stmt.offset(offset).limit(limit)).all()

    @staticmethod
    def next_job(session: Session) -> JobDO | None:
        return session.scalar(
            select(JobDO)
            .where(
                or_(
                    JobDO.status == "queued",
                    (JobDO.status == "running") & (JobDO.lease_until <= func.now()),
                    JobDO.pending_resume
                    & or_(JobDO.lease_until.is_(None), JobDO.lease_until <= func.now()),
                )
            )
            .order_by(JobDO.pending_resume.desc(), JobDO.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
