"""历史收货漏单和已覆盖退货的独立调整额度。"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class AdjustmentDO(BaseDO):
    """每个维度按来源追溯，正向余额可因尚未覆盖的退回而释放。"""

    __tablename__ = "adjustments"
    __table_args__ = (
        CheckConstraint(
            "quantity<>0 AND applied>=0 AND released>=0 "
            "AND applied+released<=abs(quantity) "
            "AND version>=1 AND kind IN ('bill','invoice')",
            name="ck_adjustment_balance",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    receipt_id: Mapped[UUID] = mapped_column(ForeignKey("receipts.id"), index=True)
    allocation_id: Mapped[UUID | None] = mapped_column(ForeignKey("allocations.id"))
    command_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str]
    business_date: Mapped[date]
    version: Mapped[int] = mapped_column(default=1)
    quantity: Mapped[Decimal] = mapped_column(Numeric(30, 6))
    gross: Mapped[Decimal] = mapped_column(Numeric(50, 2))
    applied: Mapped[Decimal] = mapped_column(Numeric(30, 6), default=0)
    released: Mapped[Decimal] = mapped_column(Numeric(30, 6), default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
