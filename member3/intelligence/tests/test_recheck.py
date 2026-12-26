import asyncio
import json

import pytest

from evaluation.recheck import read, replay
from evaluation.suite import capture, check, suite
from intelligence import engine
from intelligence.models import Proposal


def test_safe_projection(tmp_path):
    data = capture(tmp_path / "case", "gemini-test", 6000)
    rows = check(data)
    payload = engine.context(rows, [], {})
    obs = json.loads(payload)["observations"]
    assert [r["operation"] for r in obs] == [
        "GetQuote",
        "Charge",
        "ShipOrder",
        "PlaceOrder",
    ]
    assert obs[2]["http_status"] == 422 and rows[0].trace_id not in payload
    assert len({r["request_group"] for r in obs}) == 1
    unsafe = rows[2].model_copy(update={"excerpt": "ShipOrder HTTP 422 SECRET"})
    assert "SECRET" not in engine.context([unsafe], [], {})


def test_http_alone(tmp_path, monkeypatch):
    data = capture(tmp_path / "case", "gemini-test", 6000)
    rows = check(data)
    rows[2] = rows[2].model_copy(update={"query": "request_failed"})

    async def suggest(*args):
        return Proposal(
            unknown=False,
            checks=[],
            candidates=[
                dict(
                    service="shippingservice",
                    fault_type="operation_rejected",
                    citations=[rows[2].evidence_id],
                )
            ],
        )

    async def progress(event):
        pass

    monkeypatch.setattr(engine, "gemini", suggest)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("GOOGLE_API_KEY", "offline")
    f = asyncio.run(
        engine.investigate(
            engine.InvestigationInput.model_validate(data["job"]), rows, progress
        )
    )
    assert f.model_status == "ok" and not f.lead_id


def test_sealed_replay(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("GOOGLE_API_KEY", "offline")
    calls = []

    async def abstain(model, payload, usage):
        calls.append(payload)
        return Proposal(unknown=True, candidates=[], checks=[])

    monkeypatch.setattr(engine, "gemini", abstain)
    root = tmp_path / "original"
    asyncio.run(suite(root, "gemini-test"))
    before = {f: f.read_bytes() for f in root.rglob("*") if f.is_file()}
    asyncio.run(replay(root, "rejection", False))
    assert len(calls) == 6
    out = asyncio.run(replay(root, "rejection", True))
    assert not out["passed"] and len(calls) == 7 and calls[-1] == calls[2]
    assert all(f.read_bytes() == b for f, b in before.items())
    with pytest.raises(ValueError):
        read(root, "rejection", "wrong")
    (root / "rejection/input.json").write_text(
        (root / "healthy/input.json").read_text()
    )
    with pytest.raises(ValueError):
        read(root, "rejection")
