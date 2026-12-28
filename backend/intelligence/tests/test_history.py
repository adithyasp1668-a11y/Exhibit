from dataclasses import replace
from intelligence.history import matches, signature
from intelligence.tests.test_module import job, row, uid


def test_similarity():
    r = row()
    now = signature(job.model_copy(update=dict(evidence_ids=[r.evidence_id])), [r], {})
    assert now.patterns == {"shippingservice/operation_rejected"}
    now = replace(
        now, dependencies=frozenset(["a -> b"]), errors=frozenset(["b/request_failed"])
    )
    old = replace(now, incident=uid(), last="2000", first="2000", traces=frozenset())
    reverse = replace(old, incident=uid(), dependencies=frozenset(["b -> a"]))
    result = matches(
        now,
        [
            old,
            old,
            reverse,
            replace(old, incident=uid(), patterns=frozenset(), errors=frozenset()),
        ],
    )
    assert [r["similarity"] for r in result] == [1, 0.8]
    assert not matches(
        now,
        [
            replace(old, incident=now.incident),
            replace(old, last=now.first),
            replace(old, traces=now.traces),
        ],
    )
    assert not matches(None, [old])
