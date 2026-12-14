"""物料 HTTP 接口，接入认证、查询和公共命令执行器。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.common.commands.http import CommandExecutorDep, command_response
from app.common.dependencies import ActorDep, AuthDep, SessionDep
from app.common.errors import AppError
from app.domain.dto.create_material_dto import CreateMaterialDTO
from app.domain.dto.source_key_dto import SourceKeyDTO
from app.domain.dto.update_material_dto import UpdateMaterialDTO
from app.domain.qo.material_list_qo import MaterialListQO
from app.domain.vo.material_list_vo import MaterialListVO
from app.domain.vo.material_vo import MaterialVO
from app.repository.material_repository import MaterialRepository
from app.service.material_service import MaterialService

router = APIRouter(prefix="/api/v1/materials", tags=["物料"])


def get_material_service() -> MaterialService:
    """为当前请求创建物料服务及其数据库访问组件。"""
    return MaterialService(MaterialRepository())


MaterialServiceDep = Annotated[MaterialService, Depends(get_material_service)]


@router.post("", status_code=201, response_model=MaterialVO)
def create_material_endpoint(
    command: CreateMaterialDTO,
    actor: ActorDep,
    executor: CommandExecutorDep,
    service: MaterialServiceDep,
) -> Response:
    """创建物料，通过命令编号安全重试同一次新增。"""
    result = executor.execute(
        command_id=command.command_id,
        operation="materials.create",
        payload=command.command_payload(),
        actor_id=actor.id,
        handler=lambda context: service.create_material(context, command),
    )
    return command_response(result)


@router.put("/{material_id}", response_model=MaterialVO)
def update_material_endpoint(
    material_id: UUID,
    command: UpdateMaterialDTO,
    actor: ActorDep,
    executor: CommandExecutorDep,
    service: MaterialServiceDep,
) -> Response:
    """锁定物料来源，交由业务服务检查版本并更新名称和规格。"""
    if material_id != command.material_id:
        raise AppError(422, "material_id_mismatch", "路径与请求中的物料ID必须一致")
    result = executor.execute(
        command_id=command.command_id,
        operation="materials.update",
        payload=command.command_payload(),
        actor_id=actor.id,
        sources=[SourceKeyDTO("material", str(material_id))],
        handler=lambda context: service.update_material(context, command),
    )
    return command_response(result)


@router.get("", response_model=MaterialListVO)
def list_materials_endpoint(
    query: Annotated[MaterialListQO, Query()],
    session: SessionDep,
    _auth: AuthDep,
    service: MaterialServiceDep,
) -> dict[str, object]:
    """查询当前分页，认证和数据库会话覆盖完整读取过程。"""
    return service.list_materials(session, offset=query.offset, limit=query.limit)


@router.get("/{material_id}", response_model=MaterialVO)
def get_material_endpoint(
    material_id: UUID,
    session: SessionDep,
    _auth: AuthDep,
    service: MaterialServiceDep,
) -> dict[str, object]:
    """使用稳定 ID 读取物料详情。"""
    return service.get_material(session, material_id)
