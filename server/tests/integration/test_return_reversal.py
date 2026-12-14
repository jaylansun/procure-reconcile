"""B06/B10 退货冲销须恢复各核对维度的原始覆盖和实际确认金额。"""

from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

import pytest

from tests.integration.test_reconciliation import (
    BASE,
    confirm,
    create,
    post,
    returned,
    review,
)
from tests.integration.test_reconciliation import (
    api as api,
)
from tests.integration.test_reconciliation import (
    purchase as purchase,
)

pytestmark = pytest.mark.postgres


def _settle(api, purchase, quantity, price, *, kind="bill", gross=None):
    """按实际单价确认十月收货或十一月退货，数量取单据方向。"""
    document = create(
        api,
        purchase,
        str(quantity),
        kind=kind,
        period="10" if quantity > 0 else "11",
        unit_price=price,
        gross=gross,
    )
    checked = review(api, document, [[str(abs(quantity))]])
    (comparison,) = checked["review"]["comparisons"]
    assert Decimal(comparison["covered"]) == quantity
    reasons = {comparison["line_id"]: "已核实折让及尾差"} if comparison["issues"] else {}
    return confirm(api, checked, reasons)


def _rows(api, kind="bill", resource="adjustments"):
    return api.get(f"{BASE}/{resource}", params={"kind": kind}).json()["items"]


