"""可定位的单元格和页面文本。"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Ratio = Annotated[float, Field(ge=0, le=1)]


class EvidenceDTO(BaseModel):
    """Excel 使用工作表和单元格。页面坐标按预览归一化，原点在左上。"""

    model_config = ConfigDict(extra="allow")
    id: str
    text: str
    sheet: str | None = None
    cell: str | None = None
    page: int | None = Field(default=None, ge=1)
    box: tuple[Ratio, Ratio, Ratio, Ratio] | None = None
    formula: str | None = None
    cache: str | None = None
    format: str | None = None
    merged: str | None = None
    warning: str | None = None
    hidden: bool | None = None
