"""Local synthetic adapter check. No connection to the user database or Gemini."""
import json
import os
import socket
import sys
import tempfile
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import uvicorn

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from simulator.app import app


def verify(url, tmp):
    for name in ("LOKI_URL", "PROMETHEUS_URL", "JAEGER_URL"):
        os.environ[name] = url
    path = Path(tmp) / "config"
    template = (root / "simulator/kubeconfig.yaml").read_text()
    assert "http://127.0.0.1:9900" in template
    path.write_text(template.replace("http://127.0.0.1:9900", url))
    os.environ["KUBECONFIG"] = str(path)
    os.environ.pop("KUBERNETES_SERVICE_HOST", None)
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    from backend.app.tools import prometheus, logs, changes, jaeger, k8s
    from backend.app.tools.redact import redact_text

    now = datetime.now(timezone.utc)
    start = (now - timedelta(minutes=12)).isoformat()
    end = now.isoformat()
    output = {"window": {"start": start, "end": end}, "summaries": {}}

    def collect(result, field):
        assert result["status"] == "ok" and result.get("exhibit"), (field, result["status"])
        item = result["exhibit"]
        assert item[field]
        output[item["id"]] = item
        output["summaries"][item["id"]] = result["summary"]
        print(item["type"], len(item[field]))

    with httpx.Client(base_url=url, trust_env=False) as client:
        for scenario in ("S01", "S04", "S10"):
            response = client.post("/sim/inject", json={"scenario_id":scenario,"notify":False})
            response.raise_for_status()
            assert response.json()["incidents"] == []
            try:
                if scenario == "S01":
                    collect(prometheus.get_metrics("productcatalogservice","p95_latency",start,end,"MET-1"), "series")
                    collect(jaeger.get_traces("frontend",start,end,20,"TRACE-3"), "spans")
                if scenario == "S04":
                    collect(k8s.get_k8s_events("default",start,end,"EVT-4"), "events")
                if scenario == "S10":
                    collect(changes.get_recent_changes("default",start,end,"CHG-5"), "diff")
                    raw = logs._from_loki("checkoutservice",start,end,"ERROR")
                    collect(logs.get_logs("checkoutservice",start,end,"ERROR","LOG-2"), "lines")
                    expected = Counter((pod,redact_text(msg.strip())) for _,pod,msg in raw)
                    for line in output["LOG-2"]["lines"]:
                        assert expected[line["pod"],line["message"]] == line["count"]
                    print("Grouped log counts matched", len(raw), "input rows")
            finally:
                client.post("/sim/clear").raise_for_status()
        try:
            for name in ("loki","kubernetes","jaeger","prometheus"):
                client.post("/sim/outage", json={"source":name,"down":True}).raise_for_status()
            results = [
                logs.get_logs("frontend",start,end,"ERROR","LOG-7"),
                jaeger.get_traces("frontend",start,end,20,"TRACE-8"),
                prometheus.get_metrics("frontend","p95_latency",start,end,"MET-9"),
                k8s.get_k8s_events("default",start,end,"EVT-10"),
                changes.get_recent_changes("default",start,end,"CHG-11"),
            ]
            for result in results:
                assert result["status"] == "unavailable" and not result.get("exhibit"), result["status"]
            print("Five unavailable adapters, no invented evidence")
        finally:
            for name in ("loki","kubernetes","jaeger","prometheus"):
                client.post("/sim/outage", json={"source":name,"down":False}).raise_for_status()
            assert not client.get("/sim/state").json()["down_sources"]
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps(output), encoding="utf-8")


if __name__ == "__main__":
    with socket.socket() as sock, tempfile.TemporaryDirectory() as tmp:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            verify("http://127.0.0.1:" + str(sock.getsockname()[1]),tmp)
        finally:
            server.should_exit = True
            thread.join(5)
