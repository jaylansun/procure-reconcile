"""实际确认占用的收货量。"""

from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class AllocationDO(BaseDO):
    """只登记正向收货覆盖，负向调整另记，不改写原数量。"""

    __tablename__ = "allocations"
    __table_args__ = (CheckConstraint("quantity>0", name="ck_allocation_quantity"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    confirmation_id: Mapped[UUID] = mapped_column(ForeignKey("confirmations.id"))
    receipt_id: Mapped[UUID] = mapped_column(ForeignKey("receipts.id"), index=True)
    line_id: Mapped[UUID]
    quantity: Mapped[Decimal] = mapped_column(Numeric(30, 6))
    gross: Mapped[Decimal] = mapped_column(Numeric(50, 2))
