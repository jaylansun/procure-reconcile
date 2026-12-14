"""换算记录分页。"""

from pydantic import BaseModel

from app.domain.vo.conversion_vo import ConversionVO


class ConversionListVO(BaseModel):
    """按物料及单位方向返回记录。"""

    items: list[ConversionVO]
    offset: int
    limit: int
