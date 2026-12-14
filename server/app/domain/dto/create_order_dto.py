"""创建采购订单草稿。"""

from datetime import date
from uuid import UUID

from pydantic import Field

from app.common.order_fields import OrderNumber
from app.domain.dto.command_dto import CommandDTO
from app.domain.dto.order_line_dto import OrderLineDTO


class CreateOrderDTO(CommandDTO):
    """订单号留空时由系统生成。"""

    supplier_id: UUID
    order_no: OrderNumber | None = None
    business_date: date
    lines: list[OrderLineDTO] = Field(min_length=1, max_length=500)
