import asyncio
from collections import Counter

import pytest

from evaluation.phase7b import advance, check, inputs, load
from evaluation.phase9 import audit, project
from intelligence.models import InvestigationInput
from intelligence.tests.test_phase7b import batch as batch
from intelligence.trace_paths import trace_paths


def test_review9(batch):
    root, calls = batch
    asyncio.run(advance(root, 7))
    out = audit(root)
    rows = load(out / "paths.json")["records"]
    assert len(calls) == 14 and (out / "index.html").exists()
    assert Counter(p["kind"] for r in rows for p in r["paths"]) == dict(
        failed_chain=2, latency_context=2, local_failure=1
    )
    assert {r["reason"] for r in rows if not r["paths"]} == {
        "symptoms_only",
        "no_direct_fault",
    }
    for r in rows:
        for p in r["paths"]:
            assert p["support"] in p["evidence_ids"][0]
            assert p["services"][-1] == "checkoutservice"


@pytest.mark.parametrize("case", ["cycle", "missing", "foreign"])
def test_bad_links9(batch, case):
    folder, data = next(iter(inputs(batch[0])[1].values()))
    rows = check(data)
    parents = project(folder / "journal.jsonl", rows)
    k = next(iter(parents))
    if case == "cycle":
        parents[k] = k[1]
    if case == "missing":
        parents.pop(k)
    if case == "foreign":
        parents[k] = "f" * 16
    with pytest.raises(ValueError):
        trace_paths(
            InvestigationInput.model_validate(data["job"]),
            rows,
            data["limits"],
            parents,
        )
