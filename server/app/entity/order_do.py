"""采购订单主表。"""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class OrderDO(BaseDO):
    """订单的生命周期与履约进度分开，所有业务动作共用这一版本。"""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("status IN ('draft','active')", name="ck_order_status"),
        CheckConstraint("version > 0", name="ck_order_version"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_no: Mapped[str] = mapped_column(String(80), unique=True)
    business_date: Mapped[date] = mapped_column(Date)
    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"))
    supplier_name: Mapped[str] = mapped_column(String(200))
    supplier_version: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    version: Mapped[int] = mapped_column(BigInteger, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
