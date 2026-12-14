"""确认有方向的物料换算系数。"""

from uuid import UUID

from app.common.order_fields import QuantityText
from app.domain.dto.versioned_command_dto import VersionedCommandDTO


class ConfirmConversionDTO(VersionedCommandDTO):
    """首次确认用版本零，此后提交页面读到的版本。"""

    material_id: UUID
    from_unit_id: UUID
    to_unit_id: UUID
    factor: QuantityText
