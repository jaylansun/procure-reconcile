"""任务命令、复核修订与单据草稿的原子关联。"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.commands.command_context import CommandContext
from app.common.errors import AppError
from app.domain.dto.audit_change_dto import AuditChangeDTO
from app.domain.dto.command_result_dto import CommandResultDTO
from app.domain.dto.review_job_dto import ReviewJobDTO
from app.domain.dto.versioned_command_dto import VersionedCommandDTO
from app.entity.job_do import JobDO
from app.entity.stored_file_do import StoredFileDO
from app.repository.job_repository import JobRepository


def transition(job: JobDO, status: str, error: str | None = None):
    """当前状态和事件序号原子递增，轮询断线后可按版本补齐。"""
    job.status = status
    job.version += 1
    job.error = error
    job.events = [
        *job.events,
        {
            "status": status,
            "at": datetime.now(UTC).isoformat(),
            "seq": job.version,
            "attempt_id": str(job.attempt_id) if job.attempt_id else None,
            "error": error,
        },
    ]
    if status != "running":
        job.lease_until = None


def summary(job: JobDO):
    return {
        "id": str(job.id),
        "file_id": str(job.file_id),
        "filename": job.filename,
        "status": job.status,
        "version": job.version,
        "error": job.error,
        "document_id": str(job.document_id) if job.document_id else None,
        "created_at": job.created_at.isoformat(),
        "reviewed": job.reviewed,
    }


def _audit(context: CommandContext, job: JobDO):
    context.audit(
        AuditChangeDTO(
            target_type="import",
            target_id=str(job.id),
            before_version=job.version - 1 if job.version > 1 else None,
            after_version=job.version,
            details={"file_id": str(job.file_id), "status": job.status},
        )
    )


class JobService:
    """一份原件只创建一个可恢复任务，不把字段审核等同于对账确认。"""

    @staticmethod
    def create(context: CommandContext, file_id: UUID):
        session = context.session
        original = session.get(StoredFileDO, file_id)
        if original is None:
            raise AppError(404, "file_not_found", "请先上传原件")
        existing = session.scalar(select(JobDO).where(JobDO.file_id == file_id))
        if existing:
            return CommandResultDTO(200, summary(existing))
        job = JobDO(file_id=file_id, filename=original.original_name, version=0, events=[])
        transition(job, "queued")
        session.add(job)
        session.flush()
        _audit(context, job)
        return CommandResultDTO(201, summary(job))

    @staticmethod
    def change(context: CommandContext, job_id: UUID, command: VersionedCommandDTO, action: str):
        job = JobRepository.get(context.session, job_id, lock=True)
        context.expect_version(job.version, command.expected_version)
        if action == "cancel" and job.status in ("queued", "running", "review"):
            transition(job, "cancelled")
        elif action == "retry" and job.status in ("cancelled", "failed"):
            # 手动重试创建新输入版本。仅同一版本崩溃恢复时可复用旧计算。
            job.attempt_id = None
            job.result = {}
            job.previews = {}
            transition(job, "queued")
        elif isinstance(command, ReviewJobDTO) and job.status in ("review", "reviewed"):
            reviewed = command.data.model_dump(mode="json")
            available = {e["id"] for e in job.result["evidence"]}
            for part in [reviewed, *reviewed["lines"]]:
                if set(part["evidence_ids"]) - available:
                    raise AppError(422, "unknown_evidence", "复核引用的证据不属于该原件")
            if not reviewed["lines"]:
                raise AppError(422, "missing_lines", "请至少核实一行明细")
            job.reviewed = reviewed
            job.pending_resume = True
            transition(job, "reviewed")
            job.history = [
                *job.history,
                {"version": job.version, "fields": reviewed, "actor_id": context.actor_id},
            ]
        else:
            raise AppError(409, "job_state", "当前任务状态不允许执行此操作")
        _audit(context, job)
        return CommandResultDTO(200, summary(job))

    @staticmethod
    def detail(session: Session, job_id: UUID):
        job = JobRepository.get(session, job_id)
        result = {
            "provider": "",
            "issues": [],
            "pages": [],
            "evidence": [],
            "candidate": {"lines": []},
            **job.result,
        }
        number = (job.reviewed or result["candidate"]).get("number")
        if number:
            other = session.scalar(
                select(JobDO.id)
                .where(JobDO.id != job.id, JobDO.reviewed["number"].astext == number)
                .limit(1)
            )
            if other:
                result["issues"] = [*result["issues"], "发现相同编号的已复核原件，请核实是否重复"]
        return {**summary(job), **result, "events": job.events, "history": job.history}

    @staticmethod
    def link_draft(
        context: CommandContext, import_id: UUID, import_version: int, document_id: UUID, data: dict
    ) -> UUID:
        """由单据服务在创建草稿的原事务内调用，失败随草稿一起回滚。"""
        job = JobRepository.get(context.session, import_id, lock=True)
        context.expect_version(job.version, import_version)
        if job.status != "reviewed" or job.document_id or not job.reviewed:
            raise AppError(409, "job_not_reviewed", "导入任务尚未复核或已经关联单据")
        job.document_id = document_id
        transition(job, "linked")
        job.history = [
            *job.history,
            {"version": job.version, "draft": data, "actor_id": context.actor_id},
        ]
        _audit(context, job)
        return job.file_id
