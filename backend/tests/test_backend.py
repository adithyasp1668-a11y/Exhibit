from __future__ import annotations

import os
import tempfile
from fastapi.testclient import TestClient

from app.action_gate import _validate_command, block_action
from app.proof_linker import link_proofs
from app.schemas import GeminiCauseOut, GeminiClaimOut, GeminiDiagnosisOut, ProposedAction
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


def test_action_gate_allowlist_and_block():
    tokens = _validate_command("kubectl rollout undo deployment/paymentservice -n default")
    assert tokens[:3] == ["kubectl", "rollout", "undo"]

    try:
        _validate_command("rm -rf /")
        assert False, "Should have rejected rm"
    except ValueError:
        pass

    try:
        _validate_command("kubectl rollout undo deployment/x; cat /etc/passwd")
        assert False, "Should have rejected shell metacharacter"
    except ValueError:
        pass

    act = ProposedAction(id="ACT-1", description="Undo", command="kubectl rollout undo deployment/x", status="pending")
    blocked = block_action(act, "Not safe")
    assert blocked.status == "blocked"
    assert blocked.block_reason == "Not safe"


def test_fastapi_alert_and_review_flow():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["EXHIBIT_DB_PATH"] = os.path.join(tmp, "test.db")
        # Import main after setting EXHIBIT_DB_PATH
        import importlib
        import app.main as main_mod
        importlib.reload(main_mod)

        client = TestClient(main_mod.app)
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

        rev = client.post(
            f"/api/incidents/{inc_id}/review",
            json={"decision": "accept", "reason": "Confirmed"},
        )
        assert rev.status_code == 200
        assert rev.json()["status"] == "confirmed"

        eval_res = client.get("/api/eval/latest")
        assert eval_res.status_code == 200
