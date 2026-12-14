"""采购订单的版本、收退货、处置及冲销记录。"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class FulfilmentEventDO(BaseDO):
    """每次命令追加一条事实，remaining 与 reversed 单独保存当前进度。"""

    __tablename__ = "fulfilment_events"
    __table_args__ = (
        UniqueConstraint("order_id", "version", name="uq_fulfilment_version"),
        CheckConstraint(
            "version > 0 AND remaining >= 0 AND remaining <= COALESCE(quantity,0)",
            name="ck_fulfilment_remaining",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"))
    order_line_id: Mapped[UUID | None] = mapped_column(ForeignKey("order_lines.id"))
    receipt_id: Mapped[UUID | None] = mapped_column(ForeignKey("receipts.id"))
    related_id: Mapped[UUID | None] = mapped_column(ForeignKey("fulfilment_events.id"))
    corrects_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("fulfilment_events.id"), unique=True
    )
    version: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(24))
    business_date: Mapped[date]
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    reason: Mapped[str | None] = mapped_column(String(1000))
    details: Mapped[dict] = mapped_column(JSONB)
    remaining: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=0)
    reversed: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
