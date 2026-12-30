import asyncio
import json

import pytest

from evaluation.phase7b import advance, inputs, load, prepare_batch, results
from intelligence import engine, quota
from intelligence.models import Proposal


@pytest.fixture
def batch(tmp_path, monkeypatch):
    root = tmp_path / "batch"
    calls = []

    async def provider(model, payload, usage):
        calls.append(payload)
        return Proposal(unknown=True, candidates=[], checks=[])

    monkeypatch.setenv("GOOGLE_API_KEY", "test-only")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setattr(engine, "gemini", provider)
    prepare_batch(root, "gemini-test")
    return root, calls


def test_resume(batch):
    root, calls = batch
    asyncio.run(advance(root, 1))
    assert len(calls) == 2
    with pytest.raises(ValueError):
        results(root)
    asyncio.run(advance(root, 7))
    asyncio.run(advance(root, 1))
    assert len(calls) == 14 and calls[::2] == calls[1::2]
    data = load(results(root) / "metrics.json")
    assert all(
        x["faults"] == 5 and x["checks"] == 2 and x["attempts"] == 7
        for x in data["summary"].values()
    )
    assert len(list((root / "packets").glob("*.json"))) == 7
    assert all(
        "scenario" not in p and "transaction_id" not in p and "reference" not in p
        for p in calls
    )
    next(root.rglob("predictions.jsonl")).write_text("changed")
    with pytest.raises(ValueError):
        results(root)


def test_budget(batch):
    root, calls = batch
    quota.configure(1, 10)
    asyncio.run(advance(root, 1))
    assert not calls


def test_changed_snapshot(batch):
    root, calls = batch
    next(root.rglob("input.json")).write_text("{}")
    with pytest.raises(ValueError):
        inputs(root)
    assert not calls


def test_failed_attempt(batch, monkeypatch):
    root, _ = batch

    async def failed(*args):
        raise RuntimeError("private")

    monkeypatch.setattr(engine, "gemini", failed)
    asyncio.run(advance(root, 7))
    paths = list(root.rglob("predictions.jsonl"))
    assert len(paths) == 1
    assert all(
        json.loads(s)["finding"]["model_status"] == "unavailable"
        for s in paths[0].read_text().splitlines()
    )


def test_external_review(batch):
    from evaluation.holmes_review import review

    root, calls = batch
    asyncio.run(advance(root, 7))
    plan, items = inputs(root)
    raw = dict(
        version="test",
        model="test",
        access="offline",
        budget="test",
        differences="fixture",
        responses={
            key: dict(packet_digest=spec["packet"], status="error")
            for key, spec in plan["inputs"].items()
        },
    )
    path = root / "answers.json"
    path.write_text(json.dumps(raw))
    assert not any(r["passed"] for r in load(review(root, path))["trials"])
    assert len(calls) == 14
    raw["responses"].popitem()
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        review(root, path)
