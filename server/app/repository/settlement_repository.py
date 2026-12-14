"""账单和发票按维度查询，余额按稳定来源计算。"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.errors import AppError
from app.entity.adjustment_do import AdjustmentDO
from app.entity.allocation_do import AllocationDO
from app.entity.confirmation_do import ConfirmationDO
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
