"""按收货来源登记实际退回。"""

from typing import Literal
from uuid import UUID

from app.common.order_fields import QuantityText
from app.domain.dto.fulfilment_dto import FulfilmentDTO


class ReturnDTO(FulfilmentDTO):
    """多种数量分段分别提交，超收未纳入订单义务时使用 none。"""

    action: Literal["return"]
    receipt_id: UUID
    category: Literal["accepted", "problem", "excess"]
    obligation: Literal["replace", "reduce", "none"]
    quantity: QuantityText
    event_id: UUID | None = None
    corrects_id: UUID | None = None
    file_id: UUID | None = None
