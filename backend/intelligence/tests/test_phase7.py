import asyncio
import json

import pytest

from evaluation.phase3 import trial
from evaluation.phase7 import build, load, summarize
from evaluation.recheck import replay as recheck
from evaluation.retry_case import replay
from evaluation.suite import suite
from intelligence import engine
from intelligence.models import Proposal


@pytest.fixture
def local(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GOOGLE_API_KEY", "offline")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")

    async def provider(model, payload, usage):
        rows = json.loads(payload)["observations"]
        candidates = [
            dict(
                service=r["service"],
                fault_type="operation_rejected",
                citations=[r["evidence_id"]],
            )
            for r in rows
            if r["query"] == "rejected_before_dispatch"
        ]
        return Proposal(candidates=candidates, unknown=not candidates, checks=[])

    monkeypatch.setattr(engine, "gemini", provider)
    root = tmp_path / "runs"
    asyncio.run(suite(root / "comparison", "gemini-test"))
    manifest = {
        "comparison/" + name: [name, d]
        for name, d in load(root / "comparison/digests.json").items()
    }
    return root, manifest


def test_history(local):
    root, manifest = local
    asyncio.run(recheck(root / "comparison", "rejection", True))
    for name in [
        "payment-down",
        "slow-shipping",
        "slow-payment",
        "bad-route",
        "ambiguous",
    ]:
        asyncio.run(trial(root / name, "gemini-test", name, "ai"))
        manifest[name] = [name, None]
    asyncio.run(replay(root / "slow-payment", "slow-payment", True))
    result = load(build(root, manifest) / "metrics.json")
    assert not result["issues"] and len(result["attempts"]) == 13
    assert result["summary"]["Original / exibit"]["faults"] == 4
    assert result["summary"]["Replay / exibit"]["attempts"] == 2
    assert result["summary"]["Comparison / baseline"]["checks"] == 3
    assert result["summary"]["Comparison / exibit"]["faults"] == 1


def test_digest(local):
    root, m = local
    m["comparison/healthy"][1] = "0" * 64
    result = load(build(root, m) / "metrics.json")
    assert result["issues"] and not result["summary"]


def test_missing(local):
    root, m = local
    m["missing-trial"] = ["healthy", None]
    assert not load(build(root, m) / "metrics.json")["summary"]


def test_error_kept(local):
    root, m = local
    rows = load(build(root, m) / "metrics.json")["attempts"]
    x = next(x for x in rows if x["case"] == "rejection")
    stats = summarize(
        [x, dict(x, passed=False, top1=False, top3=False, status="unavailable")]
    )
    assert stats["faults"] == 2 and stats["top1"] == stats["errors"] == 1
