"""采购订单行与最近一次定价的精确金额。"""

from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class OrderLineDO(BaseDO):
    """用独立行 ID 引用来源，资料快照与含税、未税计算依据均可还原。"""

    __tablename__ = "order_lines"
    __table_args__ = (
        CheckConstraint(
            "quantity > 0 AND original_quantity > 0 AND unit_price >= 0 AND tax_rate >= 0",
            name="ck_order_line_numbers",
        ),
        CheckConstraint("basis IN ('tax_inclusive','tax_exclusive')", name="ck_order_line_basis"),
        CheckConstraint("gross = net + tax", name="ck_order_line_amounts"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"), index=True)
    position: Mapped[int]
    material_id: Mapped[UUID] = mapped_column(ForeignKey("materials.id"))
    material_name: Mapped[str] = mapped_column(String(200))
    material_version: Mapped[int] = mapped_column(BigInteger)
    specification: Mapped[str | None] = mapped_column(String(200))
    unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id"))
    unit_name: Mapped[str] = mapped_column(String(50))
    unit_version: Mapped[int] = mapped_column(BigInteger)
    original_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    basis: Mapped[str] = mapped_column(String(16))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    net: Mapped[Decimal] = mapped_column(Numeric(36, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(36, 2))
    gross: Mapped[Decimal] = mapped_column(Numeric(36, 2))
    calculation_version: Mapped[str] = mapped_column(String(32))
    price_version: Mapped[int] = mapped_column(BigInteger)
