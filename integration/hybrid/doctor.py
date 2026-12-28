"""Read-only evidence for the local Boutique lab. No credentials or raw responses in output."""
import argparse
from datetime import datetime, timezone
import json
import os
import re
import subprocess
from uuid import uuid4

import httpx

from integration.prometheus_connector import query, sample, services

SERVICES = ("frontend", "checkoutservice", "shippingservice", "productcatalogservice",
            "currencyservice", "paymentservice", "emailservice", "recommendationservice")
CONTEXT = "kind-exibit-lab"


def kube(namespace, *args, body=None):
    command = ["kubectl", "--context", CONTEXT, "--namespace", namespace,
               "--request-timeout=10s", *args]
    if os.name == "nt":
        command = ["wsl.exe", "-d", "Ubuntu-24.04", "--exec", "bash", "-lc",
                   'export PATH="$HOME/.local/bin:$PATH"; exec "$@"', "lab", *command]
    result = subprocess.run(command, input=body, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            encoding="utf-8", errors="replace", timeout=18)
    if result.returncode:
        raise RuntimeError("Kubernetes operation failed")
    return json.loads(result.stdout)


def revision(service):
    if service not in SERVICES:
        raise ValueError("Unregistered service")
    data = kube("boutique", "get", "deployment", service, "-o", "json")
    pods = kube("boutique", "get", "pods", "-l", "app=" + service, "-o", "json")["items"]
    status = data["status"]
    expected = data["spec"]["replicas"]
    image = data["spec"]["template"]["spec"]["containers"][0]["image"]
    ready = [p for p in pods if not p["metadata"].get("deletionTimestamp")
             and p["spec"]["containers"][0]["image"] == image
             and p["status"].get("containerStatuses", [{}])[0].get("ready")]
    ids = {p["status"]["containerStatuses"][0]["imageID"].split("@")[-1] for p in ready}
    digest = next(iter(ids)) if len(ids) == 1 else ""
    if (not expected or len(ready) != expected or status["observedGeneration"] != data["metadata"]["generation"]
            or any(status.get(k, 0) != expected for k in ("readyReplicas", "updatedReplicas", "replicas"))
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest)):
        raise RuntimeError("Revision not stable")
    return {"artifact_digest": digest, "generation": data["metadata"]["generation"],
            "deployed_sha": None}  # an image digest is not a Git commit


def observation(client, service, at, environment=CONTEXT, allowed=SERVICES):
    if service not in allowed or services(service) != [service]:
        raise ValueError("Unregistered service")
    stamp = at.isoformat()
    result = dict(service=service, environment=environment, observed_at=stamp, deployed_sha=None,
                  evidence_id="obs-" + uuid4().hex, source="prometheus", freshness="unavailable")
    selector = f'service_name="{service}",span_kind="SPAN_KIND_SERVER"'
    try:
        ts = query(client, f'max(timestamp(traces_span_metrics_calls_total{{{selector}}}))', stamp)
        if ts is None:
            result["freshness"] = "missing"
            return result
        age = at.timestamp() - ts
        result["sample_age_seconds"] = round(age, 2)
        if not -5 <= age <= 45:
            result["freshness"] = "stale"
            return result
        point = sample(client, service, stamp)
        rate, errors, latency = [point[k] for k in ("requests_per_second", "error_percent", "p95_ms")]
        if (point.get("unavailable") or rate is None or rate < 0
                or (rate > 0 and (errors is None or latency is None))
                or (errors is not None and not 0 <= errors <= 100)
                or (latency is not None and latency < 0)):
            return result
        result.update(freshness="fresh", observation=point)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403):
            result["freshness"] = "denied"
    except (httpx.HTTPError, LookupError, TypeError, ValueError, AttributeError):
        pass
    return result


def collect(service):
    at = datetime.now(timezone.utc)
    with httpx.Client(base_url="http://127.0.0.1:9090", trust_env=False, timeout=4) as client:
        report = observation(client, service, at)
    try:
        report.update(revision(service))
    except (RuntimeError, OSError, subprocess.TimeoutExpired, LookupError, ValueError, TypeError):
        report["artifact_digest"] = None
    report["ok"] = report["freshness"] == "fresh" and bool(report["artifact_digest"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--service", choices=SERVICES, default="frontend")
    args = parser.parse_args()
    report = collect(args.service)
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
