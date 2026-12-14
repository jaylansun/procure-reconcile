"""真实 PostgreSQL 与 LangGraph 检查点的断线、重放和迟到保护。"""

import io
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import func, select

from app.common.errors import AppError
from app.common.jobs.runner import _finish, run_one
from app.common.security.passwords import new_session_token
from app.config.settings import Settings
from app.entity.job_do import JobDO
from app.entity.settlement_do import SettlementDO
from app.main import create_app
from app.service.administrator_service import AdministratorService
from app.service.job_service import transition

pytestmark = pytest.mark.postgres
BASE = "/api/v1/imports"


@pytest.fixture
def imports_api(postgres_database, tmp_path):
    password = new_session_token()
    AdministratorService.initialize(postgres_database, "import-admin", password)
    settings = Settings(
        _env_file=None,
        instance_id="imports-test",
        environment="test",
        database_url=postgres_database.engine.url.render_as_string(hide_password=False),
        files_dir=tmp_path / "files",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get(BASE).status_code == 401
        auth = client.post(
            "/api/v1/auth/login",
            json={"username": "import-admin", "password": password, "device_name": "test"},
        )
        client.headers["Authorization"] = "Bearer " + auth.json()["token"]
        assert not client.get(BASE + "/model").json()["configured"]
        yield client


def _workbook():
    wb = Workbook()
    wb.active.append(["供应商", "演示厂"])
    wb.active.append(["物料", "单位", "数量", "单价"])
    wb.active.append(["螺丝", "件", 2, 3])
    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()


def _upload(client, content, filename="账单.xlsx"):
    upload = client.post(
        "/api/v1/files",
        params={"filename": filename},
        headers={"X-Command-ID": str(uuid4())},
        content=content,
    )
    assert upload.status_code in (200, 201)
    command = {"command_id": str(uuid4()), "file_id": upload.json()["file_id"]}
    response = client.post(BASE, json=command)
    assert response.status_code in (200, 201)
    assert client.post(BASE, json=command).json() == response.json()
    return response.json()


def _post(client, job, action, **fields):
    return client.post(
        f"{BASE}/{job['id']}/{action}",
        json={"command_id": str(uuid4()), "expected_version": job["version"], **fields},
    )


def test_interrupt_resume_save_link_once(imports_api, postgres_database):
    """字段确认、图恢复、关联草稿各自可重放。人工修订不得覆盖原候选。"""
    client = imports_api
    state = client.app.state
    original = _workbook()
    job = _upload(client, original)
    assert _upload(client, original, "换名.xlsx") == job
    state.maintenance_gate.set_maintenance(True)
    try:
        with pytest.raises(AppError):
            run_one(state)
    finally:
        state.maintenance_gate.set_maintenance(False)
    assert run_one(state)
    path = BASE + "/" + job["id"]
    detail = client.get(path).json()
    assert detail["status"] == "review", detail.get("error")
    assert detail["candidate"]["lines"][0]["quantity"] == "2"
    review = detail["candidate"]
    review["lines"][0]["quantity"] = "4"
    assert _post(client, job, "review", data=review).status_code == 409
    assert (
        _post(client, detail, "review", data={**review, "evidence_ids": ["fake"]}).status_code
        == 422
    )
    accepted = _post(client, detail, "review", data=review).json()
    assert accepted["status"] == "reviewed"
    assert run_one(state)
    # 模拟图完成后、业务提交前断线。再次启动必须识别已提交的检查点。
    with postgres_database.sessions.begin() as session:
        session.get(JobDO, UUID(job["id"])).pending_resume = True
    assert run_one(state)
    assert not run_one(state)
    assert client.get(path).json()["candidate"]["lines"][0]["quantity"] == "2"
    assert client.get(BASE + "?status=reviewed").json()["items"][0]["reviewed"] == review

    def create(name):
        res = client.post(
            f"/api/v1/{name}", json={"command_id": str(uuid4()), "data": {"name": "样本"}}
        )
        assert res.status_code == 201
        return res.json()["id"]

    body = {
        "command_id": str(uuid4()),
        "data": {
            "supplier_id": create("suppliers"),
            "kind": "bill",
            "number": "AA-100",
            "document_date": "2026-10-02",
            "period_start": "2026-10-01",
            "period_end": "2026-10-31",
            "import_id": accepted["id"],
            "import_version": accepted["version"],
            "lines": [
                {
                    "material_id": create("materials"),
                    "unit_id": create("units"),
                    "quantity": "4",
                    "unit_price": "3",
                    "basis": "tax_inclusive",
                    "tax_percent": "13",
                }
            ],
        },
    }
    draft = client.post("/api/v1/settlements", json=body)
    assert draft.status_code == 201, draft.text
    assert draft.json()["file_id"] == job["file_id"]
    assert draft.json()["status"] == "draft"
    assert client.post("/api/v1/settlements", json=body).json() == draft.json()
    body["command_id"] = str(uuid4())
    body["data"]["number"] = "ZZ-999"
    assert client.post("/api/v1/settlements", json=body).status_code == 409
    with postgres_database.sessions() as session:
        assert session.scalar(select(func.count()).select_from(SettlementDO)) == 1
    linked = client.get(path).json()
    assert linked["status"] == "linked" and linked["document_id"] == draft.json()["id"]


def test_expired_worker_cancellation_and_retry(imports_api, postgres_database):
    client = imports_api
    state = client.app.state
    job = _upload(client, _workbook())
    key = UUID(job["id"])
    previous = uuid4()
    with postgres_database.sessions.begin() as session:
        row = session.get(JobDO, key)
        row.attempt_id = previous
        row.lease_until = datetime.now(UTC) - timedelta(seconds=60)
        transition(row, "running")
    assert run_one(state)
    detail = client.get(BASE + "/" + job["id"]).json()
    assert detail["status"] == "review"
    assert not _finish(state, (key, previous, 2), None, "迟到错误")
    cancelled = _post(client, detail, "cancel").json()
    assert cancelled["status"] == "cancelled"
    with postgres_database.sessions.begin() as session:
        session.get(JobDO, key).previews = {"1": "old"}
    assert _post(client, cancelled, "retry").status_code == 200
    with postgres_database.sessions() as session:
        requeued = session.get(JobDO, key)
        assert requeued.result == requeued.previews == {}
    assert not _finish(state, (key, previous, 2), None, "旧尝试")
    assert run_one(state)
    final = client.get(BASE + "/" + job["id"]).json()
    assert final["status"] == "review"
    assert final["events"][-1]["attempt_id"] != str(previous)


def test_invalid_file_retained_for_diagnosis(imports_api):
    job = _upload(imports_api, b"broken")
    assert run_one(imports_api.app.state)
    detail = imports_api.get(BASE + "/" + job["id"]).json()
    assert detail["status"] == "failed"
    assert "损坏" in detail["error"]
    assert imports_api.get(f"/api/v1/files/{job['file_id']}/content").content == b"broken"


def test_unavailable_checkpoint_does_not_block_other_jobs(imports_api, monkeypatch):
    """单个恢复任务故障时退避，其他任务依旧可领，人工修订保持可读。"""
    state = imports_api.app.state
    first = _upload(imports_api, _workbook())
    assert run_one(state)
    path = BASE + "/" + first["id"]
    detail = imports_api.get(path).json()
    assert _post(imports_api, detail, "review", data=detail["candidate"]).status_code == 200

    def broken(*_):
        raise RuntimeError("checkpoint temporarily unavailable")

    monkeypatch.setattr("app.common.jobs.runner._checkpoint", broken)
    assert not run_one(state)
    second = _upload(imports_api, b"invalid bytes", "second.xlsx")
    assert run_one(state)
    assert imports_api.get(BASE + "/" + second["id"]).json()["status"] == "failed"
    assert imports_api.get(path).json()["reviewed"] == detail["candidate"]


def test_over_limit_cannot_be_reviewed_as_partial_draft(imports_api):
    """原件中第 501 条有效明细使整个批次失败，不能复核截断结果。"""
    wb = Workbook()
    wb.active.append(["物料", "数量"])
    for i in range(501):
        wb.active.append([f"物料{i}", 1])
    buf = io.BytesIO()
    wb.save(buf)
    job = _upload(imports_api, buf.getvalue())
    assert run_one(imports_api.app.state)
    detail = imports_api.get(BASE + "/" + job["id"]).json()
    assert detail["status"] == "failed" and "拆单" in detail["error"]
    assert not detail["candidate"]["lines"]
    assert (
        _post(imports_api, detail, "review", data={"lines": [{"material": "Bolt"}]}).status_code
        == 409
    )
