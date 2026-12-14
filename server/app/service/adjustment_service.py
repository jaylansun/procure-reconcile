"""用独立调整承接已确认后的变化。"""

from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext
from uuid import UUID

from app.common.commands.command_context import CommandContext
from app.common.errors import AppError
from app.domain.dto.audit_change_dto import AuditChangeDTO
from app.domain.dto.command_result_dto import CommandResultDTO
from app.domain.dto.register_omission_dto import RegisterOmissionDTO
from app.entity.adjustment_do import AdjustmentDO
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

    @staticmethod
    def changed(
        context: CommandContext,
        receipt_id: UUID,
        previous_quantity: Decimal,
        business_date: date,
        reason: str,
        *,
        reversal: bool = False,
    ):
        session = context.session
        repo = SettlementRepository(session)
        if reversal and repo.has_draft_claim(receipt_id):
            raise AppError(409, "draft_dependency", "请先解除未确认单据中的该来源分配，再冲销")
        receipt = session.get(ReceiptDO, receipt_id)
        delta = receipt.accepted - previous_quantity
        if delta == 0:
            return
        from app.service.fulfilment_service import FulfilmentService

        source = next(s for s in FulfilmentService.sources(session) if s["id"] == str(receipt_id))
        for kind in ("bill", "invoice"):

            def add(quantity, gross, allocation_id=None, *, dimension=kind):
                adj = AdjustmentDO(
                    receipt_id=receipt_id,
                    kind=dimension,
                    business_date=business_date,
                    quantity=quantity,
                    gross=gross,
                    allocation_id=allocation_id,
                    reason=reason or "历史范围内新增收货",
                    command_id=context.command_id,
                )
                session.add(adj)
                session.flush()
                context.audit(
                    AuditChangeDTO(
                        "adjustment",
                        str(adj.id),
                        after_version=1,
                        details={
                            "kind": dimension,
                            "quantity": str(quantity),
                            "gross": str(gross),
                            "receipt_id": str(receipt_id),
                        },
                    )
                )

            if delta > 0:
                if repo.closed_period(kind, UUID(source["supplier_id"]), receipt.business_date) or (
                    reversal and repo.allocations(kind, [receipt_id])
                ):
                    gross = MoneyService.calculate_line(
                        delta, source["unit_price"], source["tax_percent"], source["basis"]
                    ).gross
                    add(delta, gross)
                continue
            # 每个维度独立计算有效覆盖，历次已生成的退回调整立即释放覆盖。
            allocations = repo.allocations(kind, [receipt_id])
            adjustments = repo.adjustments(kind, [receipt_id])
            credited = defaultdict(Decimal)
            for a in adjustments:
                if a.quantity < 0:
                    credited[a.allocation_id] += abs(a.quantity)
            balance = sum((a.quantity - credited[a.id] for a in allocations), Decimal(0))
            reserved = sum((remaining(a) for a in adjustments if a.quantity > 0), Decimal(0))
            shortage = balance + reserved - receipt.accepted
            for a in adjustments:
                if shortage <= 0:
                    break
                if a.quantity > 0 and remaining(a) > 0:
                    released = min(shortage, remaining(a))
                    a.released += released
                    a.version += 1
                    shortage -= released
                    context.audit(
                        AuditChangeDTO(
                            "adjustment",
                            str(a.id),
                            a.version - 1,
                            a.version,
                            details={"released": str(released)},
                        )
                    )
            # 同一收货跨多张单据时，从最近一次确认向前拆解，保留原分配引用。
            for allocation in allocations:
                if shortage <= 0:
                    break
                prior = credited[allocation.id]
                taken = min(shortage, allocation.quantity - prior)
                if taken > 0:
                    add(
                        -taken,
                        -share(allocation.gross, allocation.quantity, taken, prior),
                        allocation.id,
                    )
                    shortage -= taken
            if shortage > 0:
                raise AppError(409, "inconsistent_coverage", "调整余额异常，请核查该收货的历史覆盖")
