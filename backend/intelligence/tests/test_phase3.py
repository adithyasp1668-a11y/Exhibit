import asyncio
import json

import pytest

from evaluation.phase3 import TARGETS, check, prepare, trial
from intelligence import engine
from intelligence.dna import analyze
from intelligence.models import Hypothesis, Proposal


@pytest.mark.parametrize("name", TARGETS)
def test_capture(tmp_path, name):
    data, state = prepare(tmp_path / "local", "gemini-test", name)
    rows = check(data)
    payload = engine.context(rows, data["alerts"], data["limits"])
    assert json.dumps(name) not in payload and "Weight-Grams" not in payload
    if name == "ambiguous":
        assert all(r.query == "request_failed" for r in rows)
        assert "http_status" not in payload
    if name.startswith("slow"):
        assert state["confirmations"] == 1
    hs = [
        Hypothesis(
            hypothesis_id=i,
            service="paymentservice",
            fault_type=t,
            rationale="",
            supporting_ids=[],
            contradicting_ids=[],
            uncertainty="",
        )
        for i, t in [("a", "latency"), ("b", "unavailable")]
    ]
    lead, critical, _, _ = analyze(hs, rows, data["limits"])
    if name == "slow-payment":
        assert lead == "a" and len(critical) == 1
    if name == "ambiguous":
        assert not lead


@pytest.mark.parametrize("mode", ["ai", "compare"])
def test_run(tmp_path, mode, monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "offline")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    calls = []

    async def provider(model, payload, usage):
        calls.append(payload)
        r = next(
            i
            for i in json.loads(payload)["observations"]
            if i["query"] == "journal_ready"
        )
        return Proposal(
            unknown=False,
            candidates=[
                dict(
                    service=r["service"],
                    fault_type="unavailable",
                    citations=[r["evidence_id"]],
                )
            ],
            checks=[],
        )

    monkeypatch.setattr(engine, "gemini", provider)
    folder = tmp_path / "local"
    assert asyncio.run(trial(folder, "gemini-test", "payment-down", mode))
    assert len(calls) == (2 if mode == "compare" else 1) and len(set(calls)) == 1
    assert (folder / "review.html").exists()
