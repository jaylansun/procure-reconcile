"""采购输入的十进制、标识及文本边界，不依赖数据库。"""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.common.order_fields import decimal_text
from app.domain.dto.confirm_conversion_dto import ConfirmConversionDTO
from app.domain.dto.disposition_dto import DispositionDTO
from app.domain.dto.material_dto import MaterialDTO
from app.domain.dto.order_line_dto import OrderLineDTO
from app.entity.order_line_do import OrderLineDO
from app.service.order_service import OrderService


def _line(**values):
    return OrderLineDTO.model_validate(
        {
            "material_id": uuid4(),
            "unit_id": uuid4(),
            "quantity": "1.123456",
            "unit_price": "10.123456",
            "basis": "tax_exclusive",
            "tax_percent": "13.9999",
            **values,
        }
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("quantity", 0.1),
        ("quantity", "0"),
        ("quantity", "-1"),
        ("quantity", "1000000000000"),
        ("quantity", "0.0000001"),
        ("unit_price", "0.1234567"),
        ("unit_price", "NaN"),
        ("unit_price", "-0.01"),
        ("tax_percent", "0.00001"),
        ("tax_percent", "-1"),
        ("tax_percent", "inf"),
        ("tax_percent", "1e8"),
        ("basis", "mixed"),
        ("unknown_field", "x"),
    ],
)
def test_reject_before_database_rounding(field, value):
    with pytest.raises(ValidationError):
        _line(**{field: value})


def test_large_values_fit_numeric_columns_without_rounding_input():
    item = _line(
        quantity="999999999999.999999",
        unit_price="999999999999.999999",
        tax_percent="99999999.9999",
    )
    row = OrderLineDO()
    OrderService._price(row, item, 3)
    assert row.tax_rate == Decimal("999999.999999")
    assert row.net == Decimal("999999999999999998000000.00")
    assert row.gross == Decimal("1000000999998999997999998000002.00")
    assert row.price_version == 3
    assert decimal_text(row.quantity) == item.quantity


@pytest.mark.parametrize("value", ["", "0", "-1", "1.0000001", "1e6", True, None])
def test_conversion_requires_positive_exact_strings(value):
    with pytest.raises(ValidationError):
        ConfirmConversionDTO(
            command_id=uuid4(),
            expected_version=0,
            material_id=uuid4(),
            from_unit_id=uuid4(),
            to_unit_id=uuid4(),
            factor=value,
        )


@pytest.mark.parametrize("value", ["", "  ", "\0", "a" * 201, "\ud800"])
def test_material_invalid_text(value):
    with pytest.raises(ValidationError):
        MaterialDTO(name=value)
    if value.strip():
        with pytest.raises(ValidationError):
            MaterialDTO(name="螺栓", specification=value)


@pytest.mark.parametrize("reason", ["", " \t", "错误\0", "a" * 1001])
def test_unsafe_or_missing_reason_is_rejected(reason):
    with pytest.raises(ValidationError):
        DispositionDTO(
            command_id=uuid4(),
            expected_version=1,
            action="accept",
            quantity="1",
            business_date="2026-10-01",
            reason=reason,
            receipt_id=uuid4(),
        )
