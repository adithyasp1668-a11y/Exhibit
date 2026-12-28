"""Read-only, bounded local checks. Never serialize credentials or response bodies."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
import subprocess
import time

from dotenv import dotenv_values
import httpx

EXPECTED = {
    "boutique": set("adservice cartservice checkoutservice currencyservice emailservice exibit-journal "
                    "exibit-observer exibit-recovery frontend loadgenerator paymentservice "
                    "productcatalogservice recommendationservice redis-cart shippingservice".split()),
    "observability": set("alertmanager jaeger lab-logs lab-prometheus lab-state loki otel-collector".split())
}
JOBS = {"prometheus", "cadvisor", "kube-state-metrics", "otel-span-metrics", "alertmanager"}
RULES = {"BoutiqueServiceUnavailable", "BoutiquePodRestarts", "CheckoutHighLatency",
         "BoutiqueHighErrorRate", "CheckoutShippingFailure", "LabScrapeFailed"}


def alert_summary(rows):
    labels = [row["labels"] for row in rows]
    issues = sorted({(label.get("alertname") if label.get("alertname") in RULES else "other")
                     + "/" + (label.get("service") if label.get("service") in EXPECTED["boutique"]
                              else "lab") for label in labels})
    return not rows, {"active_unsilenced": len(rows), "issues": issues}


def deployments(namespace, rows):
    ready = {row["metadata"]["name"] for row in rows if row["spec"].get("replicas", 1) > 0
             and row["status"].get("readyReplicas", 0) >= row["spec"].get("replicas", 1)}
    missing = sorted(EXPECTED[namespace] - ready)
    return not missing, {"ready": len(ready & EXPECTED[namespace]), "unready": missing}


def targets(rows, now):
    good = set()
    bad = set()
    for row in rows:
        try:
            when = datetime.fromisoformat(row["lastScrape"]).timestamp()
            recent = -5 <= now - when <= 45
        except (OverflowError, OSError, ValueError):
            recent = False
        (good if recent and row["health"] == "up" else bad).add(row["scrapePool"])
    unavailable = sorted((JOBS - good) | bad)
    return not unavailable, {"unavailable": unavailable, "up": len(good - bad)}


def report(action, machine, state, wsl, managed):
    def kube(*args):
        cmd = wsl + ["bash", "-lc", 'export PATH="$HOME/.local/bin:$PATH"; exec kubectl "$@"',
                     "kubectl", "--context", "kind-exibit-lab", "--request-timeout=6s", *args, "-o", "json"]
        return json.loads(subprocess.run(cmd, timeout=12, capture_output=True, check=True).stdout)

    def node():
        info = kube("get", "node", "exibit-lab-control-plane")
        return any(c["type"] == "Ready" and c["status"] == "True" for c in info["status"]["conditions"]), {}

    def sync():
        seconds = round(time.time() - (state / "sync.ok").stat().st_mtime, 1)
        return managed and -1 <= seconds <= 35, {"age_seconds": seconds}

    def provider():
        settings = dotenv_values(state / ".env", interpolate=False)
        name = settings.get("EXHIBIT_AI_PROVIDER", "gemini").strip().lower()
        configured = name in ("gemini", "openai") and bool(settings.get(name.upper() + "_API_KEY"))
        return configured, {"provider": name, "live_call": False}

    def get(port, path, token=None, **params):
        headers = {"Authorization": "Bearer " + token} if token else {}
        return client.get(f"http://127.0.0.1:{port}{path}", params=params, headers=headers).raise_for_status()

    def api(path):
        if not managed:
            raise RuntimeError("No managed session")
        token = json.loads((state / "access.json").read_text())["operator"]
        return get(8000, path, token).json()

    def ledger():
        data = api("/api/v1/orders")
        return True, {"orders": len(data["items"]), "exposure_usd_cents": data["exposure_minor"]}

    def prom():
        rows = get(9090, "/api/v1/targets").json()["data"]["activeTargets"]
        return targets(rows, time.time())

    def alerts():
        rows = get(9093, "/api/v2/alerts", active="true", silenced="false", inhibited="false").json()
        return alert_summary(rows)

    def logs():
        rows = get(3100, "/loki/api/v1/query_range", query='{namespace="boutique",environment_id="exibit-lab"}',
                   start=int((time.time()-300)*1e9), limit=1).json()["data"]["result"]
        return any(r["values"] for r in rows), {"window_seconds": 300}

    def traces():
        end = int(time.time()*1e6)
        rows = get(16686, "/api/traces", service="checkoutservice", start=end-300_000_000,
                   end=end, limit=1).json()["data"]
        return bool(rows), {"window_seconds": 300}

    def metrics():
        readings = api("/api/health/checkoutservice")["metrics"]
        missing = sorted(set("request_rate error_rate p95_latency memory cpu restarts".split())
                         - {key for key, row in readings.items() if row["status"] == "ok"})
        return not missing, {"missing": missing}

    def resources():
        values = {}
        for name, expr in {
            "cores": 'rate(container_cpu_usage_seconds_total{namespace="boutique",container!=""}[1m])',
            "memory_bytes": 'container_memory_working_set_bytes{namespace="boutique",container!=""}',
            "cumulative_restarts": 'kube_pod_container_status_restarts_total{namespace="boutique"}',
        }.items():
            rows = get(9090, "/api/v1/query", query="sum(" + expr + ")").json()["data"]["result"]
            if not rows or not math.isfinite(value := float(rows[0]["value"][1])):
                return False, {"missing": name}
            values[name] = round(value, 3)
        return True, values

    def adapter(name):
        if not managed:
            raise RuntimeError("No managed session")
        return json.loads((state / "adapter.json").read_text())[name]

    def recovery():
        data = get(8765, "/lab/v1/health", adapter("LAB_READ_TOKEN")).json()
        return data["cluster_context"] == "kind-exibit-lab" and data["namespace"] == "boutique", {}

    def observer():
        now = time.time()-2
        def iso(ts):
            return datetime.fromtimestamp(ts, timezone.utc).isoformat()
        rows = get(8766, "/lab/v1/observations", adapter("OBSERVE_TOKEN"), service="checkoutservice",
                   kind="readiness", window_start=iso(now-60), window_end=iso(now)).json()["items"]
        return bool(rows), {"samples": len(rows)}

    checks = {"managed_sync": sync, "website": lambda: (get(3000, "/transactions").is_success, {}),
              "orders_api": ledger, "prometheus": prom, "alerts": alerts}
    if action == "doctor":
        checks.update(node=node, gemini_config=provider, loki=logs, jaeger=traces,
                      storefront=lambda: (get(8080, "/").is_success, {}),
                      checkout_metrics=metrics, resources=resources, shipping_gate=recovery, observer=observer)
        for ns in EXPECTED:
            checks[ns] = lambda ns=ns: deployments(ns, kube("-n", ns, "get", "deploy")["items"])

    def run(key):
        try:
            ok, detail = checks[key]()
            return {"ok": bool(ok), **detail}
        except httpx.HTTPStatusError as exc:
            return {"ok": False, "http_status": exc.response.status_code}
        except Exception as exc:
            return {"ok": False, "error": type(exc).__name__}

    with httpx.Client(trust_env=False, timeout=10) as client, ThreadPoolExecutor(max_workers=5) as pool:
        results = dict(zip(checks, pool.map(run, checks)))
    ok = all(r["ok"] for r in results.values())
    if machine:
        print(json.dumps({"schema": 1, "checked_at": datetime.now(timezone.utc).isoformat(),
                          "ok": ok, "checks": results}))
    else:
        for key, row in results.items():
            print("OK   " if row["ok"] else "CHECK", key,
                  " ".join(f"{k}={v}" for k, v in row.items() if k != "ok"))
    return 0 if ok else 1
