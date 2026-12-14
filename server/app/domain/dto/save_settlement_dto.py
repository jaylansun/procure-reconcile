from pydantic import Field

from app.domain.dto.command_dto import CommandDTO
from app.domain.dto.settlement_dto import SettlementDTO


class SaveSettlementDTO(CommandDTO):
    """新增或完整修改草稿。"""

    data: SettlementDTO
    expected_version: int | None = Field(default=None, strict=True, ge=1)
