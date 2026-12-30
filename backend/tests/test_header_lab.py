import json
from types import SimpleNamespace

import httpx
import pytest
from google import genai  # load SDK before substituting HTTP transport
from fastapi.testclient import TestClient
from simulator.app import app
from app import practice_fix as lab
from app.cases import CaseService, Forbidden, Conflict
from app.code_fix import CodeFixes
from app.orchestrator import InvestigationOrchestrator
from app.schemas import AlertIn, ReviewIn
from app.store import CaseStore
from app.tools import source


def test_recording_to_deployment(monkeypatch, tmp_path):
    for name in ("EXHIBIT_SIMULATOR_URL", "PROMETHEUS_URL", "LOKI_URL", "JAEGER_URL"):
        monkeypatch.setenv(name, "http://testserver")
    monkeypatch.setenv("EXHIBIT_AI_MODE", "compact")
    monkeypatch.setenv("EXHIBIT_SOURCE_REPOS", "")
    monkeypatch.setattr(httpx, "Client", lambda **kw: TestClient(app))
    monkeypatch.setattr(source, "_read", lambda *a, **kw: (lab.REVISION, {
        "backend/package.json": '{"dependencies":{"express":"1"}}',
        "backend/routes/orders.js": "return res.status(400).json({code:'IDEMPOTENCY_KEY_REQUIRED'});"}))

    class Model:
        total_tokens = peak_prompt_tokens = retries = 0
        calls, cost_usd, model_label = 1, 0., "test"

        def generate(self, prompt, config):
            return SimpleNamespace(text=json.dumps(dict(causes=[dict(rank=1, service=lab.SERVICE,
                cause_type="bad_config", confidence=.94, summary="Missing header", claims=[
                    dict(text="Checkout refused", exhibits=["TRACE-1", "LOG-1", "CODE-1"])])],
                proposed_action=dict(description="Send a stable key.", command=None))))

    store = CaseStore(str(tmp_path / "cases.sqlite"))
    try:
        cases = CaseService(store)
        engine = InvestigationOrchestrator(store, Model)
        engine.mapped_repos = lambda: ["arnavpaniya/CustomWorks"]
        case = cases.create_incident(AlertIn(service=lab.SERVICE, alert_name="Checkout HTTP 400"), submitted_by="first")
        item = engine.investigate(case.id)
        assert item.source_review and len(item.source_review.runtime) == 2, [(s.tool, s.summary[:300]) for s in item.tool_log]
        assert any("MET-1" in s.exhibits for s in item.tool_log)
        assert not item.inconclusive, item.unknowns
        code = CodeFixes(cases)
        with pytest.raises(Conflict):
            lab.run(code, case.id, "first", "preview")
        cases.record_review(case.id, ReviewIn(decision="accept", reason="Recorded checkout refused"), "first")
        fix = lab.run(code, case.id, "first", "preview")
        assert "per_checkout" in fix.diff
        with pytest.raises(Forbidden):
            lab.run(code, case.id, "first", "deploy", fix.id)
        assert lab.run(code, case.id, "second", "deploy", fix.id).status == "working"
        assert lab.run(code, case.id, "first", "check", fix.id).decided_by == "second"
        with pytest.raises(Conflict):
            lab.run(code, case.id, "second", "deploy", fix.id)
    finally:
        store.engine.dispose()
