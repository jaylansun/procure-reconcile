"""收货后的问题处理。"""

from typing import Literal
from uuid import UUID

from app.common.order_fields import QuantityText
from app.domain.dto.fulfilment_dto import FulfilmentDTO


class DispositionDTO(FulfilmentDTO):
    """问题货可转接受，也可预约退货或换货。"""

    action: Literal["accept", "exchange", "plan_return"]
    receipt_id: UUID
    quantity: QuantityText
