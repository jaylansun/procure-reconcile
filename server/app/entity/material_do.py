"""物料与规格表的数据库映射。"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class MaterialDO(BaseDO):
    """保存物料名称和规格，后续单据通过稳定 ID 引用。"""

    __tablename__ = "materials"
    __table_args__ = (
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_material_name_nonblank"),
        CheckConstraint("version >= 1", name="ck_material_version_positive"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
    )

    name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    # 同名物料可以保存不同规格，例如 M8×30、M8×40。
    specification: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    # 每次成功修改递增，用于检查旧页面提交。
    version: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=1,
        server_default="1",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
