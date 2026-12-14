"""物料单位换算接口。"""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.common.commands.http import CommandExecutorDep, command_response
from app.common.dependencies import ActorDep, AuthDep, SessionDep
from app.domain.dto.confirm_conversion_dto import ConfirmConversionDTO
from app.domain.dto.source_key_dto import SourceKeyDTO
from app.domain.qo.conversion_list_qo import ConversionListQO
from app.domain.vo.conversion_list_vo import ConversionListVO
from app.domain.vo.conversion_vo import ConversionVO
from app.service.conversion_service import ConversionService

router = APIRouter(prefix="/api/v1/conversions", tags=["物料换算"])


@router.post("", status_code=201, response_model=ConversionVO)
def confirm_conversion(
    command: ConfirmConversionDTO, actor: ActorDep, executor: CommandExecutorDep
) -> Response:
    """确认 1 来源单位对应的目标单位数，保留历史版本。"""
    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation="conversions.confirm",
            payload=command.command_payload(),
            actor_id=actor.id,
            sources=[SourceKeyDTO("ledger", "global")],
            handler=lambda ctx: ConversionService.confirm(ctx, command),
        )
    )


@router.get("", response_model=ConversionListVO)
def list_conversions(
    query: Annotated[ConversionListQO, Query()], session: SessionDep, _auth: AuthDep
) -> dict:
    """查询最新确认记录或全部换算历史。"""
    return ConversionService.list(session, query)
