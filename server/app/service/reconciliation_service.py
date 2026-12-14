"""手工和人审转单共用同一条核对与确认路径。"""

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal, localcontext
from uuid import UUID, uuid4

from app.common.errors import AppError
from app.common.order_fields import decimal_text
from app.domain.dto.allocation_dto import AllocationDTO
from app.domain.dto.audit_change_dto import AuditChangeDTO
from app.domain.dto.command_result_dto import CommandResultDTO
from app.entity.adjustment_do import AdjustmentDO
from app.entity.allocation_do import AllocationDO
from app.entity.confirmation_do import ConfirmationDO
from app.entity.material_do import MaterialDO
from app.entity.settlement_do import SettlementDO
from app.entity.stored_file_do import StoredFileDO
from app.entity.supplier_do import SupplierDO
from app.entity.unit_do import UnitDO
from app.repository.settlement_repository import SettlementRepository
from app.service.adjustment_service import AdjustmentService, share
from app.service.money_service import CALCULATION_VERSION, MoneyService
from app.service.source_candidate_service import SourceCandidateService


def _required(session, model, identifier):
    row = session.get(model, identifier)
    if not row:
        raise AppError(404, "reference_missing", "供应商、物料、单位或原件不存在")
    return row


def _line(session, item):
    m = _required(session, MaterialDO, item.material_id)
    u = _required(session, UnitDO, item.unit_id)
    amounts = MoneyService.calculate_line(
        item.quantity, item.unit_price, item.tax_percent, item.basis
    )
    return {
        **item.model_dump(mode="json"),
        "id": str(item.id or uuid4()),
        "material_name": m.name,
        "specification": m.specification,
        "material_version": m.version,
        "unit_name": u.name,
        "unit_version": u.version,
        "net": str(amounts.net),
        "tax": str(amounts.tax),
        "gross_entered": item.gross is not None,
        "calculated_gross": str(amounts.gross),
        "gross": item.gross if item.gross is not None else str(amounts.gross),
    }


def _summary(doc):
    return {
        "id": str(doc.id),
        "number": doc.number,
        "kind": doc.kind,
        "version": doc.version,
        "status": "confirmed" if doc.confirmed else "reviewed" if doc.review else "draft",
        "document_date": doc.document_date.isoformat(),
        "period_start": doc.period_start.isoformat(),
        "period_end": doc.period_end.isoformat(),
        "supplier_name": doc.content["supplier_name"],
        "supplier_id": str(doc.supplier_id),
        "gross": doc.content["gross"],
    }


def _view(doc):
    return {
        **_summary(doc),
        **doc.content,
        "file_id": str(doc.file_id) if doc.file_id else None,
        "import_id": str(doc.import_id) if doc.import_id else None,
        "review": doc.review,
    }


def _mark(context, doc, old_version, details):
    context.audit(
        AuditChangeDTO("settlement", str(doc.id), old_version, doc.version, details=details)
    )


def _source_gross(source, q, prior):
    if source["type"] == "adjustment":
        return share(
            Decimal(source["gross"]),
            Decimal(source["original_quantity"]),
            q,
            Decimal(source["applied"]) + prior,
        )
    return MoneyService.calculate_line(
        q, source["unit_price"], source["tax_percent"], source["basis"]
    ).gross


