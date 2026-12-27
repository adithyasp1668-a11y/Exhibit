from __future__ import annotations

import os
import tempfile
from fastapi.testclient import TestClient

from app.proof_linker import link_proofs
from app.schemas import GeminiCauseOut, GeminiClaimOut, GeminiDiagnosisOut
from app.tools.redact import redact_text


def test_redact_text():
    raw = "Authorization: Bearer secret12345 api_key=mysecretkey user@example.com"
    cleaned = redact_text(raw)
    assert "secret12345" not in cleaned
    assert "mysecretkey" not in cleaned
    assert "user@example.com" not in cleaned
    assert "[REDACTED_EMAIL]" in cleaned


def test_proof_linker_drops_fake_exhibits_and_caps_confidence():
    diag = GeminiDiagnosisOut(
        causes=[
            GeminiCauseOut(
                rank=1,
                service="productcatalogservice",
                cause_type="latency",
                summary="High latency",
                confidence=0.92,
                claims=[
                    GeminiClaimOut(text="Latency spiked", exhibits=["MET-1"]),
                    GeminiClaimOut(text="Fabricated claim", exhibits=["FAKE-99"]),
                ],
            )
        ],
        unknowns=[],
    )
    causes, unknowns = link_proofs(diag, {"MET-1"}, ["jaeger"])
    assert len(causes) == 1
    assert causes[0].confidence == 0.65
    assert causes[0].claims[0].status == "supported"
    assert causes[0].claims[0].exhibits == ["MET-1"]
    assert causes[0].claims[1].status == "hypothesis"
    assert causes[0].claims[1].exhibits == []
    assert any("jaeger" in u for u in unknowns)


def test_fastapi_alert_and_review_flow(monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["EXHIBIT_DB_PATH"] = os.path.join(tmp, "test.db")
        # Import main after setting EXHIBIT_DB_PATH
        import importlib
        import app.main as main_mod
        importlib.reload(main_mod)

        client = TestClient(main_mod.app, headers={"Authorization": "Bearer alice-token-0123456789"})
        assert client.get("/health").status_code == 200

        res = client.post(
            "/api/alerts",
            json={
                "alert_name": "FrontendHighLatency",
                "service": "frontend",
                "metric": "p95_ms",
                "threshold": "> 250ms",
            },
        )
        assert res.status_code == 200
        inc = res.json()
        inc_id = inc["id"]
        assert inc["status"] == "new"

        listed = client.get("/api/incidents").json()
        assert any(i["id"] == inc_id for i in listed)

        # Review needs a diagnosis and a signed-in reviewer (see test_cases.py).
        client.headers.pop("Authorization")
        rev = client.post(
            f"/api/incidents/{inc_id}/review",
            json={"decision": "accept", "reason": "Confirmed"},
        )
        assert rev.status_code in (401, 503)

        eval_res = client.get("/api/eval/latest", headers={"Authorization": "Bearer alice-token-0123456789"})
        assert eval_res.status_code == 200


def test_runbooks_adversarial_check_and_copilot(monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789")
    from app.proof_linker import run_adversarial_check
    from app.runbooks import match_runbook
    from app.schemas import Cause, Claim, Incident, ReviewIn, ToolLogEntry

    rb = match_runbook("FrontendHighLatency", "http_p95_ms")
    assert rb["id"] == "RB-LATENCY"
    assert match_runbook("OOMAlert", "memory_working_set")["id"] == "RB-OOM"

    warn = run_adversarial_check(
        causes=[
            Cause(
                rank=1,
                service="frontend",
                cause_type="latency",
                summary="Frontend slow",
                confidence=0.8,
                claims=[Claim(text="Slow", exhibits=["MET-1"], status="supported")],
            )
        ],
        tool_log=[ToolLogEntry(step=1, tool="get_metrics", args={"service": "productcatalogservice"}, summary="slow", exhibits=["MET-1"])],
        alert_service="frontend",
    )
    assert warn.status == "warning"

    ok = run_adversarial_check(
        causes=[
            Cause(
                rank=1,
                service="productcatalogservice",
                cause_type="latency",
                summary="Catalog slow",
                confidence=0.9,
                claims=[Claim(text="Slow", exhibits=["MET-1"], status="supported")],
            )
        ],
        tool_log=[],
        alert_service="frontend",
    )
    assert ok.status == "passed"

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["EXHIBIT_DB_PATH"] = os.path.join(tmp, "copilot.db")
        import importlib
        import app.main as main_mod
        importlib.reload(main_mod)

        inc = main_mod.store.create_incident(
            Incident(
                id="INC-ASK-1",
                alert_name="FrontendHighLatency",
                service="frontend",
                metric="p95",
                threshold="> 250ms",
                observed_value="840ms",
                firing_time="2026-12-13T00:00:00Z",
                status="confirmed",
                summary="Slow storefront",
                tool_log=[ToolLogEntry(step=1, tool="get_metrics", args={"service": "productcatalogservice"}, summary="840ms", exhibits=["MET-1"])],
                causes=[Cause(rank=1, service="productcatalogservice", cause_type="latency", summary="Catalog slow", confidence=0.9, claims=[Claim(text="840ms", exhibits=["MET-1"], status="supported")])],
            )
        )
        # Operational memory lookup finds confirmed incident
        sims = main_mod.store.find_similar_incidents("frontend", "p95", exclude_id="INC-OTHER")
        assert len(sims) == 1
        assert sims[0].id == inc.id

        class FakeResp:
            text = '{"answer": "Catalog slowed down.", "cited_exhibits": ["MET-1", "FAKE-9"]}'

        class FakeClient:
            def generate(self, *args, **kwargs):
                return FakeResp()

        monkeypatch.setattr("app.services.copilot.GeminiClient", lambda: FakeClient())
        client = TestClient(main_mod.app, headers={"Authorization": "Bearer alice-token-0123456789"})
        ask_res = client.post("/api/incidents/INC-ASK-1/ask", json={"question": "Why did it slow down?"})
        assert ask_res.status_code == 200
        body = ask_res.json()
        assert body["answer"] == "Catalog slowed down."
        assert body["cited_exhibits"] == ["MET-1"]

        # After a correction, the copilot is told the reviewer's cause, and what people typed is redacted.
        prompts = []
        monkeypatch.setattr(FakeClient, "generate", lambda self, prompt, *a: prompts.append(prompt) or FakeResp())
        main_mod.cases.record_review(
            "INC-ASK-1",
            ReviewIn(
                decision="correct", reason="Wrong service", corrected_cause={"service": "redis-cart", "cause_type": "oom", "summary": "Redis was evicted"}
            ),
            "alice",
        )
        client.post("/api/incidents/INC-ASK-1/ask", json={"question": "Is password=hunter2 to blame?"})
        assert "The actual cause was redis-cart (oom): Redis was evicted" in prompts[0]
        assert "hunter2" not in prompts[0]
