"""HTTP front of the simulated cluster.

One local server answers on the same paths as Prometheus, Jaeger, Loki and the
Kubernetes API, so Exhibit's real tool code runs against it unchanged.

    uvicorn simulator.app:app --port 9900

This is synthetic telemetry. Exhibit labels every case file made from it as simulated.
"""

from __future__ import annotations

import os
import threading
import secrets
from .lab import catalog
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import yaml
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import telemetry, trial
from .model import SERVICES, Cluster, iso

ROOT = Path(__file__).resolve().parent.parent
SCENARIO_DIR = Path(os.getenv("SCENARIO_DIR", ROOT / "faults" / "scenarios"))
# The token goes only to a backend on this machine: the usual one, or the one of ./demo.sh.
LOCAL_BACKENDS = tuple(f"http://127.0.0.1:{port}/api/alerts/alertmanager" for port in (8000, 18001))
WEBHOOK_URL = os.getenv("ALERT_WEBHOOK_URL", "http://127.0.0.1:8000/api/alerts/alertmanager")
# A new fault is backdated so there is something to investigate right away.
FAULT_AGE_S = 240
ALERT_AFTER_S = 90

app = FastAPI(title="Exhibit cluster simulator", docs_url=None, redoc_url=None)
cluster = Cluster()
lab_lock = threading.RLock()
lab_run = None


def load_scenarios(folder: Path = SCENARIO_DIR) -> Dict[str, Dict[str, Any]]:
    found = [yaml.safe_load(p.read_text()) for p in sorted(folder.glob("*.yaml"))]
    return {s["id"]: s for s in found}


def _time(value: str) -> float:
    """Epoch seconds, milliseconds, microseconds or nanoseconds, or an ISO time."""
    try:
        n = float(value)
        while n > 1e11:
            n /= 1000.0
        return n
    except ValueError:
        pass
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=400, detail=f"invalid time {value!r}")
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()


def _up(source: str):
    def check() -> None:
        if source in cluster.down_sources:
            raise HTTPException(status_code=503, detail=f"{source} is down")

    return Depends(check)


# -- data sources -------------------------------------------------------------


@app.get("/api/v1/query_range", dependencies=[_up("prometheus")])
def prometheus(query: str, start: str, end: str, step: str = "30s") -> Dict[str, Any]:
    series = telemetry.prometheus_range(cluster, query, _time(start), _time(end), float(step.rstrip("s")))
    return {"status": "success", "data": {"resultType": "matrix", "result": series}}


@app.get("/api/traces", dependencies=[_up("jaeger")])
def traces(service: str, start: Optional[str] = None, end: Optional[str] = None, limit: int = Query(20, ge=1, le=100)) -> Dict[str, Any]:
    now = cluster.clock()
    return {"data": telemetry.jaeger_traces(cluster, service, _time(start) if start else now - 3600, _time(end) if end else now, limit)}


@app.get("/api/dependencies", dependencies=[_up("jaeger")])
def dependencies() -> Dict[str, Any]:
    return {"data": telemetry.jaeger_dependencies()}


@app.get("/loki/api/v1/query_range", dependencies=[_up("loki")])
def loki(query: str, start: str, end: str, limit: int = 100) -> Dict[str, Any]:
    streams = telemetry.loki_query(cluster, query, _time(start), _time(end), limit)
    return {"status": "success", "data": {"resultType": "streams", "result": streams}}


K8S = [_up("kubernetes")]


@app.get("/api/v1/namespaces/{ns}/events", dependencies=K8S)
def k8s_events(ns: str) -> Dict[str, Any]:
    return telemetry.events(cluster)


@app.get("/api/v1/namespaces/{ns}/pods", dependencies=K8S)
def k8s_pods(ns: str, labelSelector: str = "") -> Dict[str, Any]:
    return telemetry.pods(cluster, labelSelector.partition("app=")[2] or None)


