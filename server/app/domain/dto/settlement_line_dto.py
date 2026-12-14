from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.common.numbers import exact_decimal


class SettlementLineDTO(BaseModel):
    """外部明细以原始十进制文本传输，保留对方给出的含税金额。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID | None = None
    material_id: UUID
    unit_id: UUID
    quantity: str = Field(pattern=r"^-?[0-9]{1,19}(\.[0-9]{1,6})?$")
    unit_price: str = Field(pattern=r"^[0-9]{1,19}(\.[0-9]{1,6})?$")
    tax_percent: str = Field(pattern=r"^[0-9]{1,8}(\.[0-9]{1,4})?$")
    basis: Literal["tax_inclusive", "tax_exclusive"]
    gross: str | None = Field(default=None, pattern=r"^-?[0-9]{1,46}(\.[0-9]{1,2})?$")
    order_no: str | None = Field(default=None, max_length=100, pattern=r"^[^\x00]*$")

    @model_validator(mode="after")
    def check_numbers(self):
        """负数数量用于退货调整，金额正负按外部单据保留。"""
        q, p, r = (
            exact_decimal(self.quantity, 6),
            exact_decimal(self.unit_price, 6),
            exact_decimal(self.tax_percent, 4),
        )
        if q == 0 or p < 0 or r < 0 or q.adjusted() > 18 or p.adjusted() > 18 or r.adjusted() > 7:
            raise ValueError("数量、单价或税率超出范围")
        if self.gross is not None and exact_decimal(self.gross, 2).adjusted() > 45:
            raise ValueError("金额超出范围")
        return self
