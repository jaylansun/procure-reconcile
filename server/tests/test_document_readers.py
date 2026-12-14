"""原件证据、资源边界、规则候选及联网提取回归。"""

import io
import json
from uuid import uuid4

import httpx
import pytest
import xlwt
from openpyxl import Workbook
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from app.common.ai.candidates import by_rules, extract, verify
from app.common.documents.reader import isolated_parse, parse
from app.config.import_settings import ImportSettings
from app.domain.dto.candidate_dto import CandidateDTO


def _xlsx():
    wb = Workbook()
    wb.active.title = "记录"
    wb.active.append(["供应商", "示例厂"])
    wb.active.append(["物料", "单位", "数量", "单价", "金额"])
    wb.active.merge_cells("B1:D1")
    wb.active.append(["Bolt", "pcs", 23, 2.6, "=C3*D3"])
    wb.active["D3"].number_format = "#,##0.00"
    wb.active.append(["隐藏物料", "pcs", 1, 2, 2])
    wb.active.row_dimensions[4].hidden = True
    wb.create_sheet("备注").append(["待处理"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf():
    buf = io.BytesIO()
    c = Canvas(buf, invariant=True)
    for name in ("Bolt", "Nut"):
        c.drawString(30, 540, "Material Unit Quantity Price")
        c.drawString(30, 500, f"{name} pcs 12 3.25")
        c.drawString(30, 450, "Total 39")
        c.showPage()
    c.showPage()
    c.save()
    return buf.getvalue()


def _png():
    image = Image.new("RGB", (150, 250), "white")
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def test_workbook_preserves_formula_merge_hidden_and_multisheet():
    result = parse(_xlsx(), "sample.xlsx")
    cells = {(e["sheet"], e["cell"]): e for e in result["evidence"]}
    assert cells["记录", "B1"]["merged"] == "B1:D1"
    assert cells["记录", "E3"]["formula"] == "=C3*D3"
    assert cells["记录", "E3"]["text"] == ""
    assert cells["记录", "D3"]["format"] == "#,##0.00"
    assert cells["记录", "A4"]["hidden"]
    assert cells["备注", "A1"]["text"] == "待处理"
    fields = by_rules(result["evidence"])
    assert fields["supplier"] == "示例厂"
    assert [row["material"] for row in fields["lines"]] == ["Bolt"]
    assert fields["lines"][0]["gross"] == ""
    assert any("没有缓存" in issue for issue in result["issues"])


def test_xls_separate_biff_path():
    book = xlwt.Workbook()
    sheet = book.add_sheet("账单")
    sheet.write_merge(0, 0, 0, 2, "旧版")
    sheet.write(1, 0, 12.45)
    sheet.write(1, 1, xlwt.Formula("A2*3"))
    buf = io.BytesIO()
    book.save(buf)
    data = parse(buf.getvalue(), "old.xls")
    assert data["evidence"][0]["merged"] == "A1:C1"
    assert data["evidence"][1]["text"] == "12.45"
    assert data["evidence"][2]["formula"].startswith("=A2*")
    assert data["evidence"][2]["warning"] == "公式没有缓存"
    assert "旧版" in data["issues"][0]


def test_pdf_text_repeated_header_and_scan_routing(monkeypatch):
    def read(image):
        return [("OCR", [0.1, 0.4, 0.1, 0.1], 0.55)]

    monkeypatch.setattr("app.common.documents.reader.recognize", read)
    result = parse(_pdf(), "mixed.pdf")
    assert [page["method"] for page in result["pages"]] == ["text", "text", "ocr"]
    assert all(value.startswith("data:image/jpeg;base64,") for value in result["previews"].values())
    fields = by_rules(result["evidence"])
    assert [row["material"] for row in fields["lines"]] == ["Bolt", "Nut"]
    assert any("低置信度" in item for item in result["issues"])
    assert result["evidence"][-1]["page"] == 3
    for item in result["evidence"]:
        x, y, w, h = item["box"]
        assert 0 <= x < x + w <= 1 and 0 <= y < y + h <= 1


def test_rotated_image_orientation_then_box(monkeypatch):
    image = Image.new("RGB", (64, 128), "white")
    exif = Image.Exif()
    exif[274] = 6
    output = io.BytesIO()
    image.save(output, "JPEG", exif=exif)

    def read(im):
        assert im.size == (128, 64)
        return []

    monkeypatch.setattr("app.common.documents.reader.recognize", read)
    result = parse(output.getvalue(), "old.jpeg")
    assert result["pages"][0]["rotation"] == 90
    assert not result["evidence"]
    assert any("无可辨认" in issue for issue in result["issues"])


def test_resource_limits_and_password_rejection():
    with pytest.raises(ValueError, match="页数"):
        parse(_pdf(), "file.pdf", pages=1)
    with pytest.raises(ValueError, match="像素"):
        parse(_png(), "file.png", pixels=500)
    with pytest.raises(ValueError, match="过多"):
        parse(_xlsx(), "file.xlsx", cells=8)
    data = io.BytesIO()
    c = Canvas(data, encrypt=str(uuid4()))
    c.drawString(50, 70, "hidden")
    c.save()
    with pytest.raises(ValueError, match="解密"):
        isolated_parse(data.getvalue(), "pw.pdf", ImportSettings(_env_file=None))


def test_ocr_adjacent_fragments_and_merged_digits_remain_untrusted():
    items = [
        {"id": "e1", "page": 1, "box": [0, 0, 0.6, 0.03], "text": "Material Unit Quantity Price"},
        {"id": "e2", "page": 1, "box": [0, 0.71, 0.2, 0.045], "text": "Bolt pcs"},
        {"id": "e3", "page": 1, "box": [0.3, 0.713, 0.4, 0.033], "text": "10 12"},
        {"id": "e4", "page": 1, "box": [0, 0.85, 0.7, 0.04], "text": "Nut pcs 1012"},
    ]
    fields = by_rules(items)
    assert len(fields["lines"]) == 2
    assert fields["lines"][0]["quantity"] == "10"
    assert fields["lines"][1]["quantity"] == ""
    assert any("缺少" in s for s in verify(fields, items))


def _model():
    return ImportSettings(
        _env_file=None,
        model_endpoint="https://example.invalid/model",
        model_name="test-adapter",
        model_key=str(uuid4()),
        model_vision=True,
    )


def test_configured_text_and_image_contract_and_bad_reference(monkeypatch):
    def fake(url, **kwargs):
        payload = kwargs["json"]
        assert payload["messages"][1]["content"][1]["type"] == "image_url"
        content = json.dumps(
            {
                "supplier": "示例厂",
                "evidence_ids": ["e1", "made-up"],
                "lines": [{"material": "无证据", "quantity": "1.001"}],
            }
        )
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"total_tokens": 42},
            },
        )

    monkeypatch.setattr(httpx, "post", fake)
    result = extract(
        {
            "issues": [],
            "evidence": [{"id": "e1", "text": "示例厂"}],
            "pages": [{"page": 1, "method": "ocr"}],
            "previews": {"1": "placeholder"},
        },
        _model(),
    )
    assert result["candidate"]["evidence_ids"] == ["e1"]
    assert result["provider"] == "test-adapter"
    assert result["call"]["status"] == "ok"
    assert any("不存在的证据" in s for s in result["issues"])
    assert any("依据" in s for s in verify(result["candidate"], result["evidence"]))


