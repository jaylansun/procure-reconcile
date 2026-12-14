"""在同一事务内读取订单、明细、收货与履约事件。"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.common.errors import AppError
from app.domain.qo.order_list_qo import OrderListQO
from app.entity.fulfilment_event_do import FulfilmentEventDO
from app.entity.order_do import OrderDO
from app.entity.order_line_do import OrderLineDO
from app.entity.receipt_do import ReceiptDO


class OrderRepository:
    """单个订单及所需的全部关联对象，避免逐行查询。"""

    def __init__(self, order: OrderDO):
        self.order = order
        self.lines: dict[UUID, OrderLineDO] = {}
        self.receipts: dict[UUID, ReceiptDO] = {}
        self.events: dict[UUID, FulfilmentEventDO] = {}

    @staticmethod
    def check_number(session: Session, order_no: str, order_id: UUID) -> None:
        exists = session.scalar(
            select(OrderDO.id).where(OrderDO.order_no == order_no, OrderDO.id != order_id)
        )
        if exists:
            raise AppError(409, "order_number_exists", "该订单号已使用，请换一个订单号")

    @classmethod
    def _load(cls, session: Session, orders: list[OrderDO]) -> list["OrderRepository"]:
        if not orders:
            return []
        grouped = {order.id: cls(order) for order in orders}
        lines = (
            select(OrderLineDO)
            .where(OrderLineDO.order_id.in_(grouped.keys()))
            .order_by(OrderLineDO.position)
        )
        for line in session.scalars(lines):
            grouped[line.order_id].lines[line.id] = line
        receipts = (
            select(ReceiptDO, OrderLineDO.order_id)
            .join(OrderLineDO)
            .where(OrderLineDO.order_id.in_(grouped.keys()))
            .order_by(ReceiptDO.id)
        )
        for receipt, order_id in session.execute(receipts):
            grouped[order_id].receipts[receipt.id] = receipt
        events = (
            select(FulfilmentEventDO)
            .where(FulfilmentEventDO.order_id.in_(grouped.keys()))
            .order_by(FulfilmentEventDO.version)
        )
        for event in session.scalars(events):
            grouped[event.order_id].events[event.id] = event
        return list(grouped.values())

    @classmethod
    def get(cls, session: Session, order_id: UUID, *, write: bool = False) -> "OrderRepository":
        stmt = select(OrderDO).where(OrderDO.id == order_id)
        order = session.scalar(stmt.with_for_update(read=not write))
        if not order:
            raise AppError(404, "order_not_found", "订单不存在")
        return cls._load(session, [order])[0]

    @classmethod
    def page(cls, session: Session, query: OrderListQO) -> list["OrderRepository"]:
        stmt = select(OrderDO)
        if query.status:
            stmt = stmt.where(OrderDO.status == query.status)
        if query.supplier_id:
            stmt = stmt.where(OrderDO.supplier_id == query.supplier_id)
        # 与写入方共享订单头行锁，保证明细、当前进度和事件来自同一版本。
        stmt = (
            stmt.order_by(OrderDO.created_at.desc(), OrderDO.id.desc())
            .offset(query.offset)
            .limit(query.limit)
            .with_for_update(read=True)
        )
        return cls._load(session, list(session.scalars(stmt)))

    @staticmethod
    def sources(session: Session, supplier_id: UUID | None = None) -> list[ReceiptDO]:
        stmt = select(ReceiptDO).join(OrderLineDO).join(OrderDO)
        if supplier_id is not None:
            stmt = stmt.where(OrderDO.supplier_id == supplier_id)
        return list(session.scalars(stmt.order_by(ReceiptDO.business_date, ReceiptDO.id)))
