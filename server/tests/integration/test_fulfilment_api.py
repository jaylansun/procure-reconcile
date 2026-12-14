"""采购履约在专用 PostgreSQL 中的连续业务验收。"""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.common.security.passwords import new_session_token
from app.config.settings import Settings
from app.entity.audit_event_do import AuditEventDO
from app.entity.order_line_do import OrderLineDO
from app.main import create_app
from app.service.administrator_service import AdministratorService
from app.service.conversion_service import ConversionService
from app.service.fulfilment_service import FulfilmentService

pytestmark = pytest.mark.postgres
DATE = "2026-10-01"


@pytest.fixture
def api(postgres_database, tmp_path):
    """每个案例通过新管理员设备会话从 HTTP 写入真实业务。"""
    password = new_session_token()
    AdministratorService.initialize(postgres_database, "order-test", password)
    settings = Settings(
        _env_file=None,
        environment="test",
        instance_id="order-test",
        database_url=postgres_database.engine.url.render_as_string(hide_password=False),
        files_dir=tmp_path / "files",
        maintenance_dir=tmp_path / "maintenance",
    )
    with TestClient(create_app(settings)) as client:
        token = client.post(
            "/api/v1/auth/login",
            json={
                "username": "order-test",
                "password": password,
                "device_name": "order-test",
            },
        ).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        yield client


def send(api, path, *, method="POST", status=200, **fields):
    response = api.request(method, "/api/v1/" + path, json={"command_id": str(uuid4()), **fields})
    assert response.status_code == status, response.text
    return response.json()


def catalog(api, resource, name, **fields):
    return send(api, resource, status=201, data={"name": name, **fields})["id"]


@pytest.fixture
def draft(api):
    return {
        "supplier_id": catalog(api, "suppliers", "供方"),
        "business_date": DATE,
        "lines": [
            {
                "material_id": catalog(api, "materials", "螺栓", specification="M8"),
                "unit_id": catalog(api, "units", "件"),
                "quantity": "100",
                "unit_price": "10",
                "tax_percent": "13.0000",
                "basis": "tax_inclusive",
            }
        ],
    }


@pytest.fixture
def active(api, draft):
    created = send(api, "orders", status=201, **draft)
    return send(api, f"orders/{created['id']}/activate", expected_version=created["version"])


def event(api, order, action, *, status=200, **fields):
    return send(
        api,
        f"orders/{order['id']}/events",
        status=status,
        action=action,
        expected_version=order["version"],
        business_date=DATE,
        reason="验收登记",
        **fields,
    )


def receive(api, order, arrived="100", accepted="90", problem="10", **extra):
    return event(
        api,
        order,
        "receive",
        order_line_id=order["lines"][0]["id"],
        arrived=arrived,
        accepted=accepted,
        problem=problem,
        **extra,
    )


def send_back(api, order, quantity, category="problem", obligation="replace", **extra):
    return event(
        api,
        order,
        "return",
        receipt_id=order["receipts"][-1]["id"],
        quantity=quantity,
        category=category,
        obligation=obligation,
        **extra,
    )


def amend(api, order, draft, *, status=200, **fields):
    return send(
        api,
        f"orders/{order['id']}",
        method="PUT",
        status=status,
        supplier_id=draft["supplier_id"],
        business_date=DATE,
        reason="协商调整",
        expected_version=order["version"],
        lines=[{**draft["lines"][0], "id": order["lines"][0]["id"], **fields}],
    )


def test_material_identity_and_directional_conversion_versions(api, postgres_database):
    first = catalog(api, "materials", " 螺栓 ", specification="M8")
    second = catalog(api, "materials", "螺栓", specification="M9")
    assert first != second
    assert api.get(f"/api/v1/materials/{second}").json()["specification"] == "M9"
    data = send(
        api,
        f"materials/{first}",
        method="PUT",
        material_id=first,
        expected_version=1,
        data={"name": "螺栓"},
    )
    assert data["version"] == 2 and data["specification"] is None
    send(
        api,
        f"materials/{first}",
        method="PUT",
        material_id=first,
        expected_version=1,
        data={"name": "旧页面"},
        status=409,
    )
    assert len(api.get("/api/v1/materials").json()["items"]) == 2
    box = catalog(api, "units", "箱")
    unit = catalog(api, "units", "件")
    inputs = {"material_id": first, "from_unit_id": box, "to_unit_id": unit}
    send(api, "conversions", **inputs, expected_version=0, factor="0", status=422)
    one = send(api, "conversions", **inputs, expected_version=0, factor="10", status=201)
    send(api, "conversions", **inputs, expected_version=0, factor="20", status=409)
    two = send(api, "conversions", **inputs, expected_version=1, factor="12", status=201)
    assert two["id"] != one["id"] and two["version"] == 2
    assert api.get("/api/v1/conversions").json()["items"] == [two]
    history = api.get(f"/api/v1/conversions?material_id={first}&history=true")
    assert history.json()["items"] == [two, one]
    with postgres_database.sessions() as session:
        assert ConversionService.find(session, UUID(first), UUID(box), UUID(unit)) == two
        assert ConversionService.find(session, UUID(second), UUID(box), UUID(unit)) is None
        assert ConversionService.find(session, UUID(first), UUID(unit), UUID(box)) is None


