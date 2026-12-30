"""Read-only probes of the local Boutique lab. No Kubernetes or application credentials."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "infra/monitoring/lab"))
from verify_logs import checked_fields

SERVICES = set("frontend checkoutservice paymentservice shippingservice currencyservice "
               "emailservice productcatalogservice cartservice adservice recommendationservice".split())
RPC = set("GetQuote Charge ShipOrder PlaceOrder Convert SendOrderConfirmation GetCart GetProduct "
          "EmptyCart ListProducts AddItem GetSupportedCurrencies ListRecommendations GetAds".split())
RULES = set("BoutiqueServiceUnavailable BoutiquePodRestarts CheckoutHighLatency "
            "BoutiqueHighErrorRate CheckoutShippingFailure LabScrapeFailed".split())
JOBS = {"kube-state-metrics", "cadvisor", "prometheus", "otel-span-metrics", "alertmanager"}
TRACE = re.compile("[a-f0-9]{32}")
WINDOW = 300


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds")


def stamp(text):
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        raise ValueError("UTC offset required")
    return dt.timestamp()


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(port, path, **params):
    url = f"http://127.0.0.1:{port}{path}?" + urlencode(params)
    with build_opener(ProxyHandler({}), LocalOnly()).open(url, timeout=5) as response:
        raw = response.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError("response limit")
        return json.loads(raw)


def metric(expr, end):
    result = get(9090, "/api/v1/query", query=expr, time=end)
    if result["status"] != "success":
        raise ValueError()
    return result["data"]["result"]


def scrape(end):
    rows = metric("up and (time() - timestamp(up) < 35)", end)
    states = {}
    for row in rows:
        job = row["metric"]["job"]
        if job in JOBS:
            states[job] = states.get(job, True) and float(row["value"][1]) == 1
    return [{"job": job, "state": "missing" if job not in states else "up" if states[job] else "down"}
            for job in sorted(JOBS)]


def metrics(end):
    containers = '{namespace="boutique",container!=""}'
    checkout = '{namespace="boutique",service="checkoutservice",span_kind="SPAN_KIND_SERVER"}'
    queries = {
        "boutique_cpu_cores_1m": "sum(rate(container_cpu_usage_seconds_total" + containers + "[1m]))",
        "boutique_memory_MiB": "sum(container_memory_working_set_bytes" + containers + ") / 1048576",
        "checkout_requests_per_second_2m": "sum(rate(exibit_requests_total" + checkout + "[2m]))",
        "checkout_p95_ms_2m": "1000 * histogram_quantile(0.95,sum by(le)(rate("
                              "exibit_request_duration_seconds_bucket" + checkout + "[2m])))",
        "ready_boutique_pods": 'sum(kube_pod_status_ready{namespace="boutique",condition="true"})',
    }
    result = []
    for name, expr in queries.items():
        rows = metric(expr, end)
        number = float(rows[0]["value"][1]) if len(rows) == 1 else math.nan
        result.append({"metric": name, "value": round(number, 4) if math.isfinite(number) else None})
    return result


def logs(end, trace=None):
    query = '{namespace="boutique",environment_id="exibit-lab",service=~"checkoutservice|shippingservice|paymentservice"}'
    if trace:
        if not TRACE.fullmatch(trace):
            raise ValueError()
        query += ' |= "trace_id=' + trace + '"'
    data = get(3100, "/loki/api/v1/query_range", query=query, start=int((end-WINDOW)*1e9),
               end=int(end*1e9), direction="backward", limit=80)
    if data["status"] != "success":
        raise ValueError()
    rows = []
    for stream in data["data"]["result"]:
        labels = stream["stream"]
        if (labels.get("environment_id") != "exibit-lab" or labels.get("namespace") != "boutique"
                or labels.get("service") not in SERVICES):
            raise ValueError()
        for at, line, *_ in stream["values"]:
            try:
                fields = checked_fields(line)
            except SystemExit:
                raise ValueError("log schema") from None
            if fields["severity"] != labels["severity"]:
                raise ValueError()
            if trace and fields.get("trace_id") != trace:
                continue
            rows.append(dict(time=utc(int(at)/1e9), service=labels["service"], trace=fields.get("trace_id"),
                             operation=fields["operation"], outcome=fields["outcome"], severity=fields["severity"]))
    return sorted(rows, key=lambda r: r["time"], reverse=True)[:80]


def traces(end, trace=None):
    if trace and not TRACE.fullmatch(trace):
        raise ValueError()
    response = (get(16686, "/api/traces/" + trace) if trace else
                get(16686, "/api/traces", service="checkoutservice", start=int((end-WINDOW)*1e6),
                    end=int(end*1e6), limit=5))
    if response.get("errors"):
        raise ValueError()
    rows = []
    for record in response["data"][:5]:
        tid = record["traceID"]
        if not TRACE.fullmatch(tid) or (trace and tid != trace):
            raise ValueError()
        for span in record["spans"]:
            service = record["processes"][span["processID"]]["serviceName"]
            op = span["operationName"].split("/")[-1]
            start = int(span["startTime"])/1e6
            if service not in SERVICES or op not in RPC or not end-WINDOW <= start <= end:
                continue
            tags = {t["key"]: t["value"] for t in span["tags"]}
            if tags.get("span.kind") not in ("server", "client"):
                continue
            rows.append(dict(time=utc(start), trace=tid, service=service, operation=op, kind=tags["span.kind"],
                             duration_ms=int(span["duration"])/1000, error_tag=tags.get("error") is True))
    return sorted(rows, key=lambda r: r["time"])[:200]


def alerts(end):
    rows = []
    for record in get(18000, "/deliveries")[:100]:
        labels = record["labels"]
        received = stamp(record["received"])
        if (record["environment"] != "exibit-lab" or labels.get("alertname") not in RULES
                or record["status"] not in ("firing", "resolved") or not end-WINDOW <= received <= end):
            continue
        service = labels.get("service")
        rows.append(dict(alert=labels["alertname"], service=service if service in SERVICES | JOBS else "lab",
                         status=record["status"], started=utc(stamp(record["started"])), received=utc(received)))
    return rows


def measure(probe):
    started = time.monotonic()
    try:
        rows = probe()
        state = "ok" if rows else "empty"
    except Exception:
        rows, state = [], "unavailable"
    return {"state": state, "elapsed_ms": round(1000*(time.monotonic()-started), 2), "rows": rows}


def collect(end, trace=None):
    probes = {"targets": lambda: scrape(end), "metrics": lambda: metrics(end),
              "logs": lambda: logs(end, trace), "traces": lambda: traces(end, trace),
              "alerts": lambda: alerts(end)}
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = dict(zip(probes, pool.map(measure, probes.values())))
    aliases = {}
    for source in ("traces", "logs"):
        for row in results[source]["rows"]:
            if row["trace"]:
                row["trace"] = aliases.setdefault(row["trace"], "T" + str(len(aliases)+1))
    for key, missing in [("targets", lambda r: r["state"] != "up"), ("metrics", lambda r: r["value"] is None)]:
        if any(missing(row) for row in results[key]["rows"]):
            results[key]["state"] = "partial"
    return results


def complete(results):
    return all(item["state"] == "ok" or (key == "alerts" and item["state"] == "empty")
               for key, item in results.items())
