"""订单查询结果。"""

from pydantic import BaseModel

from app.domain.vo.order_vo import OrderVO


class OrderListVO(BaseModel):
    """当前页包括可展示的订单与履约明细。"""

    items: list[OrderVO]
    offset: int
    limit: int
