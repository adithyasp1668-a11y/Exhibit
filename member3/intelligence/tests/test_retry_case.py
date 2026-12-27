import asyncio
import json

import httpx
import pytest

from evaluation.phase3 import prepare
from evaluation.retry_case import replay
from intelligence import engine
from intelligence.models import Proposal


@pytest.mark.parametrize("fail", [False, True])
def test_latency_replay(tmp_path, monkeypatch, fail):
    root = tmp_path / "original"
    prepare(root, "gemini-test", "slow-payment")
    before = {p: p.read_bytes() for p in root.iterdir()}
    calls = []
    monkeypatch.setenv("GOOGLE_API_KEY", "offline")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")

    class Busy(Exception):
        code = 503

    async def provider(model, payload, usage):
        calls.append(payload)
        if fail:
            raise Busy("PRIVATE")
        r = next(
            x
            for x in json.loads(payload)["observations"]
            if x["service"] == "paymentservice" and x["unit"] == "ms"
        )
        return Proposal(
            unknown=False,
            checks=[],
            candidates=[
                dict(
                    service=r["service"],
                    fault_type="latency",
                    citations=[r["evidence_id"]],
                )
            ],
        )

    monkeypatch.setattr(engine, "gemini", provider)
    assert asyncio.run(replay(root, "slow-payment", False))
    assert not calls
    assert asyncio.run(replay(root, "slow-payment", True)) != fail
    assert len(calls) == 1 and all(p.read_bytes() == b for p, b in before.items())
    content = next(tmp_path.glob("retry-*/finding.json")).read_text()
    assert "PRIVATE" not in content and ("HTTP 503" in content) == fail


def test_diagnostics():
    assert engine.diagnostic(httpx.ReadTimeout("secret")) == "Request timed out"
    assert (
        engine.diagnostic(httpx.ConnectError("secret")) == "Network transport failure"
    )
    assert "secret" not in engine.diagnostic(RuntimeError("secret"))
