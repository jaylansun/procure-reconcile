"""撤销尚未履行的安排，或冲销录错的实际收退货。"""

from typing import Literal
from uuid import UUID

from app.domain.dto.fulfilment_dto import FulfilmentDTO


class ReverseEventDTO(FulfilmentDTO):
    """引用原事件并追加更正记录。"""

    action: Literal["cancel", "reverse"]
    event_id: UUID
