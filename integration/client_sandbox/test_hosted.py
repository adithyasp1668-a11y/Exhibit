import re
import time
from datetime import datetime, timedelta, timezone

import httpx
import yaml
from fastapi.testclient import TestClient

from integration.client_sandbox import checkout, hosted

TOKEN, EVENTS = "a" * 40, "b" * 40


def test_prepare_adds_one_source_and_keeps_the_settings_that_exist(tmp_path):
    found = hosted.prepare(tmp_path, {"EXHIBIT_WORKSPACE": "shop", "EXHIBIT_V2_SOURCES": "shop/site@live:" + "c" * 32,
                                      "EXHIBIT_V2_WORKFLOWS": "mine"})
    first, second = found["EXHIBIT_V2_SOURCES"].split(",")
    assert first == "shop/site@live:" + "c" * 32 and re.fullmatch(r"shop/checkout-lab@test-shop:[0-9a-f]{64}", second)
    assert found["EXHIBIT_V2_WORKFLOWS"] == "mine" and found["EXHIBIT_V2_SANDBOX_TOKEN"] not in second
    entry, = yaml.safe_load((tmp_path / "sandbox.yaml").read_text())
    assert (entry["workspace"], entry["environment"]) == ("shop", "test-shop") and entry["scenarios"] == list(checkout.SCENARIOS)
    assert TOKEN not in str(entry) and found["EXHIBIT_V2_SANDBOX_TOKEN"] not in str(entry)


def test_an_experiment_reports_its_real_steps(tmp_path):
    sent = []

    def intake(request):
        sent.append((request.headers["authorization"], __import__("json").loads(request.content)))
        return httpx.Response(202, json={"event_id": sent[-1][1]["event_id"]})

    client = httpx.Client(base_url="http://127.0.0.1:1", transport=httpx.MockTransport(intake))
    order = {"workspace": "shop", "environment": "test-shop", "experiment_id": "x", "scenario_id": checkout.FAIL, "duration_s": 30,
             "ends_at": (datetime.now(timezone.utc) + timedelta(seconds=29)).isoformat()}
    with TestClient(hosted.app(tmp_path, "shop", TOKEN, EVENTS, client), headers={"Authorization": "Bearer " + TOKEN}) as http:
        offered = http.get("/v2/sandbox/scenarios").json()["scenarios"]
        assert [s["scenario_id"] for s in offered] == list(checkout.SCENARIOS)
        assert http.post("/v2/sandbox/experiments", json={**order, "environment": "staging"}).status_code == 403
        assert http.post("/v2/sandbox/experiments", json={**order, "scenario_id": "CONFIG_PORT_MISMATCH"}).status_code == 409
        assert http.post("/v2/sandbox/experiments", json=order).status_code == 200
        for _ in range(200):
            state = http.get("/v2/sandbox/experiments/x").json()
            if state["state"] != "running":
                break
            time.sleep(0.05)
    assert state["state"] == "cleaned_up" and "1 payment(s), 0 order(s)" in state["detail"]
    assert [(e["operation"], e["status"]) for _, e in sent] == [("payment", "succeeded"), ("confirmation", "rejected")]
    assert {auth for auth, _ in sent} == {"Bearer " + EVENTS}
