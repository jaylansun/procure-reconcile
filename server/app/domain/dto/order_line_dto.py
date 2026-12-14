"""录入的采购订单行。"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.common.order_fields import AmountText, PercentText, QuantityText


class OrderLineDTO(BaseModel):
    """以百分数输入税率，数量、单价和税率只接受精确字符串。"""

    model_config = ConfigDict(extra="forbid")
    id: UUID | None = None
    material_id: UUID
    unit_id: UUID
    quantity: QuantityText
    unit_price: AmountText
    basis: Literal["tax_inclusive", "tax_exclusive"]
    tax_percent: PercentText
