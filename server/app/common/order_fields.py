"""采购业务输入与 PostgreSQL 固定精度列共享的校验。"""

from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, StringConstraints

from app.common.numbers import exact_decimal


def _positive(value: str) -> str:
    if exact_decimal(value, 6) <= 0:
        raise ValueError("数量和换算系数必须大于零")
    return value


def _text(value: str) -> str:
    if "\0" in value:
        raise ValueError("文本不能包含空字符")
    value.encode("utf-8")
    return value


def decimal_text(value: Decimal) -> str:
    """数量与价格按非科学计数法显示，去掉数据库补齐的零。"""
    whole, _, fraction = format(value, "f").partition(".")
    return f"{whole}.{fraction.rstrip('0')}".rstrip(".")


# NUMERIC(18,6)；比例税率 NUMERIC(12,6)，API 另收百分数最多四位小数。
AmountText = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{1,12}(\.[0-9]{1,6})?$")
]
QuantityText = Annotated[AmountText, AfterValidator(_positive)]
PercentText = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{1,8}(\.[0-9]{1,4})?$")
]
ReasonText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=1000),
    AfterValidator(_text),
]
OrderNumber = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=80),
    AfterValidator(_text),
]