class ReconciliationService:
    """草稿不占用已确认余额，提交时在来源锁内重读余额、换算和版本。"""

    source_changed = staticmethod(AdjustmentService.changed)

    def __init__(self, session):
        self.session = session
        self.repo = SettlementRepository(session)
        self.matcher = SourceCandidateService(session)

    def list(self, query):
        return {
            "items": [_summary(row) for row in self.repo.latest(query)],
            "offset": query.offset,
            "limit": query.limit,
        }

    def detail(self, identifier):
        doc = self.repo.get(identifier)
        return self.repo.snapshot(doc) if doc.confirmed else _view(doc)

    def candidates(self, identifier):
        doc = self.repo.get(identifier)
        if doc.confirmed:
            raise AppError(409, "already_confirmed", "已确认单据请查看快照")
        return self.matcher.candidates(doc)

    def _editable(self, context, identifier, version):
        doc = self.repo.get(identifier, lock=True)
        if doc.confirmed:
            raise AppError(409, "already_confirmed", "已确认的单据只能通过后续调整处理")
        if version is None:
            raise AppError(422, "version_required", "缺少当前单据版本")
        context.expect_version(doc.version, version)
        return doc

    def save(self, context, command, identifier=None):
        data = command.data
        before = None
        if identifier:
            doc = self._editable(context, identifier, command.expected_version)
            before = _view(doc)
            if doc.kind != data.kind or data.import_id:
                raise AppError(422, "invalid_revision", "不能改变单据类型或覆盖原导入依据")
            if doc.import_id and data.file_id and doc.file_id != data.file_id:
                raise AppError(422, "invalid_original", "已复核的原件不可替换")
        else:
            if command.expected_version is not None:
                raise AppError(422, "unexpected_version", "新建单据不需要版本")
            doc = SettlementDO(id=uuid4(), version=0, kind=data.kind, confirmed=False)
        session = self.session
        supplier = _required(session, SupplierDO, data.supplier_id)
        lines = [_line(session, x) for x in data.lines]
        with localcontext() as ctx:
            ctx.prec = 90
            totals = {
                key: format(sum(Decimal(x[key]) for x in lines), ".2f")
                for key in ("net", "tax", "gross", "calculated_gross")
            }
        doc.content = {
            "supplier_name": supplier.name,
            "supplier_version": supplier.version,
            "lines": lines,
            "calculation_version": CALCULATION_VERSION,
            **totals,
        }
        doc.supplier_id = data.supplier_id
        doc.document_date = data.document_date
        doc.number = data.number
        doc.period_start = data.period_start
        doc.period_end = data.period_end
        doc.review = None
        doc.version += 1
        if not data.acknowledge_duplicate and self.repo.duplicate(doc):
            raise AppError(
                409, "duplicate_document", "同一供应商已有同类同编号单据，请核实是否仍需另存"
            )
        if data.import_id:
            from app.service.job_service import JobService

            doc.import_id = data.import_id
            doc.file_id = JobService.link_draft(
                context,
                data.import_id,
                data.import_version,
                doc.id,
                data.model_dump(mode="json", exclude={"import_id", "import_version"}),
            )
        elif data.file_id:
            doc.file_id = _required(session, StoredFileDO, data.file_id).file_id
        session.add(doc)
        session.flush()
        view = _view(doc)
        _mark(context, doc, command.expected_version, {"before": before, "after": view})
        return CommandResultDTO(200 if identifier else 201, view)

    def _calculate(self, doc, allocations):
        with localcontext() as ctx:
            ctx.prec = 90
            return self._compare(doc, allocations)

    def _compare(self, doc, allocations):
        choices = self.matcher.candidates(doc)
        lookup = {(lid, s["id"]): s for lid, items in choices.items() for s in items}
        entries = []
        used = defaultdict(Decimal)
        matched = defaultdict(list)
        pairs = set()
        for item in allocations:
            lid, sid = str(item.line_id), str(item.source_id)
            source = lookup.get((lid, sid))
            if not source:
                raise AppError(
                    409, "source_unavailable", "来源已用完、期间或物料不匹配，或缺少已确认换算"
                )
            if (lid, sid) in pairs:
                raise AppError(422, "duplicate_allocation", "同一行请合并相同来源的数量")
            pairs.add((lid, sid))
            conversion = source["conversion"]
            if item.source_version != source["version"] or item.conversion_version != (
                conversion and conversion["version"]
            ):
                raise AppError(409, "source_changed", "来源或单位换算版本已变化，请重新选择")
            q = Decimal(item.quantity)
            if used[sid] + q > Decimal(source["available"]):
                raise AppError(409, "overallocated", "分配合计超过来源当前可用量")
            factor = Decimal(conversion["factor"] if conversion else "1")
            converted = q * factor * source["sign"]
            if converted != converted.quantize(Decimal("0.000001")):
                raise AppError(422, "conversion_precision", "换算结果超过六位小数，请调整分配量")
            entry = {
                "line_id": lid,
                "source": source,
                "quantity": decimal_text(q),
                "converted": decimal_text(converted),
                "gross": str(_source_gross(source, q, used[sid])),
            }
            used[sid] += q
            entries.append(entry)
            matched[lid].append(entry)
        comparisons = []
        for line in doc.content["lines"]:
            lid = line["id"]
            rows = matched[lid]
            qty = sum((Decimal(x["converted"]) for x in rows), Decimal(0))
            gross = sum((Decimal(x["gross"]) for x in rows), Decimal("0.00"))
            # 确认差异后按实际覆盖分摊票面金额。未覆盖数量不生成收货额度。
            # 多个来源累计舍入取差，避免每次退货均按订单价或独立舍入。
            denominator = max(abs(qty), abs(Decimal(line["quantity"])))
            prior = Decimal(0)
            for row in rows:
                covered = abs(Decimal(row["converted"]))
                row["settled_gross"] = str(
                    share(Decimal(line["gross"]), denominator, covered, prior)
                )
                prior += covered
            issues = []
            if not rows:
                issues.append("缺少来源")
            if qty != Decimal(line["quantity"]):
                issues.append("数量")
            for row in rows:
                src = row["source"]
                factor = Decimal((src["conversion"] or {}).get("factor", "1"))
                if Decimal(line["unit_price"]) * factor != Decimal(src["unit_price"]):
                    issues.append("单价")
                if line["basis"] != src["basis"]:
                    issues.append("税价口径")
                if Decimal(line["tax_percent"]) != Decimal(src["tax_percent"]):
                    issues.append("税率")
                if line.get("order_no") and not src["order_match"]:
                    issues.append("订单号")
            if gross != Decimal(line["gross"]):
                issues.append("含税金额")
            if Decimal(line["gross"]) != Decimal(line["calculated_gross"]):
                issues.append("票面与行计算金额")
            comparisons.append(
                {
                    "line_id": lid,
                    "issues": list(dict.fromkeys(issues)),
                    "covered": decimal_text(qty),
                    "expected_gross": str(gross),
                    "quantity_difference": decimal_text(Decimal(line["quantity"]) - qty),
                    "gross_difference": str(Decimal(line["gross"]) - gross),
                }
            )
        return {
            "allocations": [x.model_dump(mode="json") for x in allocations],
            "entries": entries,
            "comparisons": comparisons,
        }

    def review(self, context, identifier, command):
        doc = self._editable(context, identifier, command.expected_version)
        doc.review = self._calculate(doc, command.allocations)
        doc.version += 1
        _mark(context, doc, command.expected_version, {"review": doc.review})
        return CommandResultDTO(200, _view(doc))

    def confirm(self, context, identifier, command):
        doc = self._editable(context, identifier, command.expected_version)
        if not doc.review:
            raise AppError(409, "not_reviewed", "请先核对来源和差异")
        allocations = [AllocationDTO.model_validate(x) for x in doc.review["allocations"]]
        current = self._calculate(doc, allocations)
        if current != doc.review:
            raise AppError(409, "stale_review", "核对依据或余额有变化，请重算并重新处理差异")
        reasons = {str(k): v for k, v in command.reasons.items()}
        if {x["line_id"] for x in current["comparisons"] if x["issues"]} != set(reasons):
            raise AppError(422, "reasons_required", "每个差异行都需要单独填写接受原因")
        doc.confirmed = True
        doc.version += 1
        now = datetime.now(UTC)
        cid = uuid4()
        snapshot = {
            **_view(doc),
            "confirmation_id": str(cid),
            "confirmed_at": now.isoformat(),
            "actor_id": context.actor_id,
            "reasons": reasons,
        }
        session = self.session
        session.add(
            ConfirmationDO(
                id=cid,
                document_id=doc.id,
                actor_id=context.actor_id,
                snapshot=snapshot,
                confirmed_at=now,
            )
        )
        session.flush()
        for entry in current["entries"]:
            source = entry["source"]
            q = Decimal(entry["quantity"])
            if source["type"] == "adjustment":
                adjustment = session.get(AdjustmentDO, UUID(source["id"]), with_for_update=True)
                adjustment.applied += q
                adjustment.version += 1
                context.audit(
                    AuditChangeDTO(
                        "adjustment",
                        str(adjustment.id),
                        adjustment.version - 1,
                        adjustment.version,
                        details={"confirmation_id": str(cid), "applied": str(q)},
                    )
                )
            if source["sign"] > 0:
                session.add(
                    AllocationDO(
                        confirmation_id=cid,
                        line_id=UUID(entry["line_id"]),
                        receipt_id=UUID(source["receipt_id"]),
                        quantity=q,
                        gross=Decimal(entry["settled_gross"]),
                    )
                )
        session.flush()
        _mark(
            context,
            doc,
            command.expected_version,
            {"confirmation_id": str(cid), "reasons": reasons},
        )
        return CommandResultDTO(200, snapshot)
