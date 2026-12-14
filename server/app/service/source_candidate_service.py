"""生成可分配的来源，衔接履约事实与独立核对余额。"""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.common.order_fields import decimal_text
from app.repository.settlement_repository import SettlementRepository
from app.service.adjustment_service import remaining
from app.service.conversion_service import ConversionService


class SourceCandidateService:
    """同一供应商及业务期间内筛选，不自动绑定有歧义的来源。"""

    def __init__(self, session):
        self.repo = SettlementRepository(session)
        self.session = session

    def _balances(self, kind, supplier_id=None):
        from app.service.fulfilment_service import FulfilmentService

        rows = FulfilmentService.sources(self.session, supplier_id)
        ids = [UUID(row["id"]) for row in rows]
        used = defaultdict(Decimal)
        for a in self.repo.allocations(kind, ids):
            used[a.receipt_id] += a.quantity
        adjustments = defaultdict(list)
        for a in self.repo.adjustments(kind, ids):
            used[a.receipt_id] += a.quantity if a.quantity < 0 else remaining(a)
            if remaining(a) > 0:
                adjustments[a.receipt_id].append(a)
        for row in rows:
            rid = UUID(row["id"])
            balance = Decimal(row["quantity"]) - used[rid]
            yield row, balance, adjustments[rid]

    def omissions(self, kind):
        """历史期间内还有普通可用量的来源才可以转入跨期调整。"""
        periods = defaultdict(list)
        for supplier_id, start, end in self.repo.confirmed_periods(kind):
            periods[str(supplier_id)].append((start, end))
        if not periods:
            return []
        result = []
        for row, balance, _ in self._balances(kind):
            day = date.fromisoformat(row["business_date"])
            if balance > 0 and any(
                start <= day <= end for start, end in periods.get(row["supplier_id"], ())
            ):
                result.append({**row, "available": decimal_text(balance)})
        return result

    def available(self, doc):
        result = {}
        for row, balance, adjustments in self._balances(doc.kind, doc.supplier_id):
            if (
                balance > 0
                and doc.period_start.isoformat()
                <= row["business_date"]
                <= doc.period_end.isoformat()
            ):
                result[row["id"]] = {
                    **row,
                    "available": decimal_text(balance),
                    "type": "receipt",
                    "sign": 1,
                }
            for a in adjustments:
                if a.business_date > doc.period_end:
                    continue
                result[str(a.id)] = {
                    **row,
                    "receipt_version": row["version"],
                    "type": "adjustment",
                    "sign": 1 if a.quantity > 0 else -1,
                    "id": str(a.id),
                    "version": a.version,
                    "available": decimal_text(remaining(a)),
                    "reason": a.reason,
                    "adjustment_date": a.business_date.isoformat(),
                    "gross": str(a.gross),
                    "original_quantity": decimal_text(abs(a.quantity)),
                    "applied": decimal_text(a.applied),
                    "allocation_id": str(a.allocation_id) if a.allocation_id else None,
                }
        return result

    def candidates(self, doc):
        sources = self.available(doc)
        rows = {}
        conversions = {}
        for line in doc.content["lines"]:
            matches = []
            for source in sources.values():
                if source["material_id"] != line["material_id"] or (
                    Decimal(line["quantity"]) * source["sign"] <= 0
                ):
                    continue
                conversion = None
                if source["unit_id"] != line["unit_id"]:
                    key = (line["material_id"], source["unit_id"], line["unit_id"])
                    if key not in conversions:
                        conversions[key] = ConversionService.find(self.session, *map(UUID, key))
                    conversion = conversions[key]
                    if conversion is None:
                        continue
                matches.append(
                    {
                        **source,
                        "conversion": conversion,
                        "order_match": bool(
                            line.get("order_no") and line["order_no"] == source["order_no"]
                        ),
                    }
                )
            rows[line["id"]] = sorted(
                matches, key=lambda x: (not x["order_match"], x["business_date"], x["id"])
            )
        return rows
