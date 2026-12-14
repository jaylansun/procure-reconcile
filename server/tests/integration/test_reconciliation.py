"""通过真实 PostgreSQL 和登录后的 HTTP 验证跨期核对。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.common.security.passwords import new_session_token
from app.config.settings import Settings
from app.main import create_app
from app.service.administrator_service import AdministratorService

pytestmark = pytest.mark.postgres
BASE = "/api/v1/settlements"
DATE = "2026-10-21"


def post(api, path, status=None, **data):
    response = api.post("/api/v1/" + path, json={"command_id": str(uuid4()), **data})
    assert response.status_code in ((status,) if status else (201, 200)), response.text
    return response.json()


@pytest.fixture
def api(postgres_database, tmp_path):
    password = new_session_token()
    AdministratorService.initialize(postgres_database, "review-test", password)
    settings = Settings(
        _env_file=None,
        environment="test",
        instance_id="review-test",
        database_url=postgres_database.engine.url.render_as_string(hide_password=False),
        files_dir=tmp_path / "files",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get(BASE + "?kind=bill").status_code == 401
        token = client.post(
            "/api/v1/auth/login",
            json={"username": "review-test", "password": password, "device_name": "test"},
        ).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        yield client


def receive(api, order, q):
    return post(
        api,
        f"orders/{order['id']}/events",
        business_date=DATE,
        action="receive",
        expected_version=order["version"],
        order_line_id=order["lines"][0]["id"],
        arrived=q,
        accepted=q,
        problem="0",
    )


def returned(api, order, q):
    return post(
        api,
        f"orders/{order['id']}/events",
        business_date="2026-11-02",
        action="return",
        expected_version=order["version"],
        receipt_id=order["receipts"][0]["id"],
        quantity=q,
        category="accepted",
        obligation="reduce",
        reason="破损退回",
    )


@pytest.fixture
def purchase(api):
    def make(resource):
        return post(api, resource, data={"name": "验收-" + resource})["id"]

    line = dict(
        material_id=make("materials"),
        unit_id=make("units"),
        quantity="110",
        unit_price="10",
        tax_percent="13",
        basis="tax_inclusive",
    )
    order = post(api, "orders", supplier_id=make("suppliers"), business_date=DATE, lines=[line])
    active = post(api, "orders/" + order["id"] + "/activate", expected_version=1)
    return receive(api, active, "100"), line


def create(api, purchase, quantity="100", kind="bill", period="10", lines=None, **fields):
    order, line = purchase
    return post(
        api,
        "settlements",
        data=dict(
            kind=kind,
            number=str(uuid4()),
            supplier_id=order["supplier_id"],
            document_date=f"2026-{period}-25",
            period_start=f"2026-{period}-01",
            period_end=f"2026-{period}-30",
            lines=lines or [{**line, "quantity": quantity, **fields}],
        ),
    )


def candidates(api, doc):
    return api.get(f"{BASE}/{doc['id']}/candidates").json()


def review(api, doc, amounts, status=200):
    choices = candidates(api, doc)
    allocations = []
    for line, numbers in zip(doc["lines"], amounts, strict=True):
        for source, q in zip(choices[line["id"]], numbers, strict=False):
            allocations.append(
                dict(
                    line_id=line["id"],
                    source_id=source["id"],
                    source_version=source["version"],
                    quantity=q,
                    conversion_version=(source["conversion"] or {}).get("version"),
                )
            )
    return post(
        api,
        f"settlements/{doc['id']}/review",
        expected_version=doc["version"],
        allocations=allocations,
        status=status,
    )


def confirm(api, doc, reasons=None, status=200):
    return post(
        api,
        f"settlements/{doc['id']}/confirm",
        expected_version=doc["version"],
        reasons=reasons or {},
        status=status,
    )


def test_independent_dimensions_and_signed_partial_adjustments(api, purchase):
    """发票先行，账单确认后退货，两个维度分别处理调整。"""
    order, _ = purchase
    for kind in ("invoice", "bill"):
        doc = create(api, purchase, kind=kind)
        checked = review(api, doc, [["100"]])
        assert not checked["review"]["comparisons"][0]["issues"]
        payload = {"command_id": str(uuid4()), "expected_version": checked["version"]}
        path = f"{BASE}/{doc['id']}"
        frozen = api.post(path + "/confirm", json=payload).json()
        replay = api.post(path + "/confirm", json=payload)
        assert replay.headers["x-command-replayed"] == "true" and replay.json() == frozen
        assert frozen["gross"] == "1000.00"
    assert returned(api, order, "5")["lines"][0]["accepted"] == "95"
    assert api.get(path).json() == api.get(path + "/export").json() == frozen
    assert "100" in api.get(path + "/export?format=csv").content.decode("utf-8-sig")
    for q in ("2", "3"):
        doc = create(api, purchase, "-" + q, period="11")
        adj = candidates(api, doc)[doc["lines"][0]["id"]][0]
        assert adj["gross"] == "-50.00" and adj["allocation_id"]
        assert confirm(api, review(api, doc, [[q]]))["status"] == "confirmed"
    for kind, remaining in (("bill", "0"), ("invoice", "5")):
        rows = api.get(BASE + "/adjustments?kind=" + kind).json()["items"]
        assert len(rows) == 1 and rows[0]["remaining"] == remaining
    assert api.get(path).json() == frozen


def test_late_receipt_and_uncovered_return(api, purchase):
    order, _ = purchase
    confirm(api, review(api, create(api, purchase, "60"), [["60"]]))
    order = returned(api, order, "5")
    assert not api.get(BASE + "/adjustments?kind=bill").json()["items"]
    order = receive(api, order, "10")
    doc = create(api, purchase, "10", period="11")
    adjustment = candidates(api, doc)[doc["lines"][0]["id"]][0]
    assert adjustment["allocation_id"] is None and adjustment["available"] == "10"
    confirm(api, review(api, doc, [["10"]]))
    assert api.get(BASE + "/adjustments?kind=bill").json()["items"][0]["remaining"] == "0"
    old = create(api, purchase, "35")
    available = candidates(api, old)[old["lines"][0]["id"]]
    assert len(available) == 1 and available[0]["available"] == "35"


def test_equal_total_mismatched_lines_require_reasons(api, purchase):
    _, line = purchase
    doc = create(
        api, purchase, lines=[{**line, "quantity": "50", "unit_price": p} for p in ("11", "9")]
    )
    review(api, doc, [["51"], ["50"]], status=409)
    checked = review(api, doc, [["50"], ["50"]])
    assert checked["gross"] == "1000.00"
    issues = checked["review"]["comparisons"]
    assert [i["gross_difference"] for i in issues] == ["50.00", "-50.00"]
    confirm(api, checked, status=422)
    confirm(api, checked, {issues[0]["line_id"]: " "}, status=422)
    reasons = {i["line_id"]: "已核实折让" for i in issues}
    assert confirm(api, checked, reasons)["reasons"] == reasons


def test_receipt_version_and_reversal_protect_drafts(api, purchase):
    order, _ = purchase
    checked = review(api, create(api, purchase, "10"), [["10"]])
    post(
        api,
        f"orders/{order['id']}/events",
        action="reverse",
        business_date=DATE,
        expected_version=order["version"],
        event_id=order["events"][-1]["id"],
        reason="更正",
        status=409,
    )
    returned(api, order, "1")
    confirm(api, checked, status=409)
    fresh = review(api, checked, [["10"]])
    assert confirm(api, fresh)["status"] == "confirmed"


def test_concurrent_confirmations_cannot_overdraw(api, purchase):
    docs = [review(api, create(api, purchase, "70"), [["70"]]) for _ in range(2)]
    barrier = Barrier(2)

    def submit(d):
        barrier.wait(timeout=10)
        return api.post(
            f"{BASE}/{d['id']}/confirm",
            json={"command_id": str(uuid4()), "expected_version": d["version"]},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, docs)) == [200, 409]


def test_direct_unit_conversion_is_versioned(api, purchase):
    _, line = purchase
    unit = post(api, "units", data={"name": "双"})["id"]
    doc = create(api, purchase, "50", unit_id=unit, unit_price="20")
    assert not candidates(api, doc)[doc["lines"][0]["id"]]
    relation = dict(
        material_id=line["material_id"], from_unit_id=line["unit_id"], to_unit_id=unit, factor="0.5"
    )
    post(api, "conversions", expected_version=0, **relation)
    checked = review(api, doc, [["100"]])
    assert not checked["review"]["comparisons"][0]["issues"]
    post(api, "conversions", expected_version=1, **relation)
    confirm(api, checked, status=409)


def test_prorate_approved_amount_instead_of_original_price(api, purchase):
    """原价 1000，人审确认 950.01，分三笔退回后累计应为 -950.01。"""
    from decimal import Decimal

    order, _ = purchase
    doc = create(api, purchase, unit_price="9.50", gross="950.01")
    checked = review(api, doc, [["100"]])
    line_id = doc["lines"][0]["id"]
    frozen = confirm(api, checked, {line_id: "已核实折让和尾差"})
    entry = frozen["review"]["entries"][0]
    assert entry["settled_gross"] == "950.01" and entry["gross"] == "1000.00"
    assert doc["lines"][0]["gross_entered"]
    for q in ("30", "30", "40"):
        order = returned(api, order, q)
    entries = api.get(BASE + "/adjustments?kind=bill").json()["items"]
    assert len(entries) == 3
    assert sum(Decimal(x["gross"]) for x in entries) == Decimal("-950.01")


def test_multiple_receipts_and_draft_update(api, purchase):
    order, line = purchase
    receive(api, order, "10")
    doc = create(api, purchase, "100")
    assert not doc["lines"][0]["gross_entered"]
    data = {
        k: doc[k]
        for k in ("supplier_id", "kind", "period_start", "period_end", "document_date", "number")
    }
    data["lines"] = [{**line, "quantity": "110", "id": doc["lines"][0]["id"]}]
    changed = api.put(
        BASE + "/" + doc["id"],
        json={"command_id": str(uuid4()), "expected_version": 1, "data": data},
    ).json()
    assert changed["gross"] == "1100.00"
    options = candidates(api, changed)[changed["lines"][0]["id"]]
    assert len(options) == 2
    confirmed = confirm(api, review(api, changed, [[s["available"] for s in options]]))
    assert confirmed["review"]["comparisons"][0]["covered"] == "110"


def test_register_missed_part_once_after_confirmation(api, purchase):
    """历史确认漏掉部分收货，登记后只在对应维度保留一份可用量。"""
    path = BASE + "/omissions"
    assert not api.get(path + "?kind=bill").json()["items"]
    doc = create(api, purchase, "60")
    frozen = confirm(api, review(api, doc, [["60"]]))
    assert not api.get(path + "?kind=invoice").json()["items"]
    (row,) = api.get(path + "?kind=bill").json()["items"]
    assert row["available"] == "40"
    data = dict(
        receipt_id=row["id"],
        expected_version=row["version"],
        kind="bill",
        expected_available="40",
        reason="原对账单遗漏后半批",
    )
    post(api, "settlements/omissions", status=409, quantity="41", **data)
    command = dict(**data, quantity="20", command_id=str(uuid4()))
    created = post(api, "settlements/omissions", status=201, **command)
    assert created["gross"] == "200.00"
    assert post(api, "settlements/omissions", status=201, **command) == created
    post(api, "settlements/omissions", status=409, quantity="20", **data)
    assert api.get(path + "?kind=bill").json()["items"][0]["available"] == "20"
    later = create(api, purchase, "20", period="11")
    assert confirm(api, review(api, later, [["20"]]))["gross"] == "200.00"
    assert api.get(path + "?kind=bill").json()["items"][0]["available"] == "20"
    assert api.get(BASE + "/" + doc["id"]).json() == frozen