def test_rounded_lines_precision_and_draft_edit(api, draft, postgres_database):
    item = {
        **draft["lines"][0],
        "quantity": "1",
        "unit_price": "0.005000",
        "tax_percent": "13.1234",
    }
    draft["lines"] = [item, item]
    created = send(api, "orders", status=201, **draft)
    assert created["gross"] == "0.02"
    assert created["lines"][0]["tax_rate"] == "0.131234"
    with postgres_database.sessions() as session:
        line = session.get(OrderLineDO, UUID(created["lines"][0]["id"]))
        assert line.tax_rate == Decimal("0.131234") and line.unit_price == Decimal("0.005")
        assert line.quantity == 1 and line.gross == Decimal("0.01")
    receive(api, created, status=409)
    updated = amend(
        api, created, draft, quantity="2.000001", unit_price="100", basis="tax_exclusive"
    )
    assert updated["gross"] == "226.25" and len(updated["lines"]) == 1
    assert updated["lines"][0]["original_quantity"] == "2.000001"
    assert len(updated["events"][0]["details"]["lines"]) == 2
    amend(api, created, draft, status=409)
    assert api.get(f"/api/v1/orders/{created['id']}").json() == updated
    assert api.get("/api/v1/orders?status=draft").json()["items"] == [updated]
    assert not api.get("/api/v1/orders?status=active").json()["items"]


def test_receipt_replay_and_pinned_price_catalog_across_amendment(
    api, active, draft, postgres_database
):
    first = receive(api, active, "40", "40", "0")
    mid = draft["lines"][0]["material_id"]
    send(
        api,
        f"materials/{mid}",
        method="PUT",
        material_id=mid,
        expected_version=1,
        data={"name": "新名称", "specification": "M10"},
    )
    amend(api, first, draft, status=409, quantity="39")
    changed = amend(api, first, draft, unit_price="12")
    command_id = str(uuid4())
    last = receive(api, changed, "60", "60", "0", command_id=command_id)
    assert receive(api, changed, "60", "60", "0", command_id=command_id) == last
    assert last["lines"][0]["accepted"] == "100" and len(last["receipts"]) == 2
    assert last["lines"][0]["material_name"] == "螺栓"
    assert last["receipts"][0]["source"]["unit_price"] == "10"
    assert last["receipts"][1]["source"]["unit_price"] == "12"
    assert last["events"][1]["details"]["gross"] == "1000.00"
    assert api.get(f"/api/v1/orders/{last['id']}").json() == last
    with postgres_database.sessions() as session:
        sources = FulfilmentService.sources(session, UUID(draft["supplier_id"]))
        assert {s["unit_price"] for s in sources} == {"10", "12"}
        assert not FulfilmentService.sources(session, uuid4())
        audit = session.scalar(
            select(AuditEventDO).where(
                AuditEventDO.command_id == UUID(command_id), AuditEventDO.target_type == "order"
            )
        )
        assert audit.details["event"]["receipt_id"] == last["receipts"][-1]["id"]


def test_exchange_reservation_replacement_and_partial_delivery(api, active):
    """B02 原到货100，问题4转接受，6换货分两批，累计106。"""
    receive(api, active, "100", "90", "9", status=422)
    row = receive(api, active)
    rid = row["receipts"][0]["id"]
    accepted = event(api, row, "accept", receipt_id=rid, quantity="4")
    plan = event(api, accepted, "exchange", receipt_id=rid, quantity="6")
    assert plan["lines"][0]["accepted"] == "94" and plan["lines"][0]["pending"] == "6"
    event(api, plan, "accept", receipt_id=rid, quantity="1", status=409)
    event(api, plan, "plan_return", receipt_id=rid, quantity="1", status=409)
    send_back(api, plan, "1", status=409)
    returned = send_back(api, plan, "6", event_id=plan["events"][-1]["id"])
    reference = returned["events"][-1]["id"]
    assert returned["lines"][0]["replacement_due"] == "6"
    receive(api, returned, "6", "6", "0", status=409)
    first = receive(api, returned, "4", "4", "0", replacement_id=reference)
    event(api, first, "reverse", event_id=reference, status=409)
    receive(api, first, "3", "3", "0", replacement_id=reference, status=409)
    last = receive(api, first, "2", "2", "0", replacement_id=reference)
    line = last["lines"][0]
    assert (line["arrived"], line["accepted"], line["pending"], line["replacement_due"]) == (
        "106",
        "100",
        "0",
        "0",
    )
    assert last["receipts"][0]["initial_problem"] == "10"


