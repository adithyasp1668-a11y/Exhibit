"""Authorized test-only purchases in a temporary directory with no external systems."""

import asyncio

import pytest

from evaluation.solo import capture, inspect_lab, report, without_shipping
from intelligence import engine
from intelligence.models import Evidence, InvestigationInput, Proposal


@pytest.mark.parametrize("weight,missing", [(1000, False), (6000, False), (6000, True)])
def test_local_checkout(tmp_path, monkeypatch, weight, missing):
    folder = tmp_path / "test"
    model = "gemini-3.5-flash-lite"
    data = capture(folder, model, weight)
    if missing:
        data = without_shipping(data)
    state = inspect_lab(folder, data)
    assert state["receipts"] == 1
    assert state["shipments"] == (None if missing else int(weight == 1000))
    assert state["confirmations"] == int(weight == 1000)
    assert bool(state["failed_paths"]) == (weight == 6000 and not missing)
    if state["failed_paths"]:
        assert state["failed_paths"][0]["services"] == [
            "shippingservice",
            "checkoutservice",
        ]
    job = InvestigationInput.model_validate(data["job"])
    rows = [Evidence.model_validate(x) for x in data["rows"]]

    async def propose(model, payload, usage):
        assert "Weight-Grams" not in payload
        if missing:
            assert "shippingservice" not in payload
        row = next((r for r in rows if r.query == "rejected_before_dispatch"), rows[-1])
        return Proposal(
            candidates=[
                dict(
                    service=row.service,
                    fault_type="operation_rejected",
                    citations=[row.evidence_id],
                )
            ],
            unknown=False,
            checks=[],
        )

    monkeypatch.setattr(engine, "gemini", propose)
    monkeypatch.setenv("GOOGLE_API_KEY", "offline-test")
    monkeypatch.setenv("GEMINI_MODEL", model)

    async def progress(event):
        pass

    result = asyncio.run(engine.investigate(job, rows, progress))
    assert bool(result.lead_id) == (weight == 6000 and not missing)
    report(folder, rows, result, state)
    html = (folder / "review.html").read_text(encoding="utf8")
    assert result.outcome in html and "offline-test" not in html
    for i in result.critical_ids:
        assert f'href="#{i}"' in html and f'id="{i}"' in html
