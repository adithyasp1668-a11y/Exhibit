import asyncio
import json
from collections import Counter

import pytest

from evaluation.phase7b import advance, load
from evaluation.phase9 import audit
from evaluation.phase10 import build
from intelligence import engine
from intelligence.models import Proposal
from intelligence.tests.test_phase7b import batch as batch


def test_review10(batch, monkeypatch):
    root, _ = batch

    async def provider(model, payload, usage):
        for r in json.loads(payload)["observations"]:
            if r["query"] == "rejected_before_dispatch":
                return Proposal(
                    unknown=False,
                    checks=[],
                    candidates=[
                        dict(
                            service=r["service"],
                            fault_type="operation_rejected",
                            citations=[r["evidence_id"]],
                        )
                    ],
                )
        return Proposal(unknown=True, candidates=[], checks=[])

    monkeypatch.setattr(engine, "gemini", provider)
    asyncio.run(advance(root, 7))
    report = audit(root)
    out = build(root, report)
    records = load(out / "review.json")["records"]
    assert Counter(r["state"] for r in records) == dict(
        incomplete=1, confirmed=3, manual_review=1, no_receipt_observed=2
    )
    assert [r["state"] for r in records if r["review"] == "shipment_review"] == [
        "incomplete"
    ]
    assert all(
        not r["execution_authorized"]
        and not r["repeat_payment_allowed"]
        and r["human_approval_required_for_changes"]
        for r in records
    )
    assert all(
        "transaction_id" not in r for r in records if r["state"] == "manual_review"
    )
    assert (out / "index.html").exists()


def test_integrity10(batch):
    root, _ = batch
    asyncio.run(advance(root, 7))
    report = audit(root)
    records = load(build(root, report) / "review.json")["records"]
    assert not any("prerequisites" in r for r in records)
    with next(root.rglob("journal.jsonl")).open("a") as f:
        f.write(" ")
    with pytest.raises(ValueError):
        build(root, report)