def test_timeout_never_returns_fake_model_success(monkeypatch):
    def fake(*args, **kwargs):
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "post", fake)
    result = extract(parse(_xlsx(), "test.xlsx"), _model())
    assert result["provider"] == "规则提取"
    assert result["call"]["status"] == "timeout_unknown"
    assert any("计费" in s for s in result["issues"])


@pytest.mark.parametrize("value", [1, 1.5, "NaN", "1.0000001", "Infinity"])
def test_candidate_rejects_bad_quantity(value):
    with pytest.raises(ValueError):
        CandidateDTO.model_validate({"lines": [{"quantity": value}]})


def test_group_hidden_columns_and_cached_formula_not_sent(monkeypatch):
    """B:D 共享列维度，隐藏列中间及终点不得进入规则和模型请求。"""
    wb = Workbook()
    sheet = wb.active
    sheet.append(["物料", "单位", "单价", "税率", "数量", "金额"])
    sheet.append(["Bolt", "private-unit", "421.15", "12.87", "1", "=C2"])
    sheet.column_dimensions.group("B", "D", hidden=True)
    buf = io.BytesIO()
    wb.save(buf)
    result = parse(buf.getvalue(), "grouped.xlsx")
    values = {e["cell"]: e for e in result["evidence"]}
    assert {e["cell"] for e in values.values() if e["hidden"]} == {
        "B1",
        "C1",
        "D1",
        "B2",
        "C2",
        "D2",
    }
    line = by_rules(result["evidence"])["lines"][0]
    assert line["quantity"] == "1"
    assert line["unit"] == line["unit_price"] == line["tax_percent"] == ""
    values["F2"].update(warning=None, cache="421.15", text="421.15")
    assert by_rules(result["evidence"])["lines"][0]["gross"] == ""
    sent = []

    def fake(url, **kwargs):
        sent.extend(json.loads(kwargs["json"]["messages"][1]["content"][0]["text"]))
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "post", fake)
    extract(result, _model())
    assert {item["cell"] for item in sent} == {"A1", "A2", "E1", "E2", "F1"}


def test_rule_line_limit_includes_ocr_across_pages():
    from app.common.ai.candidates import CandidateLimitError

    evidence = []
    for page in range(1, 6):
        for row in range(101):
            evidence.append(
                {
                    "id": f"{page}-{row}",
                    "box": [0, row / 110, 1, 0.002],
                    "page": page,
                    "text": "Material Quantity" if row == 0 else "Bolt 10",
                }
            )
    assert len(by_rules(evidence)["lines"]) == 500
    evidence.append({"id": "last", "box": [0, 0.96, 1, 0.002], "page": 5, "text": "Nut 2"})
    with pytest.raises(CandidateLimitError, match="拆单"):
        by_rules(evidence)