@app.get("/api/v1/namespaces/{ns}/pods/{name}/log", dependencies=K8S, response_class=PlainTextResponse)
def k8s_pod_log(ns: str, name: str, tailLines: int = 100) -> str:
    service = next((s for s in SERVICES if cluster.pod(s) == name), None)
    if not service:
        raise HTTPException(status_code=404, detail=f'pods "{name}" not found')
    now = cluster.clock()
    lines = [f"{iso(at)} {line}" for at, pod, line in telemetry.log_lines(cluster, service, now - 3600, now) if pod == name]
    return "\n".join(lines[-tailLines:])


@app.get("/apis/apps/v1/namespaces/{ns}/deployments", dependencies=K8S)
def k8s_deployments(ns: str) -> Dict[str, Any]:
    return telemetry.deployments(cluster)


@app.get("/apis/apps/v1/namespaces/{ns}/replicasets", dependencies=K8S)
def k8s_replicasets(ns: str) -> Dict[str, Any]:
    return telemetry.replicasets(cluster)


# -- controls -------------------------------------------------------------------


class Inject(BaseModel):
    scenario_id: str
    notify: bool = False  # also send the alert to Exhibit, as Alertmanager would


class Outage(BaseModel):
    source: str = Field(..., pattern=r"^(prometheus|jaeger|loki|kubernetes)$")
    down: bool


class Kubectl(BaseModel):
    argv: List[str] = Field(..., min_length=2, max_length=20)


class Trial(BaseModel):
    commands: List[List[str]] = Field(..., min_length=1, max_length=10)  # one argv each, as for /sim/kubectl
    queries: List[str] = Field(..., min_length=1, max_length=10)  # PromQL, as for /api/v1/query_range
    seconds: int = Field(300, ge=60, le=3600)
    step: int = Field(10, ge=5, le=60)
    alert: Optional[str] = None  # fingerprint of the incident's alert; refused while another alert's fault runs


def observed(service: str, metric: str, at: float) -> str:
    if "restart" in metric:
        return f"{len(cluster.deaths(service, at))} restarts"
    if "error" in metric:
        return f"{cluster.error_share(service, at) * 100:.0f}%"
    if "memory" in metric:
        return f"{cluster.memory_mb(service, at):.0f}MB"
    return f"{cluster.latency_ms(service, at):.0f}ms"


def alert_for(scenario: Dict[str, Any], started: float) -> Dict[str, Any]:
    """The Alertmanager notification this scenario causes. It names the symptom, never the cause."""
    a = scenario["alert"]
    fired = started + ALERT_AFTER_S
    return {
        "status": "firing",
        "labels": {"alertname": scenario["expected_alert"], "service": a["service"], "severity": a.get("severity", "critical"), "metric": a["metric"]},
        "annotations": {"summary": a["summary"], "threshold": a["threshold"], "observed_value": observed(a["service"], a["metric"], fired + 30)},
        "startsAt": iso(fired),
        "fingerprint": f"sim-{scenario['id']}-{int(started)}",
    }


@app.get("/sim/state")
def state() -> Dict[str, Any]:
    if lab_run:
        return {"scenarios": [], "injected": {"active": True}, "down_sources": []}
    active = bool(cluster.scenario) and any(f.end is None for f in cluster.faults)
    return {
        "scenarios": [{"id": s["id"], "name": s["name"], "fault_type": s["fault_type"]} for s in load_scenarios().values()],
        "injected": {"id": cluster.scenario["id"], "name": cluster.scenario["name"], "since": iso(cluster.faults[0].start), "active": active}
        if cluster.scenario
        else None,
        "down_sources": cluster.down_sources,
    }


@app.get("/sim/current")
def is_current(alert: str) -> Dict[str, bool]:
    """Whether the cluster still runs the exercise that raised this alert. A fix does not end it; clearing it does."""
    return {"current": alert == cluster.alert_id}


