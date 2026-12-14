"""由当前订单版本、具体收货和退货事实生成可追溯的履约进度。"""

from decimal import Decimal

from app.common.order_fields import decimal_text
from app.domain.dto.line_amounts_dto import LineAmountsDTO
from app.domain.vo.fulfilment_event_vo import FulfilmentEventVO
from app.entity.fulfilment_event_do import FulfilmentEventDO
from app.entity.order_line_do import OrderLineDO
from app.entity.receipt_do import ReceiptDO
from app.repository.order_repository import OrderRepository
from app.service.money_service import MoneyService


class OrderProjectionService:
    """按订单行独立计算，待补占额度但不增加实物或已接受量。"""

    @staticmethod
    def receipts(repo: OrderRepository) -> list[ReceiptDO]:
        # 按登记版本排序，业务日期允许历史补录，不能用日期决定纳入的先后。
        return [repo.receipts[e.receipt_id] for e in repo.events.values() if e.action == "receive"]

    @staticmethod
    def balances(repo: OrderRepository, line: OrderLineDO) -> dict[str, Decimal]:
        totals = dict.fromkeys(
            ("arrived", "accepted", "pending", "reserved", "excess", "reduced", "replacement_due"),
            Decimal(0),
        )
        for row in repo.receipts.values():
            if row.order_line_id == line.id and not row.reversed:
                for name in ("arrived", "accepted", "pending", "reserved", "excess"):
                    totals[name] += getattr(row, name)
        for event in repo.events.values():
            if event.order_line_id != line.id or event.action != "return" or event.reversed:
                continue
            if event.details["obligation"] == "reduce":
                totals["reduced"] += event.quantity
            else:
                totals["replacement_due"] += event.remaining
        totals["due"] = line.quantity - totals["reduced"]
        # 已约定待退仍在问题池。已退待补则保留在专属补交事项，不供普通收货占用。
        totals["open_quantity"] = (
            totals["due"]
            - totals["accepted"]
            - totals["pending"]
            + totals["excess"]
            - totals["replacement_due"]
        )
        return totals

    @staticmethod
    def pricing(line: OrderLineDO) -> dict:
        return {
            "material_id": str(line.material_id),
            "material_name": line.material_name,
            "specification": line.specification,
            "material_version": line.material_version,
            "unit_id": str(line.unit_id),
            "unit_name": line.unit_name,
            "unit_version": line.unit_version,
            "unit_price": decimal_text(line.unit_price),
            "basis": line.basis,
            "tax_percent": decimal_text(line.tax_rate * 100),
            "tax_rate": format(line.tax_rate, ".6f"),
            "calculation_version": line.calculation_version,
            "price_version": line.price_version,
        }

    @classmethod
    def line(cls, repo: OrderRepository, line: OrderLineDO) -> dict:
        return {
            **cls.pricing(line),
            "id": str(line.id),
            "quantity": decimal_text(line.quantity),
            "original_quantity": decimal_text(line.original_quantity),
            "net": format(line.net, ".2f"),
            "tax": format(line.tax, ".2f"),
            "gross": format(line.gross, ".2f"),
            **{name: decimal_text(value) for name, value in cls.balances(repo, line).items()},
        }

    @staticmethod
    def receipt(row: ReceiptDO) -> dict:
        return {
            "id": str(row.id),
            "order_line_id": str(row.order_line_id),
            "business_date": row.business_date.isoformat(),
            "file_id": str(row.file_id) if row.file_id else None,
            "version": row.version,
            "reversed": row.reversed,
            "source": row.source,
            **{
                name: decimal_text(getattr(row, name))
                for name in (
                    "arrived",
                    "initial_accepted",
                    "initial_problem",
                    "initial_excess",
                    "accepted",
                    "pending",
                    "reserved",
                    "excess",
                )
            },
        }

    @staticmethod
    def event(row: FulfilmentEventDO) -> dict:
        return FulfilmentEventVO(
            id=row.id,
            action=row.action,
            business_date=row.business_date,
            created_at=row.created_at.isoformat(),
            reason=row.reason,
            receipt_id=row.receipt_id,
            order_line_id=row.order_line_id,
            related_id=row.related_id,
            corrects_id=row.corrects_id,
            version=row.version,
            quantity=decimal_text(row.quantity) if row.quantity is not None else None,
            remaining=decimal_text(row.remaining),
            reversed=row.reversed,
            details=row.details,
        ).model_dump(mode="json")

    @classmethod
    def snapshot(cls, repo: OrderRepository) -> dict:
        """仅保存当前约定与履约依据，避免变更历史递归嵌套。"""
        order = repo.order
        totals = MoneyService.sum_lines(
            LineAmountsDTO(line.net, line.tax, line.gross) for line in repo.lines.values()
        )
        return {
            "id": str(order.id),
            "order_no": order.order_no,
            "version": order.version,
            "supplier_id": str(order.supplier_id),
            "supplier_name": order.supplier_name,
            "supplier_version": order.supplier_version,
            "status": order.status,
            "business_date": order.business_date.isoformat(),
            "created_at": order.created_at.isoformat(),
            "net": str(totals.net),
            "tax": str(totals.tax),
            "gross": str(totals.gross),
            "lines": [cls.line(repo, line) for line in repo.lines.values()],
        }

    @classmethod
    def output(cls, repo: OrderRepository) -> dict:
        return {
            **cls.snapshot(repo),
            "receipts": [cls.receipt(row) for row in cls.receipts(repo)],
            "events": [cls.event(row) for row in repo.events.values()],
        }

    @classmethod
    def admit_excess(
        cls, repo: OrderRepository, line: OrderLineDO, added: Decimal
    ) -> dict[str, str]:
        """订单追加额度按登记顺序纳入尚未退回的超收；纳入后仍须人工判定接受。"""
        admitted = {}
        for row in cls.receipts(repo):
            if added <= 0:
                break
            if row.order_line_id == line.id and not row.reversed and row.excess > 0:
                amount = min(added, row.excess)
                row.excess -= amount
                row.version += 1
                admitted[str(row.id)] = decimal_text(amount)
                added -= amount
        return admitted
