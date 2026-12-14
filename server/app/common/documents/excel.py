"""Excel 单元格证据。只读已有公式缓存，绝不执行公式或访问外链。"""

import io
import struct
from datetime import date, datetime, time
from decimal import Decimal
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.utils import column_index_from_string, get_column_letter
from xlrd import XL_CELL_DATE, XL_CELL_ERROR, open_workbook, xldate_as_datetime
from xlrd.formula import FMLA_TYPE_CELL, decompile_formula


def _text(value):
    if value is None:
        return ""
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, float):
        return format(Decimal(str(value)).normalize(), "f")
    return str(value)


def _xlsx(data, limit):
    if data.startswith(bytes.fromhex("D0CF11E0")):
        raise ValueError("文件可能受密码保护，请先解密并核实格式")
    with ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 3000 or sum(e.file_size for e in entries) > 48 * 1024**2:
            raise ValueError("Excel 解压后超过资源限制，请分拆导入")
    workbook = load_workbook(io.BytesIO(data), keep_links=False)
    cached = load_workbook(io.BytesIO(data), data_only=True, keep_links=False)
    for sheet in workbook:
        # 避免按样式拉高的维度扫描数十亿个空白格。
        if sheet.max_row * sheet.max_column > 25 * limit:
            raise ValueError("工作表范围过大，请删除空白行列后重试")
        merged = {m.start_cell.coordinate: str(m) for m in sheet.merged_cells.ranges}
        # 分组隐藏只在首列保存一个范围。逐格索引维度字典会创建默认的“可见”列。
        hidden_columns = set()
        for key, dimension in sheet.column_dimensions.items():
            if dimension.hidden:
                start = dimension.min or column_index_from_string(key)
                end = dimension.max or start
                if not 1 <= start <= end <= 16384:
                    raise ValueError("工作表列范围无效，请检查文件")
                hidden_columns.update(range(start, end + 1))
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                formula = str(cell.value) if cell.data_type == "f" else None
                saved = cached[sheet.title][cell.coordinate] if formula else cell
                text = _text(saved.value)
                if cell.number_format.endswith("%") and isinstance(saved.value, (int, float)):
                    text = format((Decimal(text) * 100).normalize(), "f") + "%"
                hidden = (
                    sheet.sheet_state != "visible"
                    or bool(sheet.row_dimensions[cell.row].hidden)
                    or cell.column in hidden_columns
                )
                yield {
                    "sheet": sheet.title,
                    "cell": cell.coordinate,
                    "row": cell.row,
                    "column": cell.column,
                    "text": text,
                    "raw": _text(cell.value),
                    "formula": formula,
                    "cache": _text(saved.value) if formula else None,
                    "format": cell.number_format,
                    "merged": merged.get(cell.coordinate),
                    "hidden": hidden,
                    "warning": "公式没有缓存"
                    if formula and saved.value is None
                    else ("公式或数值异常" if saved.data_type == "e" else None),
                }


def _biff_formulas(book, index):
    """BIFF8 通过记录表取出公式表达式，不执行计算。对不支持的表达式明确告警。"""
    formulas = {}
    if book.biff_version != 80:
        return formulas
    offset = book._sh_abs_posn[index]
    while offset + 4 <= len(book.mem):
        record, size = struct.unpack_from("<HH", book.mem, offset)
        offset += 4
        if record == 10:
            break
        if record == 6 and size >= 22:
            row, col = struct.unpack_from("<HH", book.mem, offset)
            count = struct.unpack_from("<H", book.mem, offset + 20)[0]
            tokens = book.mem[offset + 22 : offset + size]
            try:
                expression = decompile_formula(
                    book, tokens, count, FMLA_TYPE_CELL, browx=row, bcolx=col
                )
            except Exception:
                expression = None
            formulas[row, col] = "=" + expression if expression else "无法还原公式"
        offset += size
    return formulas


def _xls(data, limit):
    book = open_workbook(
        file_contents=data,
        formatting_info=True,
        ragged_rows=True,
        on_demand=True,
        logfile=io.StringIO(),
    )
    for index in range(book.nsheets):
        sheet = book.sheet_by_index(index)
        formulas = _biff_formulas(book, index)
        if sheet.nrows * sheet.ncols > 25 * limit:
            raise ValueError("工作表范围过大，请删除空白行列后重试")
        merged = {
            (r, c): f"{get_column_letter(c + 1)}{r + 1}:{get_column_letter(end_col)}{end_row}"
            for r, end_row, c, end_col in sheet.merged_cells
        }
        for r in range(sheet.nrows):
            for c, cell in enumerate(sheet.row(r)):
                formula = formulas.get((r, c))
                if not formula and (not cell.ctype or cell.value == ""):
                    continue
                value = cell.value
                fmt = book.format_map.get(book.xf_list[cell.xf_index].format_key)
                number_format = fmt.format_str if fmt else ""
                if cell.ctype == XL_CELL_DATE:
                    value = xldate_as_datetime(value, book.datemode)
                if number_format.endswith("%") and isinstance(value, (int, float)):
                    value = format((Decimal(str(value)) * 100).normalize(), "f") + "%"
                yield {
                    "sheet": sheet.name,
                    "cell": get_column_letter(c + 1) + str(r + 1),
                    "row": r + 1,
                    "column": c + 1,
                    "text": _text(value),
                    "raw": formula or _text(cell.value),
                    "formula": formula,
                    "cache": _text(cell.value) if formula else None,
                    "format": number_format,
                    "merged": merged.get((r, c)),
                    "hidden": bool(
                        sheet.visibility
                        or getattr(sheet.rowinfo_map.get(r), "hidden", 0)
                        or getattr(sheet.colinfo_map.get(c), "hidden", 0)
                    ),
                    "warning": "公式没有缓存"
                    if formula and cell.value == ""
                    else (
                        "公式或数值异常"
                        if cell.ctype == XL_CELL_ERROR or formula == "无法还原公式"
                        else None
                    ),
                }


def workbook_cells(data: bytes, ext: str, limit: int):
    """统一地址和工作表坐标；旧版 BIFF8 提取已保存结果及可恢复的公式。"""
    parser = _xlsx if ext == "xlsx" else _xls
    for i, cell in enumerate(parser(data, limit)):
        if i >= limit:
            raise ValueError("Excel 单元格过多，请分拆导入")
        yield cell
