from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints

from app.domain.dto.versioned_command_dto import VersionedCommandDTO


class ConfirmSettlementDTO(VersionedCommandDTO):
    """按存在差异的明细行编号提交人工接受原因。"""

    reasons: dict[
        UUID,
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, min_length=1, max_length=1024, pattern=r"^[^\x00]+$"
            ),
        ],
    ] = Field(default_factory=dict)
