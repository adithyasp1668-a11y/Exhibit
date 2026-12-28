import asyncio
import json

import pytest

from evaluation.suite import capture, load, suite
from intelligence import engine
from intelligence.models import Proposal


@pytest.mark.parametrize("failure", [False, True])
def test_suite(monkeypatch, tmp_path, failure):
    model = "gemini-test"
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only")
    monkeypatch.setenv("GEMINI_MODEL", model)
    calls = []

    async def test_provider(model, payload, usage):
        calls.append(payload)
        if failure:
            raise RuntimeError("offline")
        candidates = [
            dict(
                service=r["service"],
                fault_type="operation_rejected",
                citations=[r["evidence_id"]],
            )
            for r in json.loads(payload)["observations"]
            if r["query"] == "rejected_before_dispatch"
        ]
        return Proposal(candidates=candidates, unknown=not candidates, checks=[])

    monkeypatch.setattr(engine, "gemini", test_provider)
    root = tmp_path / "comparison"
    prior = tmp_path / "prior"
    capture(prior, model, 1000)
    results = asyncio.run(suite(root, model, prior))
    assert len(results) == len(calls) == 6
    assert calls[::2] == calls[1::2]
    assert all(r["passed"] != failure for r in results)
    assert "shippingservice" not in calls[-1]
    assert (
        load(root / "missing/input.json")["job"]["incident_id"]
        == load(root / "rejection/input.json")["job"]["incident_id"]
    )
    assert (root / "index.html").exists()
