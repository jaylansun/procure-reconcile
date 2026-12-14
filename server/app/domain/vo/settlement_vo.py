from typing import Literal

from pydantic import BaseModel, ConfigDict


class SettlementVO(BaseModel):
    """返回草稿、已核对或已确认结果，含依据与历史版本。"""

    model_config = ConfigDict(extra="allow")
    id: str
    supplier_id: str
    supplier_name: str
    kind: Literal["bill", "invoice"]
    number: str
    version: int
    status: Literal["draft", "reviewed", "confirmed"]
    period_start: str
    period_end: str
    document_date: str
    gross: str
    lines: list[dict]
    review: dict | None
