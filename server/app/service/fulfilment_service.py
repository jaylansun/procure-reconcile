"""订单履约，按稳定来源串联收货、质量处置、退货、补货和冲销。"""

from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.common.commands.command_context import CommandContext
from app.common.errors import AppError
from app.common.order_fields import decimal_text
from app.domain.dto.command_result_dto import CommandResultDTO
from app.domain.dto.disposition_dto import DispositionDTO
from app.domain.dto.receive_dto import ReceiveDTO
from app.domain.dto.return_dto import ReturnDTO
from app.domain.dto.reverse_event_dto import ReverseEventDTO
from app.entity.fulfilment_event_do import FulfilmentEventDO
from app.entity.receipt_do import ReceiptDO
from app.entity.stored_file_do import StoredFileDO
from app.repository.order_repository import OrderRepository
from app.service.order_projection_service import OrderProjectionService
from app.service.order_service import OrderService
from app.service.quantity_service import QuantityService

type EventCommand = ReceiveDTO | DispositionDTO | ReturnDTO | ReverseEventDTO


class FulfilmentService:
    """每个操作更新一条收货来源，独立保留实物、待退、待补及未纳入额度。"""

    @staticmethod
    def sources(session: Session, supplier_id: UUID | None = None) -> list[dict]:
        """包括净零与已冲销来源，以便既有核对追溯旧依据。"""
        return [
            {
                **row.source,
                "id": str(row.id),
                "receipt_id": str(row.id),
                "version": row.version,
                "quantity": decimal_text(row.accepted),
                "business_date": row.business_date.isoformat(),
            }
            for row in OrderRepository.sources(session, supplier_id)
        ]

    @staticmethod
    def _reference(repo: OrderRepository, identifier: UUID, *actions: str) -> FulfilmentEventDO:
        event = repo.events.get(identifier)
        if not event or event.action not in actions or event.reversed:
            raise AppError(409, "invalid_relation", "所选来源不存在、类型不匹配或已经冲销")
        return event

    @classmethod
    def _receive(
        cls, repo: OrderRepository, command: ReceiveDTO, event: FulfilmentEventDO
    ) -> ReceiptDO:
        line = repo.lines.get(command.order_line_id)
        if not line:
            raise AppError(404, "order_line_not_found", "当前订单没有该行")
        try:
            QuantityService.validate_receipt(command.arrived, command.accepted, command.problem)
        except ValueError as error:
            raise AppError(422, "receipt_total", str(error)) from error
        arrived, accepted, problem = map(
            Decimal, (command.arrived, command.accepted, command.problem)
        )
        if command.replacement_id:
            source = cls._reference(repo, command.replacement_id, "return")
            if source.order_line_id != line.id or arrived > source.remaining:
                raise AppError(
                    409, "replacement_exceeded", "请选择对应订单行的待补事项，数量不能超过待补量"
                )
            source.remaining -= arrived
            event.related_id = source.id
            excess = Decimal(0)
        else:
            available = OrderProjectionService.balances(repo, line)["open_quantity"]
            excess = max(Decimal(0), arrived - available)
            if excess > problem:
                raise AppError(
                    409,
                    "excess_not_pending",
                    "超出可收额度的数量必须先列为问题货，补货请关联待补事项",
                )
        order = repo.order
        row = ReceiptDO(
            id=uuid4(),
            order_line_id=line.id,
            file_id=command.file_id,
            business_date=command.business_date,
            arrived=arrived,
            initial_accepted=accepted,
            initial_problem=problem,
            initial_excess=excess,
            accepted=accepted,
            pending=problem,
            excess=excess,
            reserved=Decimal(0),
            version=1,
            reversed=False,
            source={
                **OrderProjectionService.pricing(line),
                "order_line_id": str(line.id),
                "order_id": str(order.id),
                "order_no": order.order_no,
                "order_version": order.version - 1,
                "supplier_id": str(order.supplier_id),
                "supplier_name": order.supplier_name,
            },
        )
        event.quantity = arrived
        event.details["initial_excess"] = decimal_text(excess)
        event.details["pricing"] = row.source
        repo.receipts[row.id] = row
        return row

    @staticmethod
    def _disposition(row: ReceiptDO, command: DispositionDTO, event: FulfilmentEventDO) -> None:
        amount = Decimal(command.quantity)
        if amount > row.pending - row.reserved - row.excess:
            raise AppError(409, "problem_exceeded", "超出可处置的问题量，超收部分须先追加订单变更")
        event.quantity = amount
        if command.action == "accept":
            row.pending -= amount
            row.accepted += amount
        else:
            row.reserved += amount
            event.remaining = amount

    @classmethod
    def _return(
        cls, repo: OrderRepository, row: ReceiptDO, command: ReturnDTO, event: FulfilmentEventDO
    ) -> None:
        amount = Decimal(command.quantity)
        if (command.category == "excess") != (command.obligation == "none"):
            raise AppError(
                422, "invalid_obligation", "未纳入义务的超收只能直接退回，其余退货须选择补交或减量"
            )
        if command.event_id:
            plan = cls._reference(repo, command.event_id, "plan_return", "exchange")
            if (
                command.category != "problem"
                or plan.receipt_id != row.id
                or amount > plan.remaining
            ):
                raise AppError(409, "wrong_reservation", "退货来源或数量与约定不符")
            plan.remaining -= amount
            row.reserved -= amount
            event.related_id = plan.id
        available = {
            "accepted": row.accepted,
            "problem": row.pending - row.reserved - row.excess,
            "excess": row.excess,
        }[command.category]
        if amount > available:
            raise AppError(
                409, "return_exceeded", "退货数量超过该来源可退量，已约定的数量需关联原事项"
            )
        event.quantity = amount
        if command.category == "accepted":
            row.accepted -= amount
        else:
            row.pending -= amount
            if command.category == "excess":
                row.excess -= amount
        if command.obligation == "replace":
            event.remaining = amount

    @classmethod
    def _undo(
        cls,
        repo: OrderRepository,
        row: ReceiptDO,
        source: FulfilmentEventDO,
        event: FulfilmentEventDO,
    ) -> None:
        event.related_id = source.id
        if event.action == "cancel":
            if source.remaining <= 0:
                raise AppError(409, "nothing_to_cancel", "该约定已无可撤销数量")
            event.quantity = source.remaining
            row.reserved -= source.remaining
            source.remaining = Decimal(0)
            return

        event.quantity = amount = source.quantity
        if source.action == "receive":
            # 已退、已转接受或仍有待退约定时不可整体冲销收货。
            if row.reserved or any(
                other.receipt_id == row.id
                and other.action in {"accept", "return"}
                and not other.reversed
                for other in repo.events.values()
            ):
                raise AppError(
                    409, "receipt_in_use", "请先撤销未完成约定并处理关联退货或转接受记录"
                )
            if source.related_id:
                repo.events[source.related_id].remaining += amount
            row.accepted = row.pending = row.excess = Decimal(0)
            row.reversed = True
        elif source.action == "accept":
            if row.accepted < amount or any(
                other.receipt_id == row.id
                and other.action == "return"
                and other.version > source.version
                and not other.reversed
                and other.details["category"] == "accepted"
                for other in repo.events.values()
            ):
                raise AppError(409, "acceptance_in_use", "请先处理转接受之后的关联退货")
            row.accepted -= amount
            row.pending += amount
        else:
            if source.details["obligation"] == "replace" and source.remaining != amount:
                raise AppError(409, "replacement_in_use", "已有补货到账，请先处理补货")
            source.remaining = Decimal(0)
            if source.details["category"] == "accepted":
                row.accepted += amount
            else:
                row.pending += amount
                if source.details["category"] == "excess":
                    row.excess += amount
                if source.related_id:
                    # 若仍需释放恢复的待退占用，可另行撤销该约定。
                    row.reserved += amount
                    repo.events[source.related_id].remaining += amount
        source.reversed = True

    @classmethod
    def apply(
        cls, context: CommandContext, order_id: UUID, command: EventCommand
    ) -> CommandResultDTO:
        repo = OrderService.locked(context, order_id, command.expected_version)
        if repo.order.status != "active":
            raise AppError(409, "order_inactive", "请先生效订单")
        session = context.session
        event = FulfilmentEventDO(
            order_id=order_id,
            version=repo.order.version,
            action=command.action,
            business_date=command.business_date,
            reason=command.reason,
            details=command.model_dump(mode="json", exclude={"command_id", "expected_version"}),
        )
        if isinstance(command, (ReceiveDTO, ReturnDTO)):
            if command.file_id and not session.get(StoredFileDO, command.file_id):
                raise AppError(404, "file_not_found", "附件不存在")
            if command.corrects_id:
                original = repo.events.get(command.corrects_id)
                if (
                    not original
                    or not original.reversed
                    or original.action != command.action
                    or any(e.corrects_id == original.id for e in repo.events.values())
                ):
                    raise AppError(
                        409, "invalid_correction", "仅能重录同订单内已冲销且尚未重录的同类事件"
                    )
                event.corrects_id = original.id
        if isinstance(command, ReceiveDTO):
            previous = Decimal(0)
            row = cls._receive(repo, command, event)
            session.add(row)
        else:
            if isinstance(command, ReverseEventDTO):
                actions = (
                    ("exchange", "plan_return")
                    if command.action == "cancel"
                    else ("receive", "return", "accept")
                )
                source = cls._reference(repo, command.event_id, *actions)
                receipt_id = source.receipt_id
            else:
                receipt_id = command.receipt_id
            row = repo.receipts.get(receipt_id)
            if not row or row.reversed:
                raise AppError(409, "receipt_unavailable", "该订单没有对应收货或收货已冲销")
            previous = row.accepted
            row.version += 1
            if isinstance(command, DispositionDTO):
                cls._disposition(row, command, event)
            elif isinstance(command, ReturnDTO):
                cls._return(repo, row, command, event)
            else:
                cls._undo(repo, row, source, event)
        event.receipt_id = row.id
        event.order_line_id = row.order_line_id
        event.details["after"] = OrderProjectionService.receipt(row)
        result = OrderService.record(context, repo, event)
        if previous != row.accepted:
            from app.service.reconciliation_service import ReconciliationService

            # 本事务已刷新收货余额。核对失败会连同履约命令原子回滚。
            ReconciliationService.source_changed(
                context,
                row.id,
                previous,
                command.business_date,
                command.reason or "登记收货",
                reversed_event=source if command.action == "reverse" else None,
            )
        return result
