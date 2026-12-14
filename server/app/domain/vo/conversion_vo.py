"""换算记录的展示数据。"""

from uuid import UUID

from pydantic import BaseModel


class ConversionVO(BaseModel):
    """一条已经确认的有向关系和版本。"""

    id: UUID
    material_id: UUID
    from_unit_id: UUID
    to_unit_id: UUID
    factor: str
    version: int
    created_at: str
