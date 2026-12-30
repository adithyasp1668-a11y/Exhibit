from datetime import datetime, timedelta, timezone
import time
from fastapi.testclient import TestClient
from integration.client_sandbox.adapter import PORT, create

ROOT = "/v2/sandbox"
POST = ROOT + "/experiments"
TOKEN = "a"*40


def test_contract(tmp_path):
    path = tmp_path / "runs.db"
    received = []

    def work(order, until, stop):
        received.append(order.experiment_id)
        stop.wait(max(0, until-time.monotonic()))
        return "Done"

    def session():
        return TestClient(create(TOKEN, path, lambda _: (True, "Checked"), work))

    def start(key="x", seconds=30):
        return dict(workspace="customworks", environment="staging", experiment_id=key,
                    scenario_id=PORT, duration_s=30,
                    ends_at=(datetime.now(timezone.utc)+timedelta(seconds=seconds)).isoformat())

    def wait(client, key):
        for _ in range(100):
            if client.get(POST+"/"+key).json()["state"] == "cleaned_up":
                return
            time.sleep(.025)
        raise AssertionError("Cleanup not observed")

    auth = {"Authorization": "Bearer "+TOKEN}
    with session() as client:
        assert client.post(POST, json=start()).status_code == 401
        client.headers.update(auth)
        assert len(client.get(ROOT+"/scenarios").json()["scenarios"]) == 4
        assert client.get(POST+"/missing").status_code == 404
        assert client.post(POST, json=dict(start(), command="bad")).status_code == 422
        assert client.post(POST, json=dict(start(), environment="production")).status_code == 403
        assert client.post(POST, json=start(seconds=-1)).status_code == 409
        assert client.post(POST, json=start(seconds=100)).status_code == 409
        assert client.post(POST, json=dict(start(), scenario_id="OTHER")).status_code == 409
        order = start()
        for _ in range(2):
            assert client.post(POST, json=order).json()["state"] == "running"
        assert client.post(POST, json=start("y")).status_code == 409
        assert client.post(POST+"/x/stop").is_success
        wait(client, "x")
        assert client.post(POST+"/x/stop").json()["state"] == "cleaned_up"
        assert client.post(POST, json=start("y", .5)).is_success
        wait(client, "y")
    with session() as client:
        assert client.post(POST, json=order, headers=auth).json()["state"] == "cleaned_up"
    assert received == ["x", "y"]
