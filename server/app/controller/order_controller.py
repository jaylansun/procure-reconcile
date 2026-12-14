"""采购订单、分批收货与问题货的版本化接口。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Query, Response

from app.common.commands.http import CommandExecutorDep, command_response
from app.common.dependencies import ActorDep, AuthDep, SessionDep
from app.domain.dto.create_order_dto import CreateOrderDTO
from app.domain.dto.disposition_dto import DispositionDTO
from app.domain.dto.receive_dto import ReceiveDTO
from app.domain.dto.return_dto import ReturnDTO
from app.domain.dto.reverse_event_dto import ReverseEventDTO
from app.domain.dto.source_key_dto import SourceKeyDTO
from app.domain.dto.update_order_dto import UpdateOrderDTO
from app.domain.dto.versioned_command_dto import VersionedCommandDTO
from app.domain.qo.order_list_qo import OrderListQO
from app.domain.vo.order_list_vo import OrderListVO
from app.domain.vo.order_vo import OrderVO
from app.service.fulfilment_service import FulfilmentService
from app.service.order_service import OrderService

router = APIRouter(prefix="/api/v1/orders", tags=["采购订单与履约"])
# 采购和财务核对共用额度锁，避免退货、确认和跨期调整交错提交。
_LEDGER = (SourceKeyDTO("ledger", "global"),)


@router.post("", status_code=201, response_model=OrderVO)
def create_order(
    command: CreateOrderDTO, actor: ActorDep, executor: CommandExecutorDep
) -> Response:
    """按行保存精确数量、单价、税率和已舍入金额。"""
    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation="orders.create",
            payload=command.command_payload(),
            actor_id=actor.id,
            sources=_LEDGER,
            handler=lambda ctx: OrderService.create(ctx, command),
        )
    )


@router.put("/{order_id}", response_model=OrderVO)
def update_order(
    order_id: UUID, command: UpdateOrderDTO, actor: ActorDep, executor: CommandExecutorDep
) -> Response:
    """编辑草稿或追加带原因的生效订单变更。"""
    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation="orders.update",
            payload={"order_id": str(order_id), **command.command_payload()},
            actor_id=actor.id,
            sources=_LEDGER,
            handler=lambda ctx: OrderService.update(ctx, order_id, command),
        )
    )


@router.post("/{order_id}/activate", response_model=OrderVO)
def activate_order(
    order_id: UUID, command: VersionedCommandDTO, actor: ActorDep, executor: CommandExecutorDep
) -> Response:
    """将指定版本的订单草稿生效。"""
    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation="orders.activate",
            payload={"order_id": str(order_id), **command.command_payload()},
            actor_id=actor.id,
            sources=_LEDGER,
            handler=lambda ctx: OrderService.activate(ctx, order_id, command.expected_version),
        )
    )


@router.post("/{order_id}/events", response_model=OrderVO)
def record_fulfilment(
    order_id: UUID,
    command: Annotated[
        ReceiveDTO | DispositionDTO | ReturnDTO | ReverseEventDTO, Body(discriminator="action")
    ],
    actor: ActorDep,
    executor: CommandExecutorDep,
) -> Response:
    """收货、转接受、约定及取消、实际退货、补货与冲销。"""
    return command_response(
        executor.execute(
            command_id=command.command_id,
            operation=f"orders.{command.action}",
            payload={"order_id": str(order_id), **command.command_payload()},
            actor_id=actor.id,
            sources=_LEDGER,
            handler=lambda ctx: FulfilmentService.apply(ctx, order_id, command),
        )
    )


@router.get("", response_model=OrderListVO)
def list_orders(
    query: Annotated[OrderListQO, Query()], session: SessionDep, _auth: AuthDep
) -> dict:
    """查询订单和独立的履约进度。"""
    return OrderService.list(session, query)


@router.get("/{order_id}", response_model=OrderVO)
def get_order(order_id: UUID, session: SessionDep, _auth: AuthDep) -> dict:
    """重新打开订单和所有历史。"""
    return OrderService.get(session, order_id)
