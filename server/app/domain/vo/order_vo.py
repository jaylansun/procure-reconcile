"""当前采购订单详情。"""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.domain.vo.fulfilment_event_vo import FulfilmentEventVO
from app.domain.vo.order_line_vo import OrderLineVO
from app.domain.vo.receipt_vo import ReceiptVO


class OrderVO(BaseModel):
    """订单头、明细、收货与完整履约历史。"""

    id: UUID
    order_no: str
    business_date: date
    status: Literal["draft", "active"]
    supplier_id: UUID
    supplier_name: str
    supplier_version: int
    version: int
    created_at: str
    net: str
    tax: str
    gross: str
    lines: list[OrderLineVO]
    receipts: list[ReceiptVO]
    events: list[FulfilmentEventVO]
