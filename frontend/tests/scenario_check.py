"""Run a blind input and lifecycle check in a separate simulator process."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from fastapi.testclient import TestClient
from simulator.app import app, cluster, load_scenarios


def check():
    definitions = load_scenarios()
    assert len(definitions) == 12
    with TestClient(app) as client:
        for name, spec in definitions.items():
            try:
                response = client.post("/sim/inject", json={"scenario_id":name,"notify":False})
                response.raise_for_status()
                body = response.json()
                assert not body["incidents"] and body["state"]["injected"]["active"]
                assert cluster.faults[0].service == spec["ground_truth"]["service"]
                alert = body["alert"]
                assert alert["labels"]["service"] == spec["alert"]["service"]
                # Only these fields of the notification enter the incident prompt.
                visible = str([alert["labels"], alert["annotations"],alert["startsAt"]])
                assert name not in visible and "ground_truth" not in visible and "simulate" not in visible
            finally:
                cleared = client.post("/sim/clear").json()
                assert not cleared["injected"]["active"]
                assert all(f.end is not None for f in cluster.faults)
            print(name, spec["ground_truth"]["service"], spec["ground_truth"]["cause_type"])
        cluster.reset()
        assert not cluster.faults and not cluster.scenario
        assert client.post("/sim/inject", json={"scenario_id":"invalid"}).status_code == 404


if __name__ == "__main__":
    check()