def test_cancellation_changes_only_reservation_and_second_bad_replacement(api, active):
    """B01 问题货退回不扣接受量，补货有问题时可再退回减量。"""
    row = receive(api, active)
    rid = row["receipts"][0]["id"]
    plan = event(api, row, "plan_return", receipt_id=rid, quantity="10")
    cancelled = event(api, plan, "cancel", event_id=plan["events"][-1]["id"])
    assert cancelled["lines"][0] == row["lines"][0]
    returned = send_back(api, cancelled, "10")
    assert returned["lines"][0]["accepted"] == "90"
    repl = receive(api, returned, "10", "8", "2", replacement_id=returned["events"][-1]["id"])
    reduced = send_back(api, repl, "2", obligation="reduce")
    line = reduced["lines"][0]
    assert (line["due"], line["accepted"], line["original_quantity"]) == ("98", "98", "100")
    assert line["replacement_due"] == "0" and line["pending"] == "0"


@pytest.mark.parametrize(
    ("obligation", "due", "owed"), [("replace", "100", "5"), ("reduce", "95", "0")]
)
def test_accepted_returns_do_not_double_count(api, active, obligation, due, owed):
    """B03/B08 已接受退货只从净量扣一次。"""
    row = receive(api, active, "100", "100", "0")
    returned = send_back(api, row, "5", "accepted", obligation)
    line = returned["lines"][0]
    assert (line["due"], line["accepted"], line["replacement_due"]) == (due, "95", owed)
    send_back(api, returned, "96", "accepted", obligation, status=409)
    send_back(api, returned, "1", "problem", obligation, status=409)
    assert api.get(f"/api/v1/orders/{row['id']}").json() == returned


def test_excess_split_returns_and_admission(api, active, draft):
    """B09 真实超收和质量待处理同时存在，部分退回、部分变更后接受。"""
    receive(api, active, "105", "101", "4", status=409)
    row = receive(api, active, "105", "96", "9")
    rid = row["receipts"][0]["id"]
    assert row["lines"][0]["excess"] == "5" and row["lines"][0]["pending"] == "9"
    event(api, row, "accept", receipt_id=rid, quantity="5", status=409)
    accepted = event(api, row, "accept", receipt_id=rid, quantity="4")
    send_back(api, accepted, "1", "excess", "reduce", status=422)
    returned = send_back(api, accepted, "2", "excess", "none")
    assert returned["lines"][0]["due"] == "100"
    changed = amend(api, returned, draft, quantity="103")
    assert changed["events"][-1]["details"]["admitted_excess"] == {rid: "3"}
    final = event(api, changed, "accept", receipt_id=rid, quantity="3")
    assert final["lines"][0]["accepted"] == "103"
    assert final["receipts"][0]["initial_excess"] == "5"
    assert final["lines"][0]["replacement_due"] == "0"


def test_reversal_preserves_history_and_reinstates_balances(api, active, postgres_database):
    """B10 必须先解开依赖，再冲销并显式重录，重复更正不可覆盖。"""
    received = receive(api, active)
    receive_id = received["events"][-1]["id"]
    accepted = event(
        api, received, "accept", quantity="4", receipt_id=received["receipts"][0]["id"]
    )
    accept_id = accepted["events"][-1]["id"]
    returned = send_back(api, accepted, "5", "accepted", "reduce")
    return_id = returned["events"][-1]["id"]
    event(api, returned, "reverse", event_id=receive_id, status=409)
    event(api, returned, "reverse", event_id=accept_id, status=409)
    undone = event(api, returned, "reverse", event_id=return_id)
    assert undone["lines"] == accepted["lines"]
    corrected = send_back(api, undone, "6", "accepted", "reduce", corrects_id=return_id)
    assert corrected["events"][-1]["corrects_id"] == return_id
    redone = event(api, corrected, "reverse", event_id=corrected["events"][-1]["id"])
    removed = event(api, redone, "reverse", event_id=accept_id)
    reversed_order = event(api, removed, "reverse", event_id=receive_id)
    assert reversed_order["lines"] == active["lines"]
    assert reversed_order["receipts"][0]["reversed"]
    fixed = receive(api, reversed_order, "99", "99", "0", corrects_id=receive_id)
    assert fixed["events"][-1]["corrects_id"] == receive_id
    assert fixed["receipts"][0]["arrived"] == "100"
    receive(api, fixed, "1", "1", "0", corrects_id=receive_id, status=409)
    with postgres_database.sessions() as session:
        assert sorted(s["quantity"] for s in FulfilmentService.sources(session)) == ["0", "99"]


def test_two_devices_cannot_return_the_same_accepted_goods(api, active):
    """两个不同命令争用相同来源，只有一份可生效。"""
    order = receive(api, active)
    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=5)
        return api.post(
            f"/api/v1/orders/{order['id']}/events",
            json={
                "command_id": str(uuid4()),
                "expected_version": order["version"],
                "action": "return",
                "category": "accepted",
                "obligation": "reduce",
                "receipt_id": order["receipts"][0]["id"],
                "quantity": "80",
                "business_date": DATE,
                "reason": "并发验收",
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: submit(), range(2)))
    assert sorted(r.status_code for r in responses) == [200, 409]
    current = api.get(f"/api/v1/orders/{order['id']}").json()
    assert current["lines"][0]["accepted"] == "10" and len(current["events"]) == 4
