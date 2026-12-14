"""物料列表的接口展示对象。"""

from pydantic import BaseModel, Field

from app.domain.vo.material_vo import MaterialVO


class MaterialListVO(BaseModel):
    """物料分页展示对象，返回当前页记录和分页参数。"""

    items: list[MaterialVO]
    offset: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
