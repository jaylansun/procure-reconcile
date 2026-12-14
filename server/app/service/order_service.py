"""采购订单草稿、生效、追加变更与版本审计。"""

from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.common.commands.command_context import CommandContext
from app.common.errors import AppError
from app.domain.dto.audit_change_dto import AuditChangeDTO
from app.domain.dto.command_result_dto import CommandResultDTO
from app.domain.dto.create_order_dto import CreateOrderDTO
from app.domain.dto.order_line_dto import OrderLineDTO
from app.domain.dto.update_order_dto import UpdateOrderDTO
from app.domain.qo.order_list_qo import OrderListQO
from app.entity.fulfilment_event_do import FulfilmentEventDO
from app.entity.material_do import MaterialDO
from app.entity.order_do import OrderDO
from app.entity.order_line_do import OrderLineDO
from app.entity.supplier_do import SupplierDO
from app.entity.unit_do import UnitDO
from app.repository.order_repository import OrderRepository
from app.service.money_service import CALCULATION_VERSION, MoneyService
from app.service.order_projection_service import OrderProjectionService


class OrderService:
    """同一业务命令内更新当前订单、历史快照与审计。"""

    @staticmethod
    def _header(session: Session, order: OrderDO, command: CreateOrderDTO) -> None:
        supplier = session.get(SupplierDO, command.supplier_id)
        if supplier is None:
            raise AppError(404, "supplier_not_found", "供应商不存在")
        number = command.order_no or order.order_no or f"PO-{order.id.hex[:16].upper()}"
        OrderRepository.check_number(session, number, order.id)
        order.supplier_id = supplier.id
        order.supplier_name = supplier.name
        order.supplier_version = supplier.version
        order.order_no = number
        order.business_date = command.business_date

    @staticmethod
    def _catalog(session: Session, line: OrderLineDO, item: OrderLineDTO) -> None:
        material = session.get(MaterialDO, item.material_id)
        unit = session.get(UnitDO, item.unit_id)
        if material is None or unit is None:
            raise AppError(404, "catalog_not_found", "订单行的物料或单位不存在")
        line.material_id = material.id
        line.material_name = material.name
        line.material_version = material.version
        line.specification = material.specification
        line.unit_id = unit.id
        line.unit_name = unit.name
        line.unit_version = unit.version
        line.original_quantity = Decimal(item.quantity)

    @staticmethod
    def _price(line: OrderLineDO, item: OrderLineDTO, version: int) -> None:
        line.quantity = Decimal(item.quantity)
        line.unit_price = Decimal(item.unit_price)
        line.tax_rate = Decimal(item.tax_percent) / 100
        line.basis = item.basis
        line.price_version = version
        amounts = MoneyService.calculate_line(
            line.quantity, line.unit_price, item.tax_percent, item.basis
        )
        line.net, line.tax, line.gross = amounts.net, amounts.tax, amounts.gross
        line.calculation_version = CALCULATION_VERSION

    @classmethod
    def _lines(
        cls, session: Session, repo: OrderRepository, items: list[OrderLineDTO]
    ) -> dict[str, str]:
        order = repo.order
        active = order.status == "active"
        next_lines = {}
        admitted = {}
        for position, item in enumerate(items):
            if item.id is not None:
                if item.id not in repo.lines or item.id in next_lines:
                    raise AppError(422, "invalid_line", "订单行来源无效或重复")
                line = repo.lines[item.id]
            elif active:
                raise AppError(422, "line_id_required", "生效订单须保留原行 ID")
            else:
                line = OrderLineDO(id=uuid4(), order_id=order.id)
                session.add(line)
            if active:
                if (item.material_id, item.unit_id) != (line.material_id, line.unit_id):
                    raise AppError(409, "line_identity_changed", "生效订单不能替换原有物料或单位")
                delta = Decimal(item.quantity) - line.quantity
                if OrderProjectionService.balances(repo, line)["open_quantity"] + delta < 0:
                    raise AppError(
                        409, "committed_quantity", "变更后数量不足以覆盖已收货、减量及待补事项"
                    )
                admitted.update(OrderProjectionService.admit_excess(repo, line, delta))
            else:
                cls._catalog(session, line, item)
            line.position = position
            cls._price(line, item, order.version)
            next_lines[line.id] = line
        for identifier in repo.lines.keys() - next_lines.keys():
            if active:
                raise AppError(409, "missing_active_line", "生效订单不能删除已有明细")
            session.delete(repo.lines[identifier])
        repo.lines = next_lines
        return admitted

    @staticmethod
    def locked(context: CommandContext, order_id: UUID, expected_version: int) -> OrderRepository:
        repo = OrderRepository.get(context.session, order_id, write=True)
        context.expect_version(repo.order.version, expected_version)
        if repo.order.version >= 2**63 - 1:
            raise AppError(409, "order_version_exhausted", "订单版本已达到上限")
        repo.order.version += 1
        return repo

    @staticmethod
    def record(
        context: CommandContext, repo: OrderRepository, event: FulfilmentEventDO
    ) -> CommandResultDTO:
        """一个版本对应一个事件，故障时和本次命令一起回滚。"""
        session = context.session
        session.flush()
        session.add(event)
        session.flush()
        repo.events[event.id] = event
        context.audit(
            AuditChangeDTO(
                "order",
                str(repo.order.id),
                before_version=event.version - 1 or None,
                after_version=event.version,
                reason=event.reason,
                details={"event": OrderProjectionService.event(event)},
            )
        )
        return CommandResultDTO(
            201 if event.action == "create" else 200, OrderProjectionService.output(repo)
        )

    @classmethod
    def _snapshot(
        cls,
        context: CommandContext,
        repo: OrderRepository,
        action: str,
        reason: str | None = None,
        admitted: dict[str, str] | None = None,
    ) -> CommandResultDTO:
        details = OrderProjectionService.snapshot(repo)
        details["admitted_excess"] = admitted or {}
        return cls.record(
            context,
            repo,
            FulfilmentEventDO(
                order_id=repo.order.id,
                version=repo.order.version,
                action=action,
                reason=reason,
                business_date=repo.order.business_date,
                details=details,
            ),
        )

    @classmethod
    def create(cls, context: CommandContext, command: CreateOrderDTO) -> CommandResultDTO:
        session = context.session
        order = OrderDO(id=uuid4())
        cls._header(session, order, command)
        session.add(order)
        session.flush()
        repo = OrderRepository(order)
        with session.no_autoflush:
            cls._lines(session, repo, command.lines)
        return cls._snapshot(context, repo, "create")

    @classmethod
    def update(
        cls, context: CommandContext, order_id: UUID, command: UpdateOrderDTO
    ) -> CommandResultDTO:
        repo = cls.locked(context, order_id, command.expected_version)
        order = repo.order
        active = order.status == "active"
        if active:
            if not command.reason:
                raise AppError(422, "amendment_reason", "生效后修改必须填写变更原因")
            if (
                command.supplier_id != order.supplier_id
                or command.business_date != order.business_date
                or command.order_no not in (None, order.order_no)
            ):
                raise AppError(409, "order_identity_changed", "生效后请保留原供应商、日期及订单号")
        else:
            cls._header(context.session, order, command)
        with context.session.no_autoflush:
            admitted = cls._lines(context.session, repo, command.lines)
        return cls._snapshot(context, repo, "amend" if active else "edit", command.reason, admitted)

    @classmethod
    def activate(
        cls, context: CommandContext, order_id: UUID, expected_version: int
    ) -> CommandResultDTO:
        repo = cls.locked(context, order_id, expected_version)
        if repo.order.status != "draft":
            raise AppError(409, "already_active", "该订单已经生效")
        repo.order.status = "active"
        return cls._snapshot(context, repo, "activate")

    @staticmethod
    def get(session: Session, order_id: UUID) -> dict:
        return OrderProjectionService.output(OrderRepository.get(session, order_id))

    @staticmethod
    def list(session: Session, query: OrderListQO) -> dict:
        return {
            "items": [
                OrderProjectionService.output(repo) for repo in OrderRepository.page(session, query)
            ],
            "offset": query.offset,
            "limit": query.limit,
        }
