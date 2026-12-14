"""受认证的原件导入、证据预览、任务状态和字段复核。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.common.commands.http import CommandExecutorDep, command_response
from app.common.dependencies import ActorDep, AuthDep, SessionDep
from app.common.errors import AppError
from app.domain.dto.create_job_dto import CreateJobDTO
from app.domain.dto.review_job_dto import ReviewJobDTO
from app.domain.dto.source_key_dto import SourceKeyDTO
from app.domain.dto.versioned_command_dto import VersionedCommandDTO
from app.domain.qo.job_list_qo import JobListQO
from app.domain.vo.job_detail_vo import JobDetailVO
from app.domain.vo.job_list_vo import JobListVO
from app.domain.vo.job_vo import JobVO
from app.repository.job_repository import JobRepository
from app.service.job_service import JobService, summary

router = APIRouter(prefix="/api/v1/imports", tags=["原件导入与字段复核"])


@router.post("", status_code=201, response_model=JobVO, responses={200: {"model": JobVO}})
def create_job(command: CreateJobDTO, actor: ActorDep, executor: CommandExecutorDep):
    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation="imports.create",
            payload=command.command_payload(),
            actor_id=actor.id,
            sources=[SourceKeyDTO("import-file", str(command.file_id))],
            handler=lambda context: JobService.create(context, command.file_id),
        )
    )


@router.get("", response_model=JobListVO)
def list_jobs(
    session: SessionDep,
    _auth: AuthDep,
    query: Annotated[JobListQO, Query()],
):
    items = JobRepository.matching(session, query.status, query.offset, query.limit)
    return {"items": [summary(job) for job in items], "offset": query.offset, "limit": query.limit}


@router.get("/model")
def model_status(request: Request, _auth: AuthDep):
    settings = request.app.state.import_settings
    return {
        "configured": settings.configured,
        "model": settings.model_name or None,
        "vision": settings.model_vision,
    }


@router.get("/{job_id}", response_model=JobDetailVO, response_model_exclude_unset=True)
def get_job(job_id: UUID, session: SessionDep, _auth: AuthDep):
    return JobService.detail(session, job_id)


@router.get("/{job_id}/pages/{page}")
def preview(job_id: UUID, page: int, session: SessionDep, _auth: AuthDep):
    job = JobRepository.get(session, job_id)
    image = job.previews.get(str(page))
    if not image:
        raise AppError(404, "page_not_found", "该页面没有预览")
    return {"image": image}


def _change(command, job_id, action, actor, executor):
    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation=f"imports.{action}",
            payload={"job_id": str(job_id), **command.command_payload()},
            actor_id=actor.id,
            sources=[SourceKeyDTO("import", str(job_id))],
            handler=lambda context: JobService.change(context, job_id, command, action),
        )
    )


@router.post("/{job_id}/review", response_model=JobVO)
def review(job_id: UUID, command: ReviewJobDTO, actor: ActorDep, executor: CommandExecutorDep):
    return _change(command, job_id, "review", actor, executor)


@router.post("/{job_id}/cancel", response_model=JobVO)
def cancel(
    job_id: UUID, command: VersionedCommandDTO, actor: ActorDep, executor: CommandExecutorDep
):
    return _change(command, job_id, "cancel", actor, executor)


@router.post("/{job_id}/retry", response_model=JobVO)
def retry(
    job_id: UUID, command: VersionedCommandDTO, actor: ActorDep, executor: CommandExecutorDep
):
    return _change(command, job_id, "retry", actor, executor)
