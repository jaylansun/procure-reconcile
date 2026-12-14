"""采购明细的定价与履约进度。"""

from uuid import UUID

from pydantic import BaseModel


class OrderLineVO(BaseModel):
    """金额按订单约定量计算，履约应交另计退货减量。"""

    id: UUID
    material_id: UUID
    material_name: str
    material_version: int
    specification: str | None
    unit_id: UUID
    unit_name: str
    unit_version: int
    price_version: int
    quantity: str
    original_quantity: str
    unit_price: str
    tax_percent: str
    tax_rate: str
    basis: str
    calculation_version: str
    net: str
    tax: str
    gross: str
    due: str
    arrived: str
    accepted: str
    pending: str
    excess: str
    replacement_due: str
    reserved: str
    reduced: str
    open_quantity: str
