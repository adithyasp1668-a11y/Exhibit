import json
from eval.blind import cases, observe, rehearse


def test_blind_cases():
    fixtures = cases()
    assert len(fixtures) == 17
    for spec, truth, mode in fixtures:
        public = observe(spec, mode)
        assert not any(term in json.dumps(public) for term in ("ground_truth", "cause_type", "scenario_id", "decoys"))
        if truth:
            assert truth["service"] == spec["service"]
        if mode == "healthy":
            assert not public["rollouts"]
            assert all(row["restarts"] == 0 and row["error_pct"] < 1 for row in public["metrics"].values())
        elif mode == "conflicting":
            assert public["metrics"]["productcatalogservice"]["p95_ms_now"] < 50
            assert public["max_span_ms"]["productcatalogservice"] > 400
        elif mode == "missing-traces":
            assert public["max_span_ms"] is None
        elif mode == "misleading":
            assert public["rollouts"][0][0] != truth["service"]
        elif mode == "held-out":
            assert public["metrics"]["shippingservice"]["p95_ms_now"] > 1000


def test_reveal_follows_guess():
    output = []
    def answer(prompt):
        assert output[-1].startswith("{")
        return "unsure"
    rehearse(15, answer, output.append)
    assert len(output) == 34 and all(line.startswith("Reveal") for line in output[1::2])
    output.clear()
    rehearse(15, lambda _: "quit", output.append)
    assert len(output) == 1 and "Reveal" not in output[0]