@pytest.mark.parametrize("count", [0, 501])
def test_model_cannot_silently_drop_or_exceed_rows(monkeypatch, count):
    from app.common.ai.candidates import CandidateLimitError

    def fake(url, **kwargs):
        content = json.dumps({"lines": [{"material": "Bolt"}] * count})
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": content}}]},
        )

    monkeypatch.setattr(httpx, "post", fake)
    source = parse(_xlsx(), "case.xlsx")
    if count:
        with pytest.raises(CandidateLimitError, match="拆单"):
            extract(source, _model())
    else:
        result = extract(source, _model())
        assert result["call"]["status"] == "incomplete"
        assert len(result["candidate"]["lines"]) == 1


def test_scan_with_electronic_page_number_still_runs_ocr(monkeypatch):
    """电子页码不能让整页扫描表格被跳过。"""
    from reportlab.lib.utils import ImageReader

    output = io.BytesIO()
    c = Canvas(output, pagesize=(500, 700))
    c.drawString(240, 10, "1")
    c.drawImage(ImageReader(io.BytesIO(_png())), 20, 35, 460, 640)
    c.showPage()
    c.save()
    monkeypatch.setattr(
        "app.common.documents.reader.recognize",
        lambda image: [("Full page OCR", [0.2, 0.2, 0.6, 0.3], 0.96)],
    )
    parsed = parse(output.getvalue(), "with-page-number.pdf")
    assert parsed["pages"][0]["method"] == "ocr"
    assert parsed["evidence"][0]["text"] == "Full page OCR"
    assert any("大幅图片" in issue for issue in parsed["issues"])


@pytest.mark.parametrize(
    "label", ["单据日期", "账单日期：", "开票日期", "发票日期", "Document Date", "Invoice Date"]
)
def test_excel_adjacent_document_date(label):
    """日期与编号共行时，数据来自各自紧邻的值单元格。"""
    from datetime import date

    wb = Workbook()
    wb.active.append(["供应商", "示例厂"])
    wb.active.append([])
    wb.active.append([label, date(2026, 12, 14), "单据编号", "AA-09"])
    buf = io.BytesIO()
    wb.save(buf)
    result = parse(buf.getvalue(), "样本.xlsx")
    candidate = by_rules(result["evidence"])
    assert candidate["document_date"] == "2026-12-14"
    assert candidate["number"] == "AA-09"
    assert all(e["id"] in candidate["evidence_ids"] for e in result["evidence"] if e["row"] == 3)


@pytest.mark.parametrize("footer", [("Page", "1"), ("Page1",), ("Page 1 of 3",), ("第 1 页",)])
def test_scanned_pdf_page_marker_is_evidence_only(footer):
    """同一页的英文页脚可被 OCR 拆分或连写，均应只在证据中保留。"""
    import copy

    evidence = [
        {
            "id": "head",
            "page": 1,
            "box": [0.1, 0.4, 0.8, 0.03],
            "text": "Material Unit Quantity Price",
        },
        {"id": "row", "page": 1, "box": [0.1, 0.7, 0.8, 0.03], "text": "Bolt pcs 20 8"},
    ]
    evidence.extend(
        {"id": f"foot{i}", "page": 1, "box": [0.46 + i * 0.06, 0.946, 0.055, 0.035], "text": part}
        for i, part in enumerate(footer)
    )
    original = copy.deepcopy(evidence)
    lines = by_rules(evidence)["lines"]
    assert [row["material"] for row in lines] == ["Bolt"]
    assert lines[0]["evidence_ids"] == ["row"]
    assert evidence == original


def test_page_named_products_remain_in_document_body_and_tables():
    """正文、带完整数量的商品和 Excel 明细不能按页脚丢弃。"""
    evidence = [
        {
            "id": "h1",
            "page": 1,
            "box": [0.1, 0.4, 0.8, 0.03],
            "text": "Material Unit Quantity Price",
        },
        {"id": "a", "page": 1, "box": [0.1, 0.7, 0.8, 0.03], "text": "Page1"},
        {"id": "b", "page": 1, "box": [0.1, 0.93, 0.8, 0.03], "text": "Page pcs 1 2"},
        {"id": "h2", "page": 2, "box": [0.1, 0.4, 0.8, 0.03], "text": "Material Quantity"},
        {"id": "c", "page": 2, "box": [0.1, 0.93, 0.8, 0.03], "text": "Page 1"},
    ]
    lines = by_rules(evidence)["lines"]
    assert [(row["material"], row["quantity"]) for row in lines] == [
        ("Page1", ""),
        ("Page", "1"),
        ("Page", "1"),
    ]
    wb = Workbook()
    wb.active.append(["物料", "数量"])
    wb.active.append(["Page", 1])
    data = io.BytesIO()
    wb.save(data)
    assert (
        by_rules(parse(data.getvalue(), "test.xlsx")["evidence"])["lines"][0]["material"] == "Page"
    )
