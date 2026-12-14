"""已确认的核对结果。"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class ConfirmationDO(BaseDO):
    """单据与确认一对一，保存当时的分配依据、差异理由和金额。"""

    __tablename__ = "confirmations"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(ForeignKey("settlements.id"), unique=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("administrators.id"))
    snapshot: Mapped[dict] = mapped_column(JSONB)
    confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
