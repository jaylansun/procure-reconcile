"""履约命令的公共字段。"""

from datetime import date

from app.common.order_fields import ReasonText
from app.domain.dto.versioned_command_dto import VersionedCommandDTO


class FulfilmentDTO(VersionedCommandDTO):
    """按实际发生日期登记，不能用录入时间代替。"""

    business_date: date
    reason: ReasonText
