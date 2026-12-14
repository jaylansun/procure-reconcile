"""用独立调整承接已确认后的变化。"""

from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext
from uuid import UUID

from app.common.commands.command_context import CommandContext
from app.common.errors import AppError
from app.common.numbers import exact_decimal
from app.domain.dto.audit_change_dto import AuditChangeDTO
from app.domain.dto.command_result_dto import CommandResultDTO
from app.domain.dto.register_omission_dto import RegisterOmissionDTO
from app.entity.adjustment_do import AdjustmentDO
from app.entity.fulfilment_event_do import FulfilmentEventDO
from app.entity.receipt_do import ReceiptDO
from app.repository.settlement_repository import SettlementRepository
from app.service.money_service import CENT, MoneyService


def share(total: Decimal, quantity: Decimal, part: Decimal, prior: Decimal = Decimal(0)) -> Decimal:
    """累计舍入后取差，部分分摊的尾数归入最后一次。"""
    with localcontext() as ctx:
        ctx.prec = 90

        def subtotal(q):
            return (total * q / quantity).quantize(CENT, rounding=ROUND_HALF_UP)

        return subtotal(prior + part) - subtotal(prior)


def remaining(row: AdjustmentDO) -> Decimal:
    return abs(row.quantity) - row.applied - row.released


def coverage(row: AdjustmentDO) -> Decimal:
    """负调整只扣除尚未释放的数量，正调整已核销部分计入确认分配。"""
    return row.quantity + row.released if row.quantity < 0 else remaining(row)


