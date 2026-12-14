from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.dto.settlement_line_dto import SettlementLineDTO


class SettlementDTO(BaseModel):
    """可编辑账单或发票，允许自然月和自定期间。"""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    supplier_id: UUID
    kind: Literal["bill", "invoice"]
    number: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00]+$")
    document_date: date
    period_start: date
    period_end: date
    lines: list[SettlementLineDTO] = Field(min_length=1, max_length=500)
    file_id: UUID | None = None
    import_id: UUID | None = None
    import_version: int | None = Field(default=None, ge=1, strict=True)
    acknowledge_duplicate: bool = False

    @model_validator(mode="after")
    def check_fields(self):
        """先检查区间、行标识及导入引用成对出现。"""
        ids = [x.id for x in self.lines if x.id]
        if len(ids) != len(set(ids)) or self.period_start > self.period_end:
            raise ValueError("行号重复或期间无效")
        if (self.import_id is None) != (self.import_version is None):
            raise ValueError("缺少任务编号或复核版本")
        return self
