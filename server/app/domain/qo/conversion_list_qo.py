"""换算查询条件。"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConversionListQO(BaseModel):
    """默认只查最新版本，按需包含全部历史。"""

    model_config = ConfigDict(extra="forbid")
    material_id: UUID | None = None
    history: bool = False
    offset: int = Field(default=0, ge=0, le=2**63 - 1)
    limit: int = Field(default=20, ge=1, le=100)