@app.post("/sim/inject")
def inject(body: Inject) -> Dict[str, Any]:
    with lab_lock:
        if lab_run:
            raise HTTPException(409, "Clear the active lab first")
        return _inject(body)


def _inject(body: Inject) -> Dict[str, Any]:
    scenario = load_scenarios().get(body.scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail=f"No scenario {body.scenario_id}")
    fault = cluster.inject(scenario["simulate"], FAULT_AGE_S)
    cluster.scenario = scenario
    alert = alert_for(scenario, fault.start)
    cluster.alert_id = alert["fingerprint"]
    created: List[str] = []
    if body.notify:
        try:
            headers = {}
            token = os.getenv("ALERTMANAGER_TOKEN")
            if token and WEBHOOK_URL in LOCAL_BACKENDS:
                headers["Authorization"] = "Bearer " + token
            resp = httpx.post(WEBHOOK_URL, headers=headers, json={"version": "4", "alerts": [alert]}, timeout=10.0)
            resp.raise_for_status()
            created = resp.json().get("created", [])
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"The fault is active, but the alert could not be delivered to Exhibit: {exc}")
    return {"alert": alert, "incidents": created, "state": state()}


@app.post("/sim/clear")
def clear() -> Dict[str, Any]:
    """End the current fault. Its history stays visible, as it would in a real cluster."""
    with lab_lock:
        if lab_run:
            raise HTTPException(409, "Clear the active lab in Exhibit")
        cluster.end_faults()
        return state()


@app.post("/sim/outage")
def outage(body: Outage) -> Dict[str, Any]:
    cluster.down_sources = [s for s in cluster.down_sources if s != body.source] + ([body.source] if body.down else [])
    return state()


@app.post("/sim/kubectl")
def kubectl(body: Kubectl) -> Dict[str, Any]:
    with lab_lock:
        code, output = cluster.kubectl(body.argv)
    return {"exit_code": code, "output": output}


@app.post("/sim/trial")
def try_kubectl(body: Trial) -> Dict[str, Any]:
    """Run each command on its own copy of the cluster and read the metrics that would follow."""
    with lab_lock:  # nothing may change the cluster between the copies
        if body.alert and body.alert != cluster.alert_id and any(f.end is None for f in cluster.faults):
            raise HTTPException(409, "The fault of another alert is running")
        return trial.run(cluster, body.commands, body.queries, body.seconds, body.step)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/lab")
def lab_state():
    with lab_lock:
        return {"run": lab_run, "options": {k: s["name"] for k, s in catalog(load_scenarios()).items()}}


@app.post("/lab/start/{choice}")
def lab_start(choice: str):
    global lab_run
    with lab_lock:
        if lab_run or cluster.down_sources or any(f.end is None for f in cluster.faults):
            raise HTTPException(409, "Simulator busy or degraded")
        options = catalog(load_scenarios())
        key = secrets.choice(list(options)) if choice == "blind" else choice
        if key not in options:
            raise HTTPException(404, "Unknown exercise")
        case = options[key]
        fault = cluster.inject(case["simulate"], FAULT_AGE_S)
        cluster.scenario = case
        if key == "V03":
            cluster.faults = []
        if key == "V05":
            cluster.down_sources = ["jaeger"]
        alert = alert_for(case, fault.start)
        lab_run = secrets.token_hex(16)
        alert["fingerprint"] = cluster.alert_id = lab_run
        # Only the starting backend receives the key. No answer lookup via public state.
        return {"run": lab_run, "alert": alert, "truth": {"name": case["name"], **case["ground_truth"]}}


@app.post("/lab/clear/{run}")
def lab_clear(run: str):
    global lab_run
    with lab_lock:
        if not lab_run or run != lab_run:
            raise HTTPException(409, "Exercise changed")
        cluster.reset()
        cluster.down_sources = []
        lab_run = None
        return {"cleared": True}
