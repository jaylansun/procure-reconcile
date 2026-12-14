"""按确认快照导出和解释，模型无写入权限。"""

import csv
import io
import json

import httpx
from sqlalchemy import select

from app.common.order_fields import decimal_text
from app.entity.adjustment_do import AdjustmentDO
from app.entity.allocation_do import AllocationDO
from app.entity.confirmation_do import ConfirmationDO
from app.entity.receipt_do import ReceiptDO
from app.service.adjustment_service import remaining


def _safe(text):
    value = str(text or "")
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


class SettlementReportService:
    """返回可核实的调整、解释和快照导出。"""

    @staticmethod
    def adjustments(session, kind):
        rows = session.execute(
            select(AdjustmentDO, ReceiptDO.source, ConfirmationDO.document_id)
            .join(ReceiptDO, ReceiptDO.id == AdjustmentDO.receipt_id)
            .outerjoin(AllocationDO, AllocationDO.id == AdjustmentDO.allocation_id)
            .outerjoin(ConfirmationDO, ConfirmationDO.id == AllocationDO.confirmation_id)
            .where(AdjustmentDO.kind == kind)
            .order_by(AdjustmentDO.created_at.desc())
        )
        return {
            "items": [
                {
                    "id": str(a.id),
                    "receipt_id": str(a.receipt_id),
                    "document_id": str(document_id) if document_id else None,
                    "source": source,
                    "reason": a.reason,
                    "business_date": a.business_date.isoformat(),
                    "quantity": decimal_text(a.quantity),
                    "gross": str(a.gross),
                    "applied": decimal_text(a.applied),
                    "released": decimal_text(a.released),
                    "remaining": decimal_text(remaining(a)),
                }
                for a, source, document_id in rows
            ]
        }

    @staticmethod
    def csv_bytes(doc):
        """每行保留多个来源和人工处理原因，防止外部文本变成公式。"""
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(
            [
                "类别",
                "单据号",
                "供应商",
                "起始",
                "结束",
                "物料",
                "规格",
                "单位",
                "数量",
                "单价",
                "口径",
                "税率%",
                "含税金额",
                "来源编号 / 版本 / 分配量",
                "差异项",
                "数量差",
                "含税差额",
                "接受原因",
                "确认编号",
                "确认时间",
            ]
        )
        for line, check in zip(doc["lines"], doc["review"]["comparisons"], strict=True):
            refs = [
                f"{e['source']['id']} / v{e['source']['version']} / {e['quantity']}"
                for e in doc["review"]["entries"]
                if e["line_id"] == line["id"]
            ]
            writer.writerow(
                [
                    doc["kind"],
                    _safe(doc["number"]),
                    _safe(doc["supplier_name"]),
                    doc["period_start"],
                    doc["period_end"],
                    _safe(line["material_name"]),
                    _safe(line["specification"]),
                    _safe(line["unit_name"]),
                    line["quantity"],
                    line["unit_price"],
                    line["basis"],
                    line["tax_percent"],
                    line["gross"],
                    " | ".join(refs),
                    "、".join(check["issues"]),
                    check["quantity_difference"],
                    check["gross_difference"],
                    _safe(doc["reasons"].get(line["id"])),
                    doc["confirmation_id"],
                    doc["confirmed_at"],
                ]
            )
        return stream.getvalue().encode("utf-8-sig")

    @staticmethod
    def explain(doc, settings):
        """只发送行标识、差异和差额。校验引用，输出不进入业务金额与原因。"""
        checks = doc["review"]["comparisons"]
        texts = {
            c["line_id"]: (
                "、".join(c["issues"])
                + f"。数量差 {c['quantity_difference']}，含税差额 {c['gross_difference']} 元。"
                if c["issues"]
                else "与已选来源一致。"
            )
            for c in checks
        }

        result = {"version": doc["version"], "explanations": texts, "provider": "规则"}
        if not settings.configured or not any(c["issues"] for c in checks):
            return result
        try:
            response = httpx.post(
                settings.model_endpoint,
                trust_env=False,
                timeout=30,
                headers={"Authorization": "Bearer " + settings.model_key.get_secret_value()},
                json={
                    "model": settings.model_name,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": "为每个差异行建议人工检查步骤。仅输出"
                            "以提供的 line_id 为键的 JSON 对象，值为中文文本。"
                            "不要推测原因、给出数字或建议自动接受。",
                        },
                        {"role": "user", "content": json.dumps(checks, ensure_ascii=False)},
                    ],
                },
            )
            response.raise_for_status()
            tips = json.loads(response.json()["choices"][0]["message"]["content"])
            if (
                not isinstance(tips, dict)
                or not tips
                or not tips.keys() <= texts.keys()
                or any(
                    not isinstance(t, str)
                    or not t.strip()
                    or len(t) > 500
                    or any(c.isdigit() for c in t)
                    for t in tips.values()
                )
            ):
                raise ValueError
            result["suggestions"] = tips
            result["provider"] = settings.model_name
        except (ValueError, TypeError, IndexError, KeyError, httpx.HTTPError):
            result["warning"] = "模型不可用或引用无效，仅展示可验证的差异"
        return result
