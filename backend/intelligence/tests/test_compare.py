import asyncio
import json
import pytest
from evaluation import phase7c
from evaluation.compare import compare, summarize
from evaluation.history import review
from evaluation.phase7b import advance, load
from intelligence.tests.test_phase7b import batch as batch


def test_three_methods(batch, monkeypatch):
    root, calls = batch
    asyncio.run(advance(root, 7))
    with pytest.raises(ValueError, match="Complete"):
        compare(root)
    assert len(load(review(root))["records"]) == 7
    monkeypatch.setattr(phase7c, "probe", lambda: "test")

    def worker(image, request):
        assert request["payload"] in calls
        return dict(
            text=json.dumps(dict(unknown=True, candidates=[], checks=[])),
            steps=1,
            input_tokens=15,
            output_tokens=3,
        )

    monkeypatch.setattr(phase7c, "invoke", worker)
    phase7c.main("run", root, 7)
    report = compare(root)
    assert len(calls) == 14
    assert all(
        s["checks"] == 2
        and s["fault_abstentions"] == 5
        and s["incorrect_diagnoses"] == 0
        for s in report["summary"].values()
    )
    assert report["summary"]["holmes"]["known_tokens"] == 126
    assert report["summary"]["baseline"]["known_tokens"] is None
    path = next((root / "holmes7c").glob("*.json"))
    path.write_text(json.dumps(load(path) | dict(packet_digest="changed")))
    with pytest.raises(ValueError, match="Changed"):
        compare(root)


def test_unknown_usage():
    r = dict(
        expected="Abstain",
        decision="wrong",
        incorrect=True,
        passed=False,
        status="ok",
        supported=False,
        wall_ms=7,
        input_tokens=None,
        output_tokens=None,
        calls=None,
    )
    s = summarize([r])
    assert (
        s["incorrect_diagnoses"] == 1
        and s["unknown_usage"] == 1
        and s["known_tokens"] is None
    )
