"""新收货、补货或更正后的收货。"""

from typing import Literal
from uuid import UUID

from app.common.order_fields import AmountText, QuantityText, ReasonText
from app.domain.dto.fulfilment_dto import FulfilmentDTO


class ReceiveDTO(FulfilmentDTO):
    """超收属于未接受问题池，由服务端计算并单独标记。"""

    action: Literal["receive"]
    order_line_id: UUID
    arrived: QuantityText
    accepted: AmountText
    problem: AmountText
    file_id: UUID | None = None
    replacement_id: UUID | None = None
    corrects_id: UUID | None = None
    reason: ReasonText | None = None
