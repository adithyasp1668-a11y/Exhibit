"""Check live lab coverage via the loopback Prometheus API."""
import json
import math
from urllib.parse import urlencode
from urllib.request import urlopen


def query(expression):
    params = urlencode({"query": expression})
    with urlopen("http://127.0.0.1:9090/api/v1/query?" + params, timeout=8) as response:
        return json.load(response)["data"]["result"]


def check(name, expression, minimum):
    rows = query(expression)
    value = float(rows[0]["value"][1]) if len(rows) == 1 else math.nan
    if not math.isfinite(value) or value < minimum:
        raise SystemExit(f"FAIL {name}: {value}. Check targets and recent test traffic.")
    print(f"PASS {name}: {value:g}")


for job in ("prometheus", "cadvisor", "kube-state-metrics", "otel-span-metrics"):
    check(job, f'min(up{{job="{job}"}} and (time() - timestamp(up) < 35))', 1)
check("ready pods", 'sum(kube_pod_status_ready{namespace="boutique", condition="true"})', 12)
check("restart count", 'sum(kube_pod_container_status_restarts_total{namespace="boutique"})', 0)
check("CPU cores", 'sum(rate(container_cpu_usage_seconds_total{namespace="boutique"}[1m]))', 0)
check("memory MiB", 'sum(container_memory_working_set_bytes{namespace="boutique"}) / 1048576', 1)
for service in ("frontend", "checkoutservice", "productcatalogservice", "paymentservice", "currencyservice"):
    check(service, f'sum(exibit_requests_total{{service="{service}",span_kind="SPAN_KIND_SERVER"}})', 1)
for operation in ("PlaceOrder", "Charge", "ShipOrder"):
    selector = f'service="checkoutservice",operation=~".*/{operation}"'
    check(operation, f'sum(exibit_requests_total{{{selector}}})', 1)
    check(operation + " p95 seconds", f'histogram_quantile(0.95, sum by(le) (rate(exibit_request_duration_seconds_bucket{{{selector}}}[2m])))', 0)
