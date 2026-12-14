"""履约来源、历史和待办余额。"""

from datetime import date
from uuid import UUID

from pydantic import BaseModel


class FulfilmentEventVO(BaseModel):
    """约定、退货、补货和更正之间通过事件编号关联。"""

    id: UUID
    action: str
    business_date: date
    created_at: str
    reason: str | None
    receipt_id: UUID | None
    order_line_id: UUID | None
    related_id: UUID | None
    corrects_id: UUID | None
    version: int
    quantity: str | None
    remaining: str
    reversed: bool
    details: dict
