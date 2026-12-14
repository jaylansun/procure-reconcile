"""已确认的物料单位换算版本。"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class ConversionDO(BaseDO):
    """一个方向上的每次确认都新增一条记录，历史版本可以单独引用。"""

    __tablename__ = "conversions"
    __table_args__ = (
        UniqueConstraint(
            "material_id", "from_unit_id", "to_unit_id", "version", name="uq_conversion_version"
        ),
        CheckConstraint("from_unit_id <> to_unit_id", name="ck_conversion_direction"),
        CheckConstraint("factor > 0 AND version > 0", name="ck_conversion_positive"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    material_id: Mapped[UUID] = mapped_column(ForeignKey("materials.id"))
    from_unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id"))
    to_unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id"))
    factor: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    version: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
