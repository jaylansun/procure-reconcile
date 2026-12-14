"""有界文档读取器，在独立进程处理原件。输出证据、定位信息和展示用副本。"""

import base64
import io
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pypdfium2 as pdf
import pypdfium2.raw as pdfium
from PIL import Image, ImageOps

from app.common.documents.excel import workbook_cells
from app.common.documents.ocr import recognize

PARSER_VERSION = "2026.12.1"


def _page_text(page, bitmap):
    text = page.get_textpage()
    try:
        if text.count_chars() > 100_000:
            raise ValueError("单页文字过多，请分拆导入")
        conv = bitmap.get_posconv(page)
        for idx in range(text.count_rects()):
            x0, y0, x1, y1 = text.get_rect(idx)
            content = text.get_text_bounded(x0, y0, x1, y1).strip()
            if not content:
                continue
            left, top = conv.to_bitmap(x0, y1)
            right, bottom = conv.to_bitmap(x1, y0)
            box = [
                min(left, right) / bitmap.width,
                min(top, bottom) / bitmap.height,
                abs(right - left) / bitmap.width,
                abs(bottom - top) / bitmap.height,
            ]
            yield content, box, 1.0
    finally:
        text.close()


def _scan_below_header(page, blocks, area):
    """少量电子文字可能仅是页眉或页码，主体扫描图仍须整页识别。"""
    if not blocks or sum(len(text.strip()) for text, _, _ in blocks) > 100:
        return False
    for obj in page.get_objects(filter=[pdfium.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = obj.get_bounds()
        if abs((right - left) * (top - bottom)) >= area * 0.30:
            return True
    return False


def _pages(data, ext, limits):
    if ext != "pdf":
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as source:
            if source.width * source.height > limits["pixels"]:
                raise ValueError("图片像素过多，请缩小后导入")
            orientation = source.getexif().get(274, 1)
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((2600, 2600))
            yield image, [], {3: 180, 6: 90, 8: 270}.get(orientation, 0), False
        return
    with pdf.PdfDocument(data) as document:
        if len(document) > limits["pages"]:
            raise ValueError("PDF 页数超限，请分拆导入")
        for index in range(len(document)):
            page = document[index]
            try:
                width, height = page.get_size()
                if min(width, height) <= 0 or max(width, height) > 20_000:
                    raise ValueError("PDF 页面尺寸异常")
                scale = min(
                    2.7, 2600 / max(width, height), math.sqrt(limits["pixels"] / (width * height))
                )
                bitmap = page.render(scale=scale)
                try:
                    image = bitmap.to_pil().convert("RGB")
                    blocks = list(_page_text(page, bitmap))
                finally:
                    bitmap.close()
                yield (
                    image,
                    blocks,
                    page.get_rotation(),
                    _scan_below_header(page, blocks, width * height),
                )
            finally:
                page.close()


def _safe(value):
    if isinstance(value, str):
        return value.replace("\x00", "").encode("utf-8", "replace").decode()
    return value


def parse(data: bytes, filename: str, *, pages=24, pixels=24_000_000, cells=12_000):
    """Excel 保留单元格，PDF 逐页选择文字或 OCR，图像校正方向后再识别。"""
    ext = Path(filename).suffix.lower()[1:]
    items, issues, metadata, previews = [], [], [], {}

    def add(item):
        if len(items) >= cells:
            raise ValueError("证据过多，请分拆导入")
        if len(item["text"]) > 8192:
            raise ValueError("单块文本过长，请分拆导入")
        items.append({"id": f"e{len(items) + 1}", **{k: _safe(v) for k, v in item.items()}})

    if ext in ("xls", "xlsx"):
        if ext == "xls":
            issues.append("旧版 XLS 不重新计算公式，请复核已有缓存及表达式")
        for cell in workbook_cells(data, ext, cells):
            add(cell)
            if cell["warning"] and len(issues) < 60:
                issues.append(f"{cell['sheet']}!{cell['cell']} {cell['warning']}")
        if any(c.get("hidden") for c in items):
            issues.append("含隐藏区域，已保留证据并从自动候选排除")
    else:
        for index, (image, blocks, rotation, scan_body) in enumerate(
            _pages(data, ext, {"pixels": pixels, "pages": pages}), 1
        ):
            if scan_body:
                issues.append(f"第 {index} 页含少量文字和大幅图片，已转整页 OCR，请复核正文")
                blocks = []
            method = "text" if blocks else "ocr"
            if not blocks:
                try:
                    blocks = recognize(image)
                except (subprocess.SubprocessError, OSError, ValueError, ImportError):
                    issues.append(f"第 {index} 页 OCR 未完成，需人工补录")
                if not blocks:
                    issues.append(f"第 {index} 页无可辨认文字，请核实清晰度、方向或手工录入")
                elif any(score < 0.70 for _, _, score in blocks):
                    issues.append(f"第 {index} 页含低置信度区域，需复核")
            for content, box, score in blocks:
                x, y, w, h = box
                x, y = max(x, 0), max(y, 0)
                if x >= 1 or y >= 1 or w <= 0 or h <= 0:
                    continue
                add(
                    {
                        "text": content,
                        "page": index,
                        "box": [x, y, min(1 - x, w), min(1 - y, h)],
                        "confidence": round(score, 3),
                        "method": method,
                    }
                )
            image.thumbnail((1500, 1800))
            buf = io.BytesIO()
            image.save(buf, "JPEG", quality=80)
            previews[str(index)] = (
                "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
            )
            metadata.append(
                {
                    "page": index,
                    "rotation": rotation,
                    "width": image.width,
                    "height": image.height,
                    "method": method,
                }
            )
    if not items:
        issues.append("原件未读取到有效证据，需人工核实")
    return {
        "parser_version": PARSER_VERSION,
        "evidence": items,
        "issues": issues,
        "pages": metadata,
        "previews": previews,
    }


def isolated_parse(data, filename, settings):
    """子进程只接收内容、扩展名和资源上限；不继承模型及数据库凭据。"""
    limits = {"pages": settings.pages, "pixels": settings.pixels, "cells": settings.cells}
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "TMPDIR", "SYSTEMROOT")}
    env["OMP_THREAD_LIMIT"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.common.documents.reader",
            Path(filename).suffix,
            json.dumps(limits),
        ],
        cwd=Path(__file__).resolve().parents[3],
        input=data,
        capture_output=True,
        timeout=settings.timeout,
        env=env,
    )
    if proc.returncode:
        raise ValueError("读取进程中断，请检查文件或分拆后重试")
    reply = json.loads(proc.stdout)
    if "error" in reply:
        raise ValueError(reply["error"])
    return reply


def main():
    import resource

    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (1200 * 1024**2, 1200 * 1024**2))
    try:
        result = parse(sys.stdin.buffer.read(), "input" + sys.argv[1], **json.loads(sys.argv[2]))
        payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
        if len(payload.encode()) > 40 * 1024**2:
            raise ValueError("证据结果过大，请分拆导入")
    except Exception as error:
        message = "文件损坏或格式不符，请检查原件"
        if any(k in str(error).lower() for k in ("password", "encrypt", "密码")):
            message = "文件受密码保护，请先解密再导入"
        elif isinstance(error, ValueError) and str(error).startswith(
            ("Excel ", "PDF ", "工作表", "证据", "图片", "单页", "单块")
        ):
            message = str(error)[:120]
        payload = json.dumps({"error": message})
    print(payload)


if __name__ == "__main__":
    main()
