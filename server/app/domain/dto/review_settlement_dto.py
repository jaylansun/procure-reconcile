from pydantic import Field

from app.domain.dto.allocation_dto import AllocationDTO
from app.domain.dto.versioned_command_dto import VersionedCommandDTO


class ReviewSettlementDTO(VersionedCommandDTO):
    """编辑关联后重算，之前的人工处理不会自动带入。"""

    allocations: list[AllocationDTO] = Field(max_length=2000)
