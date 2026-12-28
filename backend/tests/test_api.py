"""The HTTP layer: wiring, contract, listing, readiness and the offline demo. No model calls."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from app.schemas import AlertIn, AskOut
from app.store import CaseStore

ROOT = Path(__file__).resolve().parents[2]

# What the frontend, the demo and the docs call. Removing or renaming one of these breaks them.
CONTRACT = {
    "GET /api/v1/actions",
    "GET /api/v1/actions/{action_id}",
    "GET /api/v1/actions/{action_id}/audit",
    "GET /api/v1/evaluation",
    "GET /api/v1/evidence/{evidence_id}",
    "GET /api/v1/incidents",
    "GET /api/v1/incidents/{incident_id}",
    "GET /api/v1/incidents/{incident_id}/events",
    "GET /api/v1/integrations",
    "GET /api/v1/traces/{trace_id}",
    "GET /api/v1/transactions",
    "GET /api/v1/transactions/{transaction_id}",
    "POST /api/v1/actions/dry-run",
    "POST /api/v1/actions/{action_id}/approve",
    "POST /api/v1/actions/{action_id}/block",
    "POST /api/v1/actions/{action_id}/execute",
    "POST /api/v1/actions/{action_id}/verify",
    "POST /api/v1/alerts",
    "POST /api/v1/alerts/webhook",
    "POST /api/v1/incidents/{incident_id}/challenge",
    "POST /api/v1/incidents/{incident_id}/investigate",
    "POST /api/v1/incidents/{incident_id}/review",
    "POST /api/v1/integrations/test",
    "POST /api/v1/session",
    "GET /api/v1/session",
    "DELETE /api/v1/session",
    "POST /api/v1/transactions/events",
    "GET /api/v1/services",
    "GET /api/v1/orders",
    "GET /api/v1/orders/health",
    "POST /api/v1/orders/{order}/investigate",
    "POST /api/v1/orders/{order}/actions/{action}/verify",
    "GET /health",
    "GET /ready",
    "GET /api/config",
    "GET /api/me",
    "GET /api/health/{service}",
    "POST /api/alerts",
    "POST /api/alerts/alertmanager",
    "GET /api/incidents",
    "GET /api/incidents/{incident_id}",
    "GET /api/incidents/{incident_id}/audit",
    "GET /api/autopilot",
    "POST /api/autopilot/stop",
    "POST /api/autopilot/resume/review",
    "GET /api/incidents/{incident_id}/links",
    "POST /api/incidents/{incident_id}/links/{other_id}/review",
    "POST /api/incidents/{incident_id}/investigate",
    "GET /api/incidents/{incident_id}/stream",
    "POST /api/incidents/{incident_id}/review",
    "POST /api/incidents/{incident_id}/impact",
    "POST /api/incidents/{incident_id}/ask",
    "POST /api/incidents/{incident_id}/fixes/compare",
    "POST /api/incidents/{incident_id}/fixes/choose",
    "POST /api/incidents/{incident_id}/actions/{action_id}/simulate",
    "POST /api/incidents/{incident_id}/actions/{action_id}/dry-run",
    "POST /api/incidents/{incident_id}/actions/{action_id}/approve",
    "POST /api/incidents/{incident_id}/actions/{action_id}/block",
    "POST /api/incidents/{incident_id}/actions/{action_id}/recovery",
    "GET /api/incidents/{incident_id}/transactions",
    "GET /api/transactions",
    "GET /api/transactions/incomplete",
    "GET /api/transactions/{transaction_id}",
    "POST /api/transactions/{transaction_id}/settle",
    "GET /api/exhibits/{exhibit_id}",
    "GET /api/eval/latest",
    "GET /api/v1/recovery",
    "GET /api/v1/recovery/{incident_id}",
    "GET /api/v1/recovery/audit",
}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "")
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    return create_app(store=CaseStore(str(tmp_path / "api.db")))


@pytest.fixture
def http(app):
    return TestClient(app, headers={"Authorization": "Bearer alice-token-0123456789"})


def operations(app):
    return {f"{method.upper()} {path}" for path, ops in app.openapi()["paths"].items() for method in ops}


def test_contract(app, monkeypatch, tmp_path):
    assert operations(app) == CONTRACT
    monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "http://127.0.0.1:9")
    simulated = create_app(store=CaseStore(str(tmp_path / "sim.db")))
    lab = operations(simulated) - CONTRACT
    assert len(lab) == 4 and all("/api/lab" in op for op in lab)


def test_apps_do_not_share_cases(app, tmp_path):
    other = create_app(store=CaseStore(str(tmp_path / "other.db")))
    app.state.cases.create_incident(AlertIn(alert_name="A", service="frontend"))
    assert len(TestClient(app, headers={"Authorization": "Bearer alice-token-0123456789"}).get("/api/incidents").json()) == 1
    assert TestClient(other, headers={"Authorization": "Bearer alice-token-0123456789"}).get("/api/incidents").json() == []


def test_list_filters_and_pages(app, http):
    cases = app.state.cases
    ids = [
        cases.create_incident(AlertIn(alert_name="A", service=service, severity=severity)).id
        for service, severity in [("frontend", "critical"), ("cartservice", "warning"), ("frontend", "warning")]
    ]
    newest_first = ids[::-1]

    everything = http.get("/api/incidents")
    assert [i["id"] for i in everything.json()] == newest_first
    assert everything.headers["x-total-count"] == "3"

    page = http.get("/api/incidents", params={"limit": 1, "offset": 1})
    assert [i["id"] for i in page.json()] == newest_first[1:2]
    assert page.headers["x-total-count"] == "3"

    both = http.get("/api/incidents", params={"service": "frontend", "severity": "warning"})
    assert [i["id"] for i in both.json()] == [ids[2]] and both.headers["x-total-count"] == "1"

    cases.start_investigation(ids[0])
    assert [i["id"] for i in http.get("/api/incidents", params={"status": "investigating"}).json()] == [ids[0]]
    assert http.get("/api/incidents", params={"offset": 9}).json() == []


@pytest.mark.parametrize("bad", [{"status": "done"}, {"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_list_rejects_bad_queries(http, bad):
    assert http.get("/api/incidents", params=bad).status_code == 422


def test_errors_share_one_shape(http):
    missing = "INC-MISSING"
    for path in (f"/api/incidents/{missing}", f"/api/incidents/{missing}/audit", f"/api/incidents/{missing}/stream", "/api/exhibits/MET-404"):
        res = http.get(path)
        assert res.status_code == 404 and isinstance(res.json()["detail"], str), path
    assert http.post(f"/api/incidents/{missing}/ask", json={"question": "Why?"}).status_code == 404
    bad = http.get("/api/health/Not-A-Service")
    assert bad.status_code == 422 and bad.json() == {"detail": "Invalid service"}


def test_ready_needs_the_database_but_health_does_not(app, http):
    assert http.get("/ready").json() == {"status": "ready"}
    with app.state.store.engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE incidents")
    res = http.get("/ready")
    assert res.status_code == 503 and "case database" in res.json()["detail"]
    assert http.get("/health").status_code == 200


def test_provider_selection_is_request_scoped(app, http, monkeypatch):
    monkeypatch.setenv("EXHIBIT_AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "private-gemini")
    monkeypatch.setenv("OPENAI_API_KEY", "private-openai")
    config = http.get("/api/config").json()
    assert config["ai_provider"] == "gemini"
    assert set(config["ai_providers"]) == {"gemini", "openai"}
    assert "private-" not in str(config)

    case = app.state.cases.create_incident(AlertIn(alert_name="A", service="frontend"))
    url = f"/api/incidents/{case.id}"
    calls = []
    def investigate(incident_id, provider=None):
        calls.append((incident_id, provider))

    monkeypatch.setattr(app.state.orchestrator, "investigate", investigate)
    assert http.post(url + "/investigate?provider=unknown").status_code == 422
    monkeypatch.delenv("OPENAI_API_KEY")
    assert http.post(url + "/investigate?provider=openai").status_code == 503
    assert app.state.cases.get(case.id).status == "new"
    monkeypatch.setenv("OPENAI_API_KEY", "private-openai")
    assert http.post(url + "/investigate?provider=openai").status_code == 200
    assert calls == [(case.id, "openai")]
    assert http.get("/api/config").json()["ai_provider"] == "gemini"


def test_copilot_without_a_key_is_unavailable(app, http, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    case = app.state.cases.create_incident(AlertIn(alert_name="A", service="frontend"))
    res = http.post(f"/api/incidents/{case.id}/ask", json={"question": "Why?"})
    assert res.status_code == 503 and res.json()["detail"]


def test_services_can_be_replaced(tmp_path, monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    store = CaseStore(str(tmp_path / "fake.db"))
    investigated = []

    class FakeOrchestrator:
        def investigate(self, incident_id):
            investigated.append(incident_id)

    class FakeCopilot:
        def ask(self, incident_id, question):
            return AskOut(answer=f"{incident_id}: {question}")

    app = create_app(store=store, orchestrator=FakeOrchestrator(), copilot=FakeCopilot())
    http = TestClient(app, headers={"Authorization": "Bearer alice-token-0123456789"})
    case = app.state.cases.create_incident(AlertIn(alert_name="A", service="frontend")).id
    assert http.post(f"/api/incidents/{case}/investigate").json()["status"] == "investigating"
    assert investigated == [case]
    assert http.post(f"/api/incidents/{case}/ask", json={"question": "Why?"}).json()["answer"] == f"{case}: Why?"


def test_offline_demo_starts_and_never_reports_a_model(tmp_path):
    """demo/offline.py used to edit the route list, which newer FastAPI versions reject at import."""
    sim = "http://127.0.0.1:19900"
    env = dict(
        os.environ,
        PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT / "backend"), str(ROOT / "demo")]),
        PYTHONIOENCODING="utf-8",
        PYTHON_DOTENV_DISABLED="1",
        GEMINI_API_KEY="",
        EXHIBIT_SIMULATOR_URL=sim,
        LOKI_URL=sim,
        PROMETHEUS_URL=sim,
        JAEGER_URL=sim,
        EXHIBIT_DB_PATH=str(tmp_path / "demo.db"),
    )
    code = (
        "from fastapi.testclient import TestClient; import offline; from app.schemas import AlertIn; "
        "http = TestClient(offline.app); config = http.get('/api/config').json(); "
        "assert config['offline_demo'] is True and config['data_source'] == 'simulated', config; "
        "assert not any('gemini' in m for m in config['models']), config; "
        "case = offline.app.state.cases.create_incident(AlertIn(alert_name='A', service='frontend')).id; "
        "answer = http.post(f'/api/incidents/{case}/ask', json={'question': 'Why?'}).json()['answer']; "
        "assert answer.startswith('Run a simulated investigation'), answer"
    )
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
