"""核对工作台。同一维度内重复请求和并发确认共用稳定来源锁。"""

import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from app.common.commands.http import CommandExecutorDep, command_response
from app.common.dependencies import ActorDep, AuthDep, SessionDep
from app.common.errors import AppError
from app.domain.dto.confirm_settlement_dto import ConfirmSettlementDTO
from app.domain.dto.register_omission_dto import RegisterOmissionDTO
from app.domain.dto.review_settlement_dto import ReviewSettlementDTO
from app.domain.dto.save_settlement_dto import SaveSettlementDTO
from app.domain.dto.source_key_dto import SourceKeyDTO
from app.domain.qo.settlement_list_qo import SettlementListQO
from app.domain.vo.settlement_vo import SettlementVO
from app.service.adjustment_service import AdjustmentService
from app.service.reconciliation_service import ReconciliationService
from app.service.settlement_report_service import SettlementReportService
from app.service.source_candidate_service import SourceCandidateService

router = APIRouter(prefix="/api/v1/settlements", tags=["账单与发票核对"])


def _run(actor, executor, action, command, identifier=None):
    def handle(ctx):
        service = ReconciliationService(ctx.session)
        if action in ("create", "update"):
            return service.save(ctx, command, identifier)
        if action == "review":
            return service.review(ctx, identifier, command)
        return service.confirm(ctx, identifier, command)

    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation=f"settlements.{action}",
            actor_id=actor.id,
            payload={**command.command_payload(), "id": str(identifier) if identifier else None},
            sources=[SourceKeyDTO("ledger", "global")],
            handler=handle,
        )
    )


@router.post("", response_model=SettlementVO, status_code=201)
def create(command: SaveSettlementDTO, actor: ActorDep, executor: CommandExecutorDep) -> Response:
    return _run(actor, executor, "create", command)


@router.get("")
def list_documents(
    query: Annotated[SettlementListQO, Query()], session: SessionDep, _auth: AuthDep
) -> dict:
    return ReconciliationService(session).list(query)


@router.get("/adjustments")
def adjustments(kind: Literal["invoice", "bill"], session: SessionDep, _auth: AuthDep) -> dict:
    return SettlementReportService.adjustments(session, kind)


@router.get("/omissions")
def omissions(kind: Literal["invoice", "bill"], session: SessionDep, _auth: AuthDep) -> dict:
    return {"items": SourceCandidateService(session).omissions(kind)}


@router.post("/omissions", status_code=201)
def register_omission(
    command: RegisterOmissionDTO, actor: ActorDep, executor: CommandExecutorDep
) -> Response:
    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation="settlements.register_omission",
            actor_id=actor.id,
            payload=command.command_payload(),
            sources=[SourceKeyDTO("ledger", "global")],
            handler=lambda context: AdjustmentService.register(context, command),
        )
    )


@router.get("/{identifier}", response_model=SettlementVO)
def detail(identifier: UUID, session: SessionDep, _auth: AuthDep) -> dict:
    return ReconciliationService(session).detail(identifier)


@router.put("/{identifier}", response_model=SettlementVO)
def update(
    identifier: UUID, command: SaveSettlementDTO, actor: ActorDep, executor: CommandExecutorDep
) -> Response:
    return _run(actor, executor, "update", command, identifier)


@router.get("/{identifier}/candidates")
def candidates(identifier: UUID, session: SessionDep, _auth: AuthDep) -> dict:
    return ReconciliationService(session).candidates(identifier)


@router.post("/{identifier}/review", response_model=SettlementVO)
def review(
    identifier: UUID, command: ReviewSettlementDTO, actor: ActorDep, executor: CommandExecutorDep
) -> Response:
    return _run(actor, executor, "review", command, identifier)


@router.post("/{identifier}/confirm", response_model=SettlementVO)
def confirm(
    identifier: UUID, command: ConfirmSettlementDTO, actor: ActorDep, executor: CommandExecutorDep
) -> Response:
    return _run(actor, executor, "confirm", command, identifier)


@router.post("/{identifier}/explain")
def explain(identifier: UUID, request: Request, _actor: ActorDep, expected_version: int) -> dict:
    """只读解释。先释放数据库会话再调用可选模型。"""
    with request.app.state.database.sessions() as session:
        doc = ReconciliationService(session).detail(identifier)
        if doc["version"] != expected_version or not doc["review"]:
            raise AppError(409, "stale_review", "请先按最新版本重新核对")
    return SettlementReportService.explain(doc, request.app.state.import_settings)


@router.get("/{identifier}/export")
def export(
    identifier: UUID, session: SessionDep, _auth: AuthDep, format: Literal["json", "csv"] = "json"
) -> Response:
    doc = ReconciliationService(session).detail(identifier)
    if doc["status"] != "confirmed":
        raise AppError(409, "unconfirmed", "请先完成确认再导出")
    if format == "csv":
        return Response(SettlementReportService.csv_bytes(doc), media_type="text/csv")
    return Response(json.dumps(doc, ensure_ascii=False, indent=2), media_type="application/json")
