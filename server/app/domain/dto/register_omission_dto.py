"""登记历史确认时未纳入的收货余额。"""

from typing import Literal
from uuid import UUID

from app.common.order_fields import QuantityText, ReasonText
from app.domain.dto.versioned_command_dto import VersionedCommandDTO


class RegisterOmissionDTO(VersionedCommandDTO):
    """同时检查收货版本和该维度余额，避免重复登记。"""

    kind: Literal["bill", "invoice"]
    receipt_id: UUID
    expected_available: QuantityText
    quantity: QuantityText
    reason: ReasonText