class AdjustmentService:
    """先释放尚未覆盖的额度，只有退回触及历史覆盖才产生负调整。"""

    @staticmethod
    def register(context: CommandContext, command: RegisterOmissionDTO) -> CommandResultDTO:
        """在命令锁内重读可用量，按原收货日期保留未结部分的来历。"""
        from app.service.source_candidate_service import SourceCandidateService

        rows = SourceCandidateService(context.session).omissions(command.kind)
        source = next((r for r in rows if r["id"] == str(command.receipt_id)), None)
        if source is None or Decimal(source["available"]) != Decimal(command.expected_available):
            raise AppError(409, "stale_omission", "可登记余额已变化，请刷新后重新选择")
        context.expect_version(source["version"], command.expected_version)
        quantity = Decimal(command.quantity)
        if quantity > Decimal(source["available"]):
            raise AppError(409, "omission_exceeded", "登记数量不能超过未核对余额")
        gross = MoneyService.calculate_line(
            quantity, source["unit_price"], source["tax_percent"], source["basis"]
        ).gross
        row = AdjustmentDO(
            receipt_id=command.receipt_id,
            kind=command.kind,
            quantity=quantity,
            gross=gross,
            reason=command.reason,
            command_id=context.command_id,
            business_date=date.fromisoformat(source["business_date"]),
        )
        context.session.add(row)
        context.session.flush()
        result = {
            "id": str(row.id),
            "receipt_id": str(row.receipt_id),
            "kind": row.kind,
            "business_date": row.business_date.isoformat(),
            "quantity": command.quantity,
            "gross": str(gross),
            "reason": row.reason,
        }
        context.audit(AuditChangeDTO("adjustment", str(row.id), after_version=1, details=result))
        return CommandResultDTO(201, result)

    def __init__(self, context: CommandContext, receipt_id: UUID, business_date: date, reason: str):
        self.context = context
        self.repo = SettlementRepository(context.session)
        self.receipt_id = receipt_id
        self.business_date = business_date
        self.reason = reason

    def _add(self, kind, quantity, gross, allocation_id=None, *, reverses=None):
        """保留历史分配的引用，补正额另外关联被冲回的负调整。"""
        adj = AdjustmentDO(
            receipt_id=self.receipt_id,
            kind=kind,
            business_date=self.business_date,
            quantity=quantity,
            gross=gross,
            allocation_id=allocation_id,
            reason=self.reason or "历史范围内新增收货",
            command_id=self.context.command_id,
        )
        self.context.session.add(adj)
        self.context.session.flush()
        details = {
            "kind": kind,
            "quantity": str(quantity),
            "gross": str(gross),
            "receipt_id": str(self.receipt_id),
        }
        if reverses:
            details["reversed_adjustment_id"] = str(reverses)
        self.context.audit(
            AuditChangeDTO("adjustment", str(adj.id), after_version=1, details=details)
        )

    def _change_release(self, row: AdjustmentDO, change: Decimal, *, event_id=None):
        """释放待核销额度或恢复原释放量，保留调整面额及既有核销记录。"""
        if not change:
            return
        row.released += change
        row.version += 1
        details = {"released" if change > 0 else "restored": str(abs(change))}
        if event_id:
            details["reversed_return_id"] = str(event_id)
        self.context.audit(
            AuditChangeDTO("adjustment", str(row.id), row.version - 1, row.version, details=details)
        )

    def _reverse_return(self, event: FulfilmentEventDO):
        """逐笔撤销本次退货的影响。原未覆盖数量自然恢复，不生成跨期调整。"""
        command_id, effects = self.repo.return_effects(event)
        for row, details in effects:
            if row.command_id == command_id and row.quantity < 0 and row.allocation_id:
                # 未核销部分直接释放。已核销部分按原调整自身的分摊规则补回。
                self._change_release(row, remaining(row), event_id=event.id)
                if row.applied:
                    self._add(
                        row.kind,
                        row.applied,
                        -share(row.gross, abs(row.quantity), row.applied),
                        row.allocation_id,
                        reverses=row.id,
                    )
            elif row.quantity > 0 and "released" in details:
                try:
                    released = exact_decimal(details["released"], 6)
                except ValueError as error:
                    raise AppError(409, "invalid_return_audit", "原退货释放数量异常") from error
                if not 0 < released <= row.released:
                    raise AppError(409, "invalid_return_audit", "原退货释放量与余额不一致")
                self._change_release(row, -released, event_id=event.id)
            else:
                raise AppError(409, "invalid_return_audit", "无法核实原退货的调整记录")

    def _reduce(self, kind: str, accepted: Decimal):
        """先用普通余额及漏单额度，再按历史确认从新到旧扣回，分配内先释放补正。"""
        allocations = self.repo.allocations(kind, [self.receipt_id])
        adjustments = self.repo.adjustments(kind, [self.receipt_id])
        shortage = sum((a.quantity for a in allocations), Decimal(0)) - accepted
        credited = defaultdict(Decimal)
        credited_gross = defaultdict(Decimal)
        reserved = defaultdict(list)
        for row in adjustments:
            effect = coverage(row)
            shortage += effect
            if effect < 0:
                credited[row.allocation_id] -= effect
                credited_gross[row.allocation_id] -= share(row.gross, abs(row.quantity), -effect)
            elif effect > 0:
                reserved[row.allocation_id].append(row)

        def release_pending(allocation_id, needed):
            for row in reserved[allocation_id]:
                if needed <= 0:
                    break
                amount = min(needed, remaining(row))
                self._change_release(row, amount)
                needed -= amount
            return needed

        shortage = release_pending(None, shortage)
        for allocation in allocations:
            if shortage <= 0:
                break
            key = allocation.id
            shortage = release_pending(key, shortage)
            prior = credited[key]
            taken = min(shortage, allocation.quantity - prior)
            if taken > 0:
                # 跨次冲销可能改变上一笔的分摊尾数，累计目标须减去实际已扣额。
                target = share(allocation.gross, allocation.quantity, prior + taken)
                gross = target - credited_gross[key]
                # 极小数量的跨次尾差不能改变本次扣回方向。
                if gross.is_signed() != allocation.gross.is_signed():
                    gross = Decimal("0.00")
                self._add(kind, -taken, -gross, key)
                shortage -= taken
        if shortage > 0:
            raise AppError(409, "inconsistent_coverage", "调整余额异常，请核查该收货的历史覆盖")

    @classmethod
    def changed(
        cls,
        context: CommandContext,
        receipt_id: UUID,
        previous_quantity: Decimal,
        business_date: date,
        reason: str,
        *,
        reversed_event: FulfilmentEventDO | None = None,
    ):
        """冲销退货须根据原退货事件恢复覆盖，新增收货按当期规则处理。"""
        service = cls(context, receipt_id, business_date, reason)
        if reversed_event and service.repo.has_draft_claim(receipt_id):
            raise AppError(409, "draft_dependency", "请先解除未确认单据中的该来源分配，再冲销")
        receipt = context.session.get(ReceiptDO, receipt_id)
        delta = receipt.accepted - previous_quantity
        if not delta:
            return
        with localcontext() as ctx:
            ctx.prec = 90
            if reversed_event and reversed_event.action == "return":
                service._reverse_return(reversed_event)
                return
            if delta < 0:
                for kind in ("bill", "invoice"):
                    service._reduce(kind, receipt.accepted)
                return
        from app.service.fulfilment_service import FulfilmentService

        source = next(
            s for s in FulfilmentService.sources(context.session) if s["id"] == str(receipt_id)
        )
        for kind in ("bill", "invoice"):
            if service.repo.closed_period(kind, UUID(source["supplier_id"]), receipt.business_date):
                gross = MoneyService.calculate_line(
                    delta, source["unit_price"], source["tax_percent"], source["basis"]
                ).gross
                service._add(kind, delta, gross)
