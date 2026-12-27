import asyncio

import pytest

from evaluation.phase7b import advance, load
from evaluation.phase13 import audit
from intelligence import engine
from intelligence.handoff import investigate, translate
from intelligence.models import Proposal
from intelligence.tests.test_module import job, row, uid
from intelligence.tests.test_phase7b import batch as batch


def test_audit13(batch):
    root, calls = batch
    asyncio.run(advance(root, 7))
    out = asyncio.run(audit(root))
    assert load(out / "audit.json")["counts"] == {"inconclusive": 7}
    assert len(calls) == 14 and len(list(out.glob("*.schema.json"))) == 4


@pytest.mark.parametrize("mode", ["supported", "unknown", "invalid", "disabled"])
def test_callback13(mode, monkeypatch):
    r = row()
    j = job.model_copy(
        update=dict(
            evidence_ids=[r.evidence_id], max_calls=0 if mode == "disabled" else 1
        )
    )
    monkeypatch.setenv("GOOGLE_API_KEY", "test")
    monkeypatch.setenv("GEMINI_MODEL", j.model_id)

    async def provider(*args):
        if mode == "invalid":
            raise ValueError()
        if mode == "disabled":
            pytest.fail("unexpected model call")
        if mode == "unknown":
            return Proposal(unknown=True, checks=[], candidates=[])
        return Proposal(
            unknown=False,
            checks=[],
            candidates=[
                dict(
                    service=r.service,
                    fault_type="operation_rejected",
                    citations=[r.evidence_id],
                )
            ],
        )

    monkeypatch.setattr(engine, "gemini", provider)
    events = []

    async def emit(e):
        events.append(e)

    result = asyncio.run(investigate(j, [r], emit))
    assert result.outcome == {
        "supported": "provisional",
        "unknown": "inconclusive",
    }.get(mode, "unavailable")
    assert events[-1]["status"] == result.outcome
    assert "SECRET" not in result.model_dump_json() + str(events)
    if mode == "supported":
        raw = result.model_dump()
        raw.update(outcome="supported", critical_ids=[uid()])
        with pytest.raises(ValueError, match="Foreign"):
            translate(j, [r], raw)


def test_scope13():
    with pytest.raises(ValueError, match="snapshot"):
        asyncio.run(investigate(job, [row()], None))
