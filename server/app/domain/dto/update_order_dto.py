"""编辑草稿或追加采购订单变更。"""

from pydantic import Field

from app.common.order_fields import ReasonText
from app.domain.dto.create_order_dto import CreateOrderDTO


class UpdateOrderDTO(CreateOrderDTO):
    """提交完整行列表，生效后的每次变更须写明原因。"""

    expected_version: int = Field(strict=True, ge=1)
    reason: ReasonText | None = None
