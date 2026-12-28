from types import SimpleNamespace
import pytest
from intelligence.models import Hypothesis
from intelligence.ranking import ranked_fields
from intelligence.tests.test_module import row


def rank(rows, *faults, lead=None):
    hs = [
        Hypothesis(
            hypothesis_id=str(i),
            service="shippingservice",
            fault_type=f,
            rationale="",
            uncertainty="",
            supporting_ids=[],
            contradicting_ids=[],
        )
        for i, f in enumerate(faults)
    ]
    return ranked_fields(
        SimpleNamespace(
            hypotheses=hs, lead_id=lead, missing_checks=[], next_check=None
        ),
        rows,
        {},
    )


def test_rank_conflict_and_threshold():
    r = row()
    out = rank([r, row()], "unavailable", "latency", "operation_rejected")
    a, b, c = out["hypotheses"]
    assert [h.hypothesis_id for h in (a, b, c)] == ["2", "1", "0"]
    assert len(a.supporting_ids) == 2 and "source count 1" in a.rationale
    assert r.evidence_id in c.contradicting_ids and "rejection_log=1" in c.rationale
    assert "shippingservice/latency_threshold" in out["missing_checks"]
    assert "SECRET" not in str(out)


def test_one_candidate_with_mixed_evidence():
    h = rank([row(), row(value=0)], "operation_rejected")["hypotheses"][0]
    assert h.supporting_ids and h.contradicting_ids and "conflicting" in h.uncertainty


def test_no_forced_lead():
    with pytest.raises(ValueError, match="Unresolved"):
        rank([row()], "operation_rejected", "latency", lead="0")
