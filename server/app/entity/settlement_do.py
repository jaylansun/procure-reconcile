"""手工与导入共用的账单、发票工作副本。"""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class SettlementDO(BaseDO):
    """按单据维度保存当前版本，明细内使用稳定行编号。"""

    __tablename__ = "settlements"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('bill','invoice') AND version>0 AND period_start<=period_end",
            name="ck_settlement_shape",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.file_id"))
    import_id: Mapped[UUID | None] = mapped_column(unique=True)
    kind: Mapped[str] = mapped_column(String(10))
    number: Mapped[str] = mapped_column(String(100))
    document_date: Mapped[date]
    period_start: Mapped[date]
    period_end: Mapped[date]
    version: Mapped[int] = mapped_column(default=1)
    confirmed: Mapped[bool] = mapped_column(default=False)
    content: Mapped[dict] = mapped_column(JSONB)
    review: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
