"""采购订单的检索条件。"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OrderListQO(BaseModel):
    """按供应商和生效状态查询分页订单。"""

    model_config = ConfigDict(extra="forbid")
    supplier_id: UUID | None = None
    status: Literal["draft", "active"] | None = None
    offset: int = Field(default=0, ge=0, le=2**63 - 1)
    limit: int = Field(default=20, ge=1, le=100)
