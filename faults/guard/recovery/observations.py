"""Read-only evidence for Member 3, served separately from the recovery adapter."""
from datetime import datetime, timezone
import hmac
import math
from pathlib import Path
import time
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
import httpx

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
KUBE = Path("/var/run/secrets/kubernetes.io/serviceaccount")
TOKEN = Path("/etc/observer/OBSERVE_TOKEN")
SERVICES = frozenset(("frontend checkoutservice paymentservice shippingservice currencyservice "
                     "recommendationservice emailservice adservice productcatalogservice "
                     "cartservice redis-cart loadgenerator").split())
TARGETS = {"PAYMENT": "paymentservice:50051", "SHIPPING": "shippingservice:50051",
           "EMAIL": "emailservice:5000", "CURRENCY": "currencyservice:7000",
           "CART": "cartservice:7070", "PRODUCT_CATALOG": "productcatalogservice:3550"}
REASONS = {"ScalingReplicaSet", "DeploymentRollback", "FailedCreate", "FailedDelete",
           "DeploymentPaused", "DeploymentResumed", "ReplicaSetUpdated", "FailedUpdate"}


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def kube(path, params):
    with httpx.Client(timeout=4, trust_env=False, verify=str(KUBE / "ca.crt")) as client:
        return client.get("https://kubernetes.default.svc" + path, params=params,
                          headers={"Authorization": "Bearer " + (KUBE/"token").read_text().strip()}
                          ).raise_for_status().json()


def prom(query, end):
    return httpx.get("http://lab-prometheus.observability:9090/api/v1/query",
                     params={"query": query, "time": end}, timeout=4,
                     trust_env=False).raise_for_status().json()["data"]["result"]


def collect(service, kind, start, end, now, metrics=prom, cluster=kube):
    if service not in SERVICES or not 0 < end-start <= 900 or end > now+5 or start < now-21600:
        raise HTTPException(422, "Expected a lab service and a recent window of at most 15 minutes")
    if kind in ("readiness", "restarts"):
        selector = ('kube_deployment_status_replicas_available{namespace="boutique",deployment="'+service+'"}'
                    if kind == "readiness" else
                    'kube_pod_container_status_restarts_total{namespace="boutique",pod=~"'+service+'-[a-z0-9]+-[a-z0-9]+"}')
        rows = metrics(selector + f"[{math.ceil(end-start)+1}s]", end)
        if len(rows) > 16:
            raise ValueError("Too many series")
        # Raw scrape timestamps, no lookback interpolation or inferred zeroes.
        items = []
        for index, row in enumerate(rows):
            for ts, value in row["values"]:
                number = float(value)
                if start <= ts <= end and math.isfinite(number) and number >= 0:
                    items.append(dict(series=index, observed_at=utc(ts), value=number,
                                      unit="replicas" if kind == "readiness" else "restarts_total"))
        return items
    if kind == "events":
        result = cluster("/api/v1/namespaces/boutique/events",
                         {"fieldSelector": "involvedObject.kind=Deployment,involvedObject.name="+service,
                          "limit": 100})
        if result["metadata"].get("continue"):
            raise ValueError("Incomplete event window")
        items = []
        for event in result["items"]:
            obj = event["involvedObject"]
            if (obj["namespace"], obj["kind"], obj["name"]) != ("boutique", "Deployment", service):
                continue
            stamp = (event.get("series") or {}).get("lastObservedTime") or event.get("lastTimestamp") or event.get("eventTime")
            if stamp and start <= (ts := datetime.fromisoformat(stamp).timestamp()) <= end:
                reason = event.get("reason")
                items.append(dict(observed_at=utc(ts), reason=reason if reason in REASONS else "Other",
                                  warning=event.get("type") == "Warning"))
        return items
    if kind != "config_diff" or service != "checkoutservice":
        raise HTTPException(422, "Only checkout endpoint comparisons are supported")
    # A current template cannot establish a past configuration.
    if end < now-20:
        return []
    dep = cluster("/apis/apps/v1/namespaces/boutique/deployments/checkoutservice", {})
    server, = [c for c in dep["spec"]["template"]["spec"]["containers"] if c["name"] == "server"]
    env = {e["name"]: e.get("value") for e in server["env"]}
    return [dict(observed_at=utc(now), dependency=expected.split(":")[0],
                 changed=env.get(key+"_SERVICE_ADDR") != expected)
            for key, expected in TARGETS.items()]


@app.get("/lab/v1/observations")
def observations(service: str, kind: Literal["readiness", "restarts", "events", "config_diff"],
                 window_start: datetime, window_end: datetime, authorization: str = Header(default="")):
    try:
        token = TOKEN.read_text().strip()
        if len(token) < 32 or not hmac.compare_digest(authorization.encode(), ("Bearer "+token).encode()):
            raise HTTPException(401, "Invalid observer identity")
        if not window_start.tzinfo or not window_end.tzinfo:
            raise HTTPException(422, "Supply UTC offsets")
        now = time.time()
        items = collect(service, kind, window_start.timestamp(), window_end.timestamp(), now)
        return dict(environment_id="exibit-lab", service=service, kind=kind, queried_at=utc(now),
                    source="prometheus" if kind in ("readiness", "restarts") else "kubernetes",
                    items=items)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, httpx.HTTPError):
        raise HTTPException(503, "Observation unavailable")
