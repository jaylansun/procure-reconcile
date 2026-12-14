"""账单和发票按维度查询，余额按稳定来源计算。"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.errors import AppError
from app.entity.adjustment_do import AdjustmentDO
from app.entity.allocation_do import AllocationDO
from app.entity.audit_event_do import AuditEventDO
from app.entity.confirmation_do import ConfirmationDO
from app.entity.fulfilment_event_do import FulfilmentEventDO
from app.entity.settlement_do import SettlementDO


class SettlementRepository:
    """共用命令事务，不自行提交。"""

    def __init__(self, session: Session):
        self.session = session

    def get(self, document_id: UUID, *, lock: bool = False) -> SettlementDO:
        row = self.session.get(SettlementDO, document_id, with_for_update=lock)
        if row is None:
            raise AppError(404, "settlement_missing", "单据不存在")
        return row

    def latest(self, query):
        return self.session.scalars(
            select(SettlementDO)
            .where(SettlementDO.kind == query.kind)
            .order_by(SettlementDO.created_at.desc(), SettlementDO.id.desc())
            .offset(query.offset)
            .limit(query.limit)
        )

    def snapshot(self, doc):
        return self.session.scalar(
            select(ConfirmationDO.snapshot).where(ConfirmationDO.document_id == doc.id)
        )

    def duplicate(self, doc):
        return self.session.scalar(
            select(SettlementDO.id)
            .where(
                SettlementDO.kind == doc.kind,
                SettlementDO.supplier_id == doc.supplier_id,
                SettlementDO.number == doc.number,
                SettlementDO.id != doc.id,
            )
            .limit(1)
        )

    def confirmed_periods(self, kind):
        """批量读取已经确认过的供应商及日期范围。"""
        return self.session.execute(
            select(
                SettlementDO.supplier_id, SettlementDO.period_start, SettlementDO.period_end
            ).where(SettlementDO.kind == kind, SettlementDO.confirmed.is_(True))
        )

    def closed_period(self, kind, supplier_id, day):
        return self.session.scalar(
            select(SettlementDO.id)
            .where(
                SettlementDO.kind == kind,
                SettlementDO.supplier_id == supplier_id,
                SettlementDO.confirmed.is_(True),
                SettlementDO.period_start <= day,
                SettlementDO.period_end >= day,
            )
            .limit(1)
        )

    def allocations(self, kind, receipt_ids):
        return self.session.scalars(
            select(AllocationDO)
            .join(ConfirmationDO)
            .join(SettlementDO)
            .where(SettlementDO.kind == kind, AllocationDO.receipt_id.in_(receipt_ids))
            .order_by(ConfirmationDO.confirmed_at.desc(), AllocationDO.id)
        ).all()

    def adjustments(self, kind, receipt_ids):
        return self.session.scalars(
            select(AdjustmentDO)
            .where(AdjustmentDO.kind == kind, AdjustmentDO.receipt_id.in_(receipt_ids))
            .order_by(AdjustmentDO.created_at.desc(), AdjustmentDO.id)
        ).all()

    def return_effects(self, event: FulfilmentEventDO):
        """通过原订单事件的审计关联命令，锁定当次创建或释放的调整，兼容已有数据。"""
        commands = self.session.scalars(
            select(AuditEventDO.command_id).where(
                AuditEventDO.target_type == "order",
                AuditEventDO.target_id == str(event.order_id),
                AuditEventDO.after_version == event.version,
                AuditEventDO.action == "orders.return",
                AuditEventDO.details["event"]["id"].astext == str(event.id),
            )
        ).all()
        if len(commands) != 1:
            raise AppError(409, "return_audit_missing", "无法唯一定位原退货，请核查订单审计")
        command_id = commands[0]
        changes = self.session.scalars(
            select(AuditEventDO).where(
                AuditEventDO.command_id == command_id,
                AuditEventDO.target_type == "adjustment",
            )
        ).all()
        try:
            targets = {UUID(change.target_id): change.details for change in changes}
        except ValueError as error:
            raise AppError(409, "invalid_return_audit", "原退货调整标识异常") from error
        rows = self.session.scalars(
            select(AdjustmentDO)
            .where(
                AdjustmentDO.receipt_id == event.receipt_id,
                (AdjustmentDO.command_id == command_id) | AdjustmentDO.id.in_(targets.keys()),
            )
            .order_by(AdjustmentDO.id)
            .with_for_update()
        ).all()
        if len(targets) != len(changes) or {row.id for row in rows} != targets.keys():
            raise AppError(409, "invalid_return_audit", "原退货与调整记录不一致，请核查审计")
        return command_id, [(row, targets[row.id]) for row in rows]

    def has_draft_claim(self, receipt_id):
        return self.session.scalar(
            select(SettlementDO.id)
            .where(
                SettlementDO.confirmed.is_(False),
                SettlementDO.review.contains(
                    {"entries": [{"source": {"receipt_id": str(receipt_id)}}]}
                ),
            )
            .limit(1)
        )
