"""单个物料的接口展示对象。"""

from uuid import UUID

from pydantic import BaseModel, Field


class MaterialVO(BaseModel):
    """物料展示对象，返回稳定标识、名称、版本和时间。"""

    id: UUID
    name: str
    specification: str | None
    version: int = Field(ge=1)
    created_at: str = Field(json_schema_extra={"format": "date-time"})
    updated_at: str = Field(json_schema_extra={"format": "date-time"})
