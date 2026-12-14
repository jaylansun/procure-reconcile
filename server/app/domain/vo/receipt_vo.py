"""收货单、来源与问题池状态。"""

from datetime import date
from uuid import UUID

from pydantic import BaseModel


class ReceiptVO(BaseModel):
    """初始数量、当前实物与约定占用分别展示。"""

    id: UUID
    business_date: date
    order_line_id: UUID
    file_id: UUID | None
    arrived: str
    initial_accepted: str
    initial_problem: str
    initial_excess: str
    accepted: str
    pending: str
    reserved: str
    excess: str
    reversed: bool
    version: int
    source: dict
