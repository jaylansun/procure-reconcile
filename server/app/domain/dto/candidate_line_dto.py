"""待复核行。"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from app.common.numbers import exact_decimal

Text = Annotated[str, Field(max_length=500, pattern=r"^[^\x00]*$")]


class CandidateLineDTO(BaseModel):
    """缺失字段保留空白，由用户核实。所有精确数值须为十进制字符串。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    material: Text = ""
    unit: Text = ""
    quantity: Text = ""
    unit_price: Text = ""
    tax_percent: Text = ""
    gross: Text = ""
    evidence_ids: list[Text] = Field(default_factory=list, max_length=100)

    @field_validator("quantity", "unit_price", "tax_percent", "gross")
    @classmethod
    def validate_decimal(cls, value: str, info: ValidationInfo):
        if value:
            exact_decimal(value, {"gross": 2, "tax_percent": 4}.get(info.field_name, 6))
        return value
