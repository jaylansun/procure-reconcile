from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SettlementListQO(BaseModel):
    """独立查询对账单、发票。"""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["bill", "invoice"]
    offset: int = Field(default=0, ge=0, le=2**63 - 1)
    limit: int = Field(default=50, ge=1, le=100)
