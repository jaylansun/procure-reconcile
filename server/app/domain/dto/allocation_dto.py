from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.common.numbers import exact_decimal


class AllocationDTO(BaseModel):
    """按来源单位填写分配量的绝对值，方向由来源决定。"""

    model_config = ConfigDict(extra="forbid")
    line_id: UUID
    source_id: UUID
    source_version: int = Field(ge=1, strict=True)
    quantity: str = Field(pattern=r"^[0-9]{1,24}(\.[0-9]{1,6})?$")
    conversion_version: int | None = Field(default=None, ge=1, strict=True)

    @model_validator(mode="after")
    def valid(self):
        """拒绝零、负数和精度超限分配。"""
        q = exact_decimal(self.quantity, 6)
        if q <= 0 or q.adjusted() > 23:
            raise ValueError("分配量无效")
        return self
