"""收货原始事实及可由后续事件核对的余额。"""

from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.entity.base_do import BaseDO


class ReceiptDO(BaseDO):
    """初始数量与价格快照只写一次，后续按具体收货来源更新可用量。"""

    __tablename__ = "receipts"
    __table_args__ = (
        CheckConstraint(
            "arrived > 0 AND arrived = initial_accepted + initial_problem "
            "AND initial_accepted >= 0 AND initial_problem >= initial_excess "
            "AND initial_excess >= 0",
            name="ck_receipt_arrival",
        ),
        CheckConstraint(
            "reserved >= 0 AND excess >= 0 AND pending >= reserved + excess AND accepted >= 0 "
            "AND pending + accepted <= arrived AND version > 0",
            name="ck_receipt_balance",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_line_id: Mapped[UUID] = mapped_column(ForeignKey("order_lines.id"), index=True)
    file_id: Mapped[UUID | None] = mapped_column(ForeignKey("stored_files.file_id"))
    business_date: Mapped[date]
    source: Mapped[dict] = mapped_column(JSONB)
    arrived: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    initial_accepted: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    initial_problem: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    initial_excess: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    accepted: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    pending: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    reserved: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    excess: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    reversed: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(BigInteger)
