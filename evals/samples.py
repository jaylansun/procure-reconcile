"""仅用标准答案生成可分发的模拟原件。运行时生成，不收集本机业务文档。"""

import io
import json
from pathlib import Path

import pypdfium2 as pdf
import xlwt
from openpyxl import Workbook
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "fixtures/manifest.json").read_text(encoding="utf-8"))
FIELDS = ["material", "unit", "quantity", "unit_price", "tax_percent", "gross"]


def truth(case):
    """标准答案按原件区分单据编号，扫描和文字页共用列契约。"""
    return {
        **MANIFEST["header"],
        "number": "AB-" + case["name"][:2],
        "lines": [MANIFEST["lines"][material] for material in case["pages"]],
    }


def rows(case):
    answer = truth(case)
    for index, line in enumerate(answer["lines"]):
        chinese = case["language"] == "zh"
        headers = ["供应商", "编号", "日期"] if chinese else ["Supplier", "Number", "Date"]
        fields = (
            ["物料", "单位", "数量", "单价", "税率", "金额"]
            if chinese
            else ["Material", "Unit", "Quantity", "Price", "Tax", "Gross"]
        )
        yield [
            [label, answer[field]]
            for label, field in zip(headers, ["supplier", "number", "document_date"], strict=True)
        ] + [fields, [line[key] for key in FIELDS]]


def _table(case, output, legacy):
    wb = xlwt.Workbook() if legacy else Workbook()
    for i, table in enumerate(rows(case)):
        if legacy:
            sheet = wb.add_sheet(f"Page{i + 1}")
            for r, row in enumerate(table):
                for c, value in enumerate(row):
                    sheet.write(r, c, value)
        else:
            sheet = wb.active if i == 0 else wb.create_sheet()
            sheet.title = f"第{i + 1}页"
            for row in table:
                sheet.append(row)
            sheet.merge_cells("B1:F1")
            sheet["E5"] = 0.13
            sheet["E5"].number_format = "0.00%"
            sheet["F5"].number_format = "0.00"
            if case.get("formula"):
                sheet["F5"] = "=C5*D5"
    wb.save(output)


def _draw(c, table):
    c.setFont("Helvetica", 18)
    for i, row in enumerate(table):
        c.drawString(50, 365 - 62 * i, "    ".join(row))


def scan(table):
    """把同一张文字页面渲染为不含文字层的扫描样本。"""
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(620, 450), invariant=True)
    _draw(c, table)
    c.showPage()
    c.save()
    with pdf.PdfDocument(buf.getvalue()) as doc:
        page = doc[0]
        bitmap = page.render(scale=2.3)
        image = bitmap.to_pil().convert("RGB")
        bitmap.close()
        page.close()
    return image


def generate(case):
    buf = io.BytesIO()
    ext = Path(case["name"]).suffix
    if ext in (".xls", ".xlsx"):
        _table(case, buf, ext == ".xls")
    elif ext == ".pdf":
        c = Canvas(buf, pagesize=(620, 450), invariant=True)
        for i, table in enumerate(rows(case), 1):
            if i in case.get("scans", []):
                c.drawImage(ImageReader(scan(table)), 0, 0, 620, 450)
            else:
                _draw(c, table)
            c.showPage()
        c.save()
    else:
        scan(next(rows(case))).save(buf, "JPEG" if ext == ".jpg" else "PNG")
    return buf.getvalue()
