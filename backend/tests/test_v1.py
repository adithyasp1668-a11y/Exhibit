from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from app.store import CaseStore

BASE = "/api/v1"
ALERT = dict(environment_id="exibit-lab", title="Checkout", service="checkoutservice",
             severity="high", observed_at="2026-12-27T12:00:00Z")


@pytest.fixture
def api(tmp_path, monkeypatch):
    for name in ("GOOGLE_API_KEY", "PROMETHEUS_URL", "LOKI_URL", "JAEGER_URL", "LAB_ADAPTER_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:"+"a"*32)
    monkeypatch.setenv("ALERTMANAGER_TOKEN", "b"*32)
    monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "")
    app = create_app(store=CaseStore(str(tmp_path/"cases.db")))
    return TestClient(app, headers={"Authorization": "Bearer "+"a"*32})


def write(api, path, data, key=None):
    return api.post(BASE+path, json=data, headers={"Idempotency-Key": key or str(uuid4())})


def test_case_job_and_review(api):
    key = str(uuid4())
    result = write(api, "/alerts", ALERT, key)
    assert result.status_code == 202
    assert write(api, "/alerts", ALERT, key).json() == result.json()
    assert write(api, "/alerts", dict(ALERT, title="Edited"), key).status_code == 409
    path = "/incidents/"+result.json()["incident_id"]
    version = dict(evidence_version=1)
    started = write(api, path+"/investigate", version)
    assert started.status_code == 202
    case = api.get(BASE+path).json()
    assert case["status"] == "awaiting_review", case
    assert case["finding"]["model_status"] == "unconfigured"
    assert write(api, path+"/investigate", version).json()["job_id"] == started.json()["job_id"]
    assert write(api, path+"/challenge", dict(version, omitted_source="prometheus")).status_code == 200
    assert api.get(BASE+path).json() == case
    rejected = write(api, path+"/review", dict(version, decision="reject", reason="Insufficient readings"))
    assert rejected.json()["review"]["actor_id"] == "alice"
    assert api.get(BASE+path+"/events", headers={"Last-Event-ID": "9999"}).text.startswith("event: reset")


def test_webhook_sender_and_replay(api):
    url = BASE+"/alerts/webhook"
    data = dict(alerts=[dict(status="firing", fingerprint="one", startsAt=ALERT["observed_at"],
                             labels=dict(service="checkoutservice", environment_id="exibit-lab", alertname="Error"))])
    assert api.post(url, json=data).status_code == 401
    headers = {"Authorization": "Bearer "+"b"*32}
    first = api.post(url, json=data, headers=headers)
    assert first.status_code == 202
    assert api.post(url, json=data, headers=headers).json()["created"] == []
    data["alerts"][0]["status"] = "resolved"
    assert api.post(url, json=data, headers=headers).json()["created"] == first.json()["created"]
    case, = api.get(BASE+"/incidents").json()["items"]
    assert case["status"] == "open" and len(case["alert_ids"]) == 2


def test_read_models_and_errors(api, monkeypatch):
    from app import order_dna
    monkeypatch.setattr(order_dna, "traces", lambda: [])
    for resource in ("services", "actions", "transactions", "evaluation", "integrations"):
        response = api.get(BASE+"/"+resource)
        assert response.status_code == 200
        assert {"items", "next_cursor"} <= response.json().keys()
    bad = api.post(BASE+"/alerts", json=ALERT)
    assert bad.status_code == 422
    assert {"message", "code", "request_id", "retryable"} <= bad.json().keys()
