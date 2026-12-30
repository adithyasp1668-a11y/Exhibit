import asyncio
import json

import pytest

from evaluation import phase7c as c
from evaluation.phase7b import advance
from intelligence.tests.test_phase7b import batch as batch


def test_incomplete(batch):
    with pytest.raises(ValueError, match="Finish"):
        c.main("audit", batch[0])


def test_resume_and_compare(batch, monkeypatch):
    root, calls = batch
    asyncio.run(advance(root, 7))
    seen = []

    def worker(image, req):
        assert set(req) == {"model", "key", "payload"} and req["payload"] in calls
        seen.append(req["payload"])
        if len(seen) == 1:
            return {"error": "timeout"}
        return {
            "steps": 1,
            "text": json.dumps(dict(unknown=True, candidates=[], checks=[])),
        }

    monkeypatch.setattr(c, "probe", lambda: "image")
    monkeypatch.setattr(c, "invoke", worker)
    c.main("audit", root)
    assert not seen
    c.main("run", root, 7)
    assert len(seen) == 1
    with pytest.raises(ValueError, match="Complete"):
        c.main("score", root)
    c.main("run", root, 7)
    c.main("run", root)
    assert len(seen) == 7
    trials = c.load(c.main("score", root))["trials"]
    assert len(trials) == 7 and sum(t["status"] == "timeout" for t in trials) == 1
    assert not any(t["passed"] for t in trials if t["top1"] is not None)


@pytest.mark.parametrize(
    "text", ["{}", "not JSON", '{"unknown":false,"checks":[],"candidates":[]}']
)
def test_invalid(batch, text):
    data = next(iter(c.inputs(batch[0])[1].values()))[1]
    assert c.parse(dict(text=text, steps=1), data)["status"] == "invalid_output"


def test_citation_binding(batch):
    data = next(iter(c.inputs(batch[0])[1].values()))[1]
    evidence = next(e for e in c.check(data) if e.status == "ok")
    candidate = dict(
        service=evidence.service, fault_type="latency", citations=[evidence.evidence_id]
    )

    def attempt():
        body = dict(unknown=False, checks=[], candidates=[candidate])
        return c.parse(dict(steps=1, text=json.dumps(body)), data)["status"]

    assert attempt() == "ok"
    candidate["service"] = "unrelated"
    assert attempt() == "invalid_output"
