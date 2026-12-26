import asyncio

import pytest

from evaluation.phase7b import advance, digest, inputs, load
from evaluation.phase8 import audit
from evaluation.suite import check
from intelligence.models import InvestigationInput
from intelligence.reliability import investigate_frozen, screen
from intelligence.tests.test_phase7b import batch as batch


def cases(root):
    for _, data in inputs(root)[1].values():
        yield (
            InvestigationInput.model_validate(data["job"]),
            check(data),
            data["limits"],
        )


def test_audit8(batch):
    root, calls = batch
    asyncio.run(advance(root, 7))
    before = {p: digest(p) for p in root.rglob("*") if p.is_file()}
    records = load(audit(root))["records"]
    assert sorted(r["reason"] for r in records) == ["eligible"] * 5 + [
        "no_direct_fault",
        "symptoms_only",
    ]
    assert len(calls) == 14 and all(digest(p) == v for p, v in before.items())


def test_skip8(batch):
    events = []

    async def emit(e):
        events.append(e)

    for job, rows, limits in cases(batch[0]):
        if screen(job, rows, limits)["reason"] != "eligible":
            answer = asyncio.run(investigate_frozen(job, rows, emit, limits=limits))
            assert answer["model_status"] == "skipped" and answer["finding"] is None
    assert len(events) == 2 and not batch[1]


def test_scope8(batch):
    job, rows, limits = next(cases(batch[0]))
    with pytest.raises(ValueError):
        screen(job, rows[:-1], limits)


def test_conflict8(batch):
    from uuid import uuid4

    for job, rows, limits in cases(batch[0]):
        for row in rows:
            if row.query == "journal_ready" and row.value == 0:
                other = row.model_copy(update=dict(evidence_id=str(uuid4()), value=1))
                job = job.model_copy(
                    update=dict(evidence_ids=[*job.evidence_ids, other.evidence_id])
                )
                assert (
                    screen(job, rows + [other], limits)["reason"]
                    == "conflicting_evidence"
                )
                return
    pytest.fail("Missing readiness case")