def _effective_balance(rows):
    """已核销和仍可核销的数量均计入，排除释放量，逐笔分摊到分。"""
    quantity = gross = Decimal(0)
    for row in rows:
        original = Decimal(row["quantity"])
        active = Decimal(row["applied"]) + Decimal(row["remaining"])
        assert active + Decimal(row["released"]) == abs(original)
        quantity += active.copy_sign(original)
        gross += (Decimal(row["gross"]) * active / abs(original)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    return quantity, gross


def _reverse(api, purchase, after_return, *snapshots, replay=False):
    """冲销最近一笔退货，复查订单数量、原确认快照以及可选的命令重放。"""
    original, _ = purchase
    path = f"/api/v1/orders/{original['id']}"
    event = after_return["events"][-1]
    assert event["action"] == "return"
    payload = {
        "command_id": str(uuid4()),
        "expected_version": after_return["version"],
        "event_id": event["id"],
        "action": "reverse",
        "business_date": "2026-11-05",
        "reason": "退货数量录错",
    }
    result = api.post(path + "/events", json=payload)
    assert result.status_code == 200, result.text
    restored = result.json()
    assert restored["lines"] == original["lines"]
    assert restored["events"][-1]["related_id"] == event["id"]
    if replay:
        balances = [_rows(api, kind) for kind in ("bill", "invoice")]
        repeated = api.post(path + "/events", json=payload)
        assert repeated.headers["x-command-replayed"] == "true"
        assert repeated.json() == restored
        assert [_rows(api, kind) for kind in ("bill", "invoice")] == balances
    assert api.get(path).json() == restored
    for snapshot in snapshots:
        assert api.get(f"{BASE}/{snapshot['id']}").json() == snapshot
    return restored


@pytest.mark.parametrize("quantity", [5, 25, 100])
def test_uncovered_receipt_stays_available_after_reversal(api, purchase, quantity):
    """100 件只覆盖 80 件，冲销不得自动把另外 20 件变成已登记漏单。"""
    original, _ = purchase
    frozen = _settle(api, purchase, 80, "9.50")
    after_return = returned(api, original, str(quantity))
    credited = max(quantity - 20, 0)
    assert _effective_balance(_rows(api)) == (-credited, -Decimal("9.50") * credited)

    _reverse(api, purchase, after_return, frozen)
    (free,) = _rows(api, resource="omissions")
    assert free["id"] == original["receipts"][0]["id"]
    assert free["available"] == "20"
    assert _effective_balance(_rows(api)) == (0, 0)
    assert not _rows(api, "invoice")


def test_reverse_only_the_released_part_of_a_registered_omission(api, purchase):
    """未覆盖 20 件中已登记 10 件。退 15 释放 5，再冲销只需补回 5。"""
    original, _ = purchase
    frozen = _settle(api, purchase, 80, "10")
    (source,) = _rows(api, resource="omissions")
    post(
        api,
        "settlements/omissions",
        kind="bill",
        receipt_id=source["id"],
        expected_version=source["version"],
        expected_available="20",
        quantity="10",
        reason="原对账单漏计十件",
    )
    after_return = returned(api, original, "15")
    assert _effective_balance(_rows(api)) == (5, 50)
    _reverse(api, purchase, after_return, frozen)
    assert _effective_balance(_rows(api)) == (10, 100)
    (free,) = _rows(api, resource="omissions")
    assert free["available"] == "10"


@pytest.mark.parametrize(("bill_used", "invoice_used"), [(0, 0), (2, 5), (5, 2)])
def test_each_dimension_reverses_its_own_discount_and_usage(api, purchase, bill_used, invoice_used):
    """账单和发票单价、已核销量不同，分别检查未核销、部分及全部核销。"""
    original, _ = purchase
    terms = {"bill": ("9.50", bill_used), "invoice": ("9.20", invoice_used)}
    snapshots = [
        _settle(api, purchase, 100, price, kind=kind) for kind, (price, _) in terms.items()
    ]
    after_return = returned(api, original, "5")
    for kind, (price, used) in terms.items():
        if used:
            snapshots.append(_settle(api, purchase, -used, price, kind=kind))
        (row,) = _rows(api, kind)
        assert _effective_balance([row]) == (-5, -Decimal(price) * 5)
        assert (Decimal(row["applied"]), Decimal(row["remaining"])) == (used, 5 - used)

    _reverse(api, purchase, after_return, *snapshots, replay=True)
    for kind, (_, used) in terms.items():
        rows = _rows(api, kind)
        assert _effective_balance(rows) == (0, 0)
        assert sum(Decimal(row["applied"]) for row in rows) == used
        assert not _rows(api, kind, "omissions")


def test_partial_credit_retains_the_rounded_cent(api, purchase):
    """原确认 950.14，退 7 件应扣 66.51，先核销 3 件扣 28.50，尾差留在其余 4 件。"""
    original, _ = purchase
    frozen = _settle(api, purchase, 100, "9.50", gross="950.14")
    after_return = returned(api, original, "7")
    assert _effective_balance(_rows(api)) == (-7, Decimal("-66.51"))
    credit = _settle(api, purchase, -3, "9.50")
    assert credit["review"]["comparisons"][0]["expected_gross"] == "-28.50"
    (row,) = _rows(api)
    assert (row["applied"], row["remaining"]) == ("3", "4")

    _reverse(api, purchase, after_return, frozen, credit)
    assert _effective_balance(_rows(api)) == (0, 0)


def test_one_return_can_span_two_confirmed_prices(api, purchase):
    """先退最近确认的 50 件，再退先前确认的 20 件，冲销两笔共 590 元。"""
    original, _ = purchase
    first = _settle(api, purchase, 50, "9.50")
    last = _settle(api, purchase, 50, "8")
    after_return = returned(api, original, "70")
    assert {row["document_id"]: Decimal(row["gross"]) for row in _rows(api)} == {
        first["id"]: -190,
        last["id"]: -400,
    }
    _reverse(api, purchase, after_return, first, last)
    assert _effective_balance(_rows(api)) == (0, 0)


def test_corrected_return_uses_original_settled_amount(api, purchase):
    """订单价 10 元，确认价 9.50 元，退 5 冲销后改退 3 应仅扣 28.50 元。"""
    original, _ = purchase
    frozen = _settle(api, purchase, 100, "9.50")
    after_return = returned(api, original, "5")
    restored = _reverse(api, purchase, after_return, frozen)
    corrected = post(
        api,
        f"orders/{original['id']}/events",
        expected_version=restored["version"],
        action="return",
        receipt_id=original["receipts"][0]["id"],
        corrects_id=after_return["events"][-1]["id"],
        business_date="2026-11-06",
        quantity="3",
        category="accepted",
        obligation="reduce",
        reason="核实后实退三件",
    )
    assert corrected["lines"][0]["accepted"] == "97"
    assert _effective_balance(_rows(api)) == (-3, Decimal("-28.50"))
    assert api.get(f"{BASE}/{frozen['id']}").json() == frozen


def _return_again(api, restored, quantity, *snapshots):
    """冲销后再登记一次实际退货，核对原确认和已核销单据不变。"""
    result = post(
        api,
        f"orders/{restored['id']}/events",
        expected_version=restored["version"],
        action="return",
        receipt_id=restored["receipts"][0]["id"],
        business_date="2026-11-26",
        quantity=str(quantity),
        category="accepted",
        obligation="reduce",
        reason="重新核实实际退货",
    )
    for snapshot in snapshots:
        assert api.get(f"{BASE}/{snapshot['id']}").json() == snapshot
    assert not _rows(api, resource="omissions")
    assert not _rows(api, "invoice")
    return result


def test_full_return_after_partial_credit_reversal_keeps_one_cent(api, purchase):
    """退 50 分摊 475.01，先核销一半需扣 237.51，冲销再全退仍只扣 950.01。"""
    original, _ = purchase
    frozen = _settle(api, purchase, 100, "9.50", gross="950.01")
    after_return = returned(api, original, "50")
    assert _effective_balance(_rows(api)) == (-50, Decimal("-475.01"))
    credit = _settle(api, purchase, -25, "9.50", gross="-237.51")
    assert credit["review"]["comparisons"][0]["expected_gross"] == "-237.51"
    (row,) = _rows(api)
    assert (row["applied"], row["remaining"]) == ("25", "25")

    restored = _reverse(api, purchase, after_return, frozen, credit)
    assert _effective_balance(_rows(api)) == (0, 0)
    final = _return_again(api, restored, 100, frozen, credit)
    assert final["lines"][0]["accepted"] == "0"
    rows = _rows(api)
    assert sum(Decimal(item["applied"]) for item in rows) == 25
    assert _effective_balance(rows) == (-100, Decimal("-950.01"))


def test_newest_confirmation_still_has_priority_after_older_credit_reversal(api, purchase):
    """只核销旧账单的 20 件，冲销后再退 3 件应按新账单每件 8 元扣减。"""
    original, _ = purchase
    first = _settle(api, purchase, 50, "9.50")
    last = _settle(api, purchase, 50, "8")
    after_return = returned(api, original, "70")
    rows = {row["document_id"]: row for row in _rows(api)}
    assert rows[first["id"]]["quantity"] == "-20"
    assert rows[last["id"]]["quantity"] == "-50"

    # 两笔调整的候选顺序由标识决定，必须按原账单找到目标来源。
    document = create(api, purchase, "-20", period="11", unit_price="9.50")
    line_id = document["lines"][0]["id"]
    choices = api.get(f"{BASE}/{document['id']}/candidates").json()[line_id]
    source = next(item for item in choices if item["id"] == rows[first["id"]]["id"])
    checked = post(
        api,
        f"settlements/{document['id']}/review",
        expected_version=document["version"],
        allocations=[
            {
                "line_id": line_id,
                "source_id": source["id"],
                "source_version": source["version"],
                "conversion_version": None,
                "quantity": "20",
            }
        ],
    )
    (comparison,) = checked["review"]["comparisons"]
    assert comparison["expected_gross"] == "-190.00"
    reasons = {line_id: "按旧账单确认价核销"} if comparison["issues"] else {}
    credit = confirm(api, checked, reasons)
    assert {row["document_id"]: row["applied"] for row in _rows(api)} == {
        first["id"]: "20",
        last["id"]: "0",
    }

    restored = _reverse(api, purchase, after_return, first, last, credit)
    assert _effective_balance(_rows(api)) == (0, 0)
    final = _return_again(api, restored, 3, first, last, credit)
    assert final["lines"][0]["accepted"] == "97"
    assert _effective_balance(_rows(api)) == (-3, -24)


def test_reverse_earlier_return_preserves_later_rounding(api, purchase):
    """先后退 30 件分别扣 285.00 和 285.01，冲销前笔后余下 70 件只扣 665.00。"""
    original, _ = purchase
    frozen = _settle(api, purchase, 100, "9.50", gross="950.01")
    first = returned(api, original, "30")
    assert _effective_balance(_rows(api)) == (-30, Decimal("-285.00"))
    second = returned(api, first, "30")
    assert _effective_balance(_rows(api)) == (-60, Decimal("-570.01"))

    first_id = first["events"][-1]["id"]
    second_id = second["events"][-1]["id"]
    restored = post(
        api,
        f"orders/{original['id']}/events",
        action="reverse",
        expected_version=second["version"],
        event_id=first_id,
        business_date="2026-11-05",
        reason="只冲销前一笔退货",
    )
    events = {event["id"]: event for event in restored["events"]}
    assert events[first_id]["reversed"] and not events[second_id]["reversed"]
    assert restored["lines"] == first["lines"]
    assert _effective_balance(_rows(api)) == (-30, Decimal("-285.01"))
    final = _return_again(api, restored, 70, frozen)
    assert final["lines"][0]["accepted"] == "0"
    assert _effective_balance(_rows(api)) == (-100, Decimal("-950.01"))


@pytest.mark.parametrize("obstacle", ["draft", "order_audit", "adjustment_audit"])
def test_reversal_requires_unclaimed_source_and_complete_audit(
    api, purchase, postgres_database, obstacle
):
    """未解除分配或审计缺失时整笔回滚，两个核对维度均不得部分冲销。"""
    from sqlalchemy import delete

    from app.entity.audit_event_do import AuditEventDO

    original, _ = purchase
    for kind in ("bill", "invoice"):
        _settle(api, purchase, 100, "9.50", kind=kind)
    after_return = returned(api, original, "5")
    balances = [_rows(api, kind) for kind in ("bill", "invoice")]
    if obstacle == "draft":
        checked = review(api, create(api, purchase, "-5", period="11"), [["5"]])
        code = "draft_dependency"
    else:
        # 只在独立测试库模拟旧数据缺少一笔关键审计。
        target = original["id"] if obstacle == "order_audit" else balances[1][0]["id"]
        with postgres_database.sessions.begin() as session:
            result = session.execute(
                delete(AuditEventDO).where(
                    AuditEventDO.action == "orders.return", AuditEventDO.target_id == target
                )
            )
            assert result.rowcount == 1
        code = "return_audit_missing" if obstacle == "order_audit" else "invalid_return_audit"

    response = post(
        api,
        f"orders/{original['id']}/events",
        status=409,
        action="reverse",
        event_id=after_return["events"][-1]["id"],
        expected_version=after_return["version"],
        business_date="2026-11-06",
        reason="核查失败时不能按订单价估算",
    )
    assert response["error"]["code"] == code
    assert api.get(f"/api/v1/orders/{original['id']}").json() == after_return
    assert [_rows(api, kind) for kind in ("bill", "invoice")] == balances
    if obstacle == "draft":
        assert api.get(f"{BASE}/{checked['id']}").json() == checked
