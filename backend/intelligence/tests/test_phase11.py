import pytest

from evaluation.phase11 import digest, load, run
from intelligence.scenario_screen import evaluate


def test_local11(tmp_path):
    out = tmp_path / "exercise"
    rows = {r["case"]: r for r in run(out)}
    assert len(rows) == 12 and all(r["status"] == "PASS" for r in rows.values())
    assert load(out / "results.json")["prediction_digest"] == digest(
        out / "predictions.json"
    )
    for k in ["F09", "F10"]:
        r = rows[k]
        obs = lambda key: load(out / (rows[key]["run"] + ".json"))["rows"]
        assert obs(k) == [x for x in obs(r["base"]) if x["source"] != r["removed"]]
        assert len(obs(k)) < len(obs(r["base"]))
    assert rows["F12"]["decision"] == "Abstained"
    assert rows["F02"]["events"]["operations"][-1] == ["GetQuote", 503]
    assert rows["F03"]["events"]["operations"] == [["Convert", 503]]
    assert (out / "index.html").is_file()


def test_conflict11():
    row = dict(
        query="journal_ready", source="probe", service="paymentservice", value=0, id="a"
    )
    assert evaluate({"rows": [row, dict(row, id="b", value=1)]})["lead"] is None
    with pytest.raises(ValueError):
        evaluate({"rows": [row, row]})


def test_release11():
    row = dict(
        query="release_change", source="release", service="adservice", value=1, id="a"
    )
    assert evaluate({"rows": [row]})["lead"] is None


def test_threshold11():
    row = dict(
        query="journal_completed_duration",
        source="trace",
        service="shippingservice",
        value=150,
        id="a",
    )
    assert evaluate({"rows": [row]})["lead"] is None
    assert evaluate({"rows": [dict(row, value=151)]})["lead"] == [
        "shippingservice",
        "latency",
    ]
