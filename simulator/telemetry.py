"""Turns the cluster model into the answers Prometheus, Jaeger, Loki and Kubernetes would give."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterator, List, Optional, Tuple

from . import recorded
from .model import CRASH_PERIOD_S, EDGES, HISTORY_S, NAMESPACE, OOM_PERIOD_S, SERVICES, Cluster, Edge, calls_from, iso, noise

# ---------------------------------------------------------------------------
# Prometheus
# ---------------------------------------------------------------------------


def prometheus_range(c: Cluster, query: str, start: float, end: float, step: float) -> List[Dict[str, Any]]:
    """Answers the queries Exhibit's get_metrics sends. Anything else has no series, as in Prometheus."""
    m = re.search(r'service_name="([^"]+)"', query) or re.search(r'pod=~"([a-z0-9-]+)-\.\*"', query)
    service = m.group(1) if m else ""
    if service in recorded.RUNS:
        return recorded.metric(service, query, start, min(end, c.clock()), step)
    if service not in SERVICES:
        return []
    if "duration_milliseconds_bucket" in query:
        if (c.scenario or {}).get("id") == "V04" and service == "productcatalogservice":
            # A stale, healthy-looking metric disagrees with the actual slow trace.
            read = lambda t: SERVICES[service].latency_ms
        else:
            read = lambda t: c.latency_ms(service, t)
    elif "STATUS_CODE_ERROR" in query:
        read = lambda t: c.error_share(service, t) * 100
    elif "calls_total" in query:
        read = lambda t: c.request_rate(service, t)
    elif "memory_working_set" in query:
        read = lambda t: c.memory_mb(service, t)
    elif "cpu_usage" in query:
        read = lambda t: c.cpu_cores(service, t)
    elif "restarts_total" in query:
        read = lambda t: float(len(c.deaths(service, t)))
    else:
        return []

    now = c.clock()
    values, t = [], max(start, now - HISTORY_S)
    while t <= min(end, now):
        values.append([round(t, 3), f"{read(t):.4f}"])
        t += step
    return [{"metric": {}, "values": values}] if values else []


# ---------------------------------------------------------------------------
# Jaeger
# ---------------------------------------------------------------------------

# Entry point -> the calls the frontend makes for it, in order.
ROUTES: Dict[str, List[str]] = {
    "GET /product/{id}": ["productcatalogservice", "currencyservice", "cartservice", "recommendationservice", "adservice"],
    "GET /cart": ["cartservice", "productcatalogservice", "currencyservice", "shippingservice", "recommendationservice"],
    "POST /cart/checkout": ["checkoutservice", "recommendationservice", "currencyservice"],
}
REFUSED = 'code = Unavailable desc = connection error: desc = "transport: Error while dialing: dial tcp {addr}: connect: connection refused"'


def refused_message(c: Cluster, edge: Edge, t: float) -> str:
    port = SERVICES[edge.callee].port
    if c.wrong_address(edge, t) > 0.5:
        port = int(next(f.value for f in c.faults if f.env == edge.env and f.service == edge.caller).rsplit(":", 1)[1])
    return "rpc error: " + REFUSED.format(addr=f"{c.cluster_ip(edge.callee)}:{port}")


def _reachable(service: str) -> set:
    out, todo = set(), [service]
    while todo:
        s = todo.pop()
        if s not in out:
            out.add(s)
            todo += [e.callee for e in calls_from(s)]
    return out


class _Trace:
    def __init__(self, c: Cluster, trace_id: str, at: float) -> None:
        self.c, self.id, self.at = c, trace_id, at
        self.spans: List[Dict[str, Any]] = []

    def _span(self, service: str, op: str, parent: Optional[str], start_us: int) -> Dict[str, Any]:
        sid = f"{int(noise(self.id, len(self.spans)) * (1 << 48)):016x}"
        span = {
            "traceID": self.id, "spanID": sid, "operationName": op, "processID": service, "startTime": start_us, "duration": 0,
            "references": [{"refType": "CHILD_OF", "traceID": self.id, "spanID": parent}] if parent else [], "tags": [],
        }
        self.spans.append(span)
        return span

    def _fail(self, span: Dict[str, Any], message: str) -> None:
        span["tags"] += [{"key": "error", "type": "bool", "value": True}, {"key": "otel.status_description", "type": "string", "value": message}]

    def visit(self, service: str, op: str, parent: Optional[str], start_us: int, only: Optional[List[str]] = None) -> Tuple[int, Optional[str]]:
        """Add this request's spans. Returns (duration in us, error message or None)."""
        c, t = self.c, self.at
        span = self._span(service, op, parent, start_us)
        own_ms = SERVICES[service].latency_ms * (0.35 + 0.7 * noise(self.id, service, op))
        for f in c.faults:
            if f.service == service and f.kind == "latency":
                own_ms += f.added_ms * f.strength(t) * (0.7 + 0.35 * noise(self.id, service, "slow"))
        cursor = start_us + int(own_ms * 600)
        error: Optional[str] = None

        edges = calls_from(service)
        if only is not None:
            edges = [next(e for e in edges if e.callee == name) for name in only]
        for e in edges:
            cut_off = noise(self.id, e.caller, e.callee) < max(c.wrong_address(e, t), c.down_share(e.callee, t))
            if cut_off:
                call = self._span(service, e.rpc, span["spanID"], cursor)  # the caller's side: the callee never saw it
                call["duration"] = int(3000 + 9000 * noise(self.id, e.callee, "refused"))
                message: Optional[str] = refused_message(c, e, t)
                self._fail(call, message)
                spent = call["duration"]
            else:
                spent, message = self.visit(e.callee, e.rpc, span["spanID"], cursor)
            cursor += spent + 200
            if message and e.failure_share > 0:
                error = f"rpc error: code = Internal desc = {e.rpc.split('/')[-1]} failed: {message}"
                break  # the request is abandoned, so later calls never happen
        span["duration"] = cursor - start_us + int(own_ms * 400)
        if error:
            self._fail(span, error[:400])
        return span["duration"], error


def jaeger_traces(c: Cluster, service: str, start: float, end: float, limit: int) -> List[Dict[str, Any]]:
    """The most recent traces in the window that contain the service, newest first."""
    out: List[Dict[str, Any]] = []
    if service in recorded.RUNS:
        return recorded.traces(service, start, min(end, c.clock()), limit)
    if service not in SERVICES:
        return out
    routes = [r for r, callees in ROUTES.items() if service == "frontend" or any(service in _reachable(x) for x in callees)]
    slot = int(min(end, c.clock() - 2) // 9)
    while len(out) < limit and slot * 9 >= max(start, c.clock() - HISTORY_S):
        at = slot * 9 + 8 * noise("trace", slot)
        route = routes[int(noise("route", slot) * len(routes))]
        trace = _Trace(c, f"{int(noise('id', slot) * (1 << 48)):016x}{slot:016x}", at)
        trace.visit("frontend", route, None, int(at * 1e6), ROUTES[route])
        if any(s["processID"] == service for s in trace.spans):
            used = {s["processID"] for s in trace.spans}
            out.append({"traceID": trace.id, "spans": trace.spans, "processes": {s: {"serviceName": s, "tags": []} for s in used}})
        slot -= 1
    return out


def jaeger_dependencies() -> List[Dict[str, Any]]:
    return [{"parent": e.caller, "child": e.callee, "callCount": int(SERVICES[e.caller].rps * 3600)} for e in EDGES]


# ---------------------------------------------------------------------------
# Logs
# ---------------------------------------------------------------------------


def _format(service: str, level: str, message: str, t: float, **extra: Any) -> str:
    style = SERVICES[service].log
    if style in ("go", "python"):
        return json.dumps({"severity": level, "message": message, "service": service, **extra})
    if style == "node":
        return json.dumps({"level": {"error": 50, "warning": 40}.get(level, 30), "name": f"{service}-server", "msg": message, **extra})
    if style == "java":
        return f"{level.upper():5} hipstershop.AdService - {message}"
    if style == "dotnet":
        return f"{ {'error': 'fail', 'warning': 'warn'}.get(level, 'info') }: cartservice.services.CartService[0] {message}"
    return f"1:M * {message}"


ROUTINE = {
    "frontend": "request complete",
    "checkoutservice": "order placed",
    "productcatalogservice": "[GetProduct] served product",
    "currencyservice": "conversion request successful",
    "cartservice": "GetCartAsync called",
    "redis-cart": "Background saving terminated with success",
    "recommendationservice": "[Recv ListRecommendations] product_ids returned",
    "shippingservice": "[GetQuote] completed request",
    "paymentservice": "Transaction processed",
    "emailservice": "A request to send order confirmation email has been received",
    "adservice": "received ad request",
}
STARTED = {
    "go": "starting gRPC server on port {p}", "python": "listening on port: {p}", "node": "gRPC server started on port {p}",
    "java": "Ad Service started, listening on {p}", "dotnet": "Now listening on: http://[::]:{p}", "redis": "Ready to accept connections",
}
# Background noise that is there whether or not anything is wrong.
BACKGROUND = [
    ("frontend", "warning", "failed to retrieve ads: context deadline exceeded", 290),
    ("currencyservice", "warning", "Falling back to cached exchange rates: upstream feed returned an error", 410),
    ("emailservice", "warning", "template cache miss, retry succeeded after failed lookup", 530),
]


def log_lines(c: Cluster, service: str, start: float, end: float) -> Iterator[Tuple[float, str, str]]:
    """(time, pod, line) for one service, oldest first."""
    if service not in SERVICES:
        return
    svc = SERVICES[service]
    t = max(start, c.clock() - HISTORY_S)
    end = min(end, c.clock())
    out: List[Tuple[float, str, str]] = []

    slot = int(t // 10) + 1
    while slot * 10 <= end:
        at = slot * 10 + 4 * noise(service, "log", slot)
        pod = c.pod_at(service, at)
        if noise(service, "up", slot) >= c.down_share(service, at):
            extra = {"http.resp.took_ms": int(c.latency_ms(service, at) * (0.5 + 0.6 * noise(slot, "ms")))} if service == "frontend" else {}
            out.append((at, pod, _format(service, "info", ROUTINE[service], at, **extra)))
        for e in calls_from(service):
            broken = c.edge_failure(e, at)
            if broken > 0.05 and noise(service, e.callee, slot) < broken:
                cut_off = max(c.wrong_address(e, at), c.down_share(e.callee, at)) >= c.error_share(e.callee, at)
                cause = refused_message(c, e, at) if cut_off else "rpc error: code = Internal desc = upstream request failed"
                level = "error" if e.failure_share else "warning"
                out.append((at + 1.1, pod, _format(service, level, f"{e.rpc.split('/')[-1]} failed: {cause}", at)))
            elif e.latency_weight and c.latency_ms(e.callee, at) > 1500 and noise(e.callee, "dl", slot) < 0.2:
                out.append((at + 1.1, pod, _format(service, "warning", f"{e.rpc.split('/')[-1]} slow: context deadline exceeded", at)))
        slot += 1

    for name, level, message, period in BACKGROUND:
        if name == service:
            k = int(t // period) + 1
            while k * period <= end:
                out.append((k * period, c.pod_at(service, k * period), _format(service, level, message, k * period)))
                k += 1
    # A killed process writes nothing on the way out. All its own log shows is another start.
    boots = [d + (18 if c._fault("crash", service) else 6) for d in c.deaths(service, end)]
    boots += [r.created + 5 for r in c.revisions[service] if r.number > 1]
    for at in boots:
        if t <= at <= end:
            out.append((at, c.pod_at(service, at), _format(service, "info", STARTED[svc.log].format(p=svc.port), at)))
    yield from sorted(out)


def loki_query(c: Cluster, query: str, start: float, end: float, limit: int) -> List[Dict[str, Any]]:
    """Supports the selectors Exhibit and the baseline use: {app="x"}, {namespace="x"} and one |~ filter."""
    m = re.search(r'app="([^"]+)"', query)
    services = [m.group(1)] if m else (list(SERVICES) if f'namespace="{NAMESPACE}"' in query else [])
    keep = re.search(r'\|~\s*"((?:[^"\\]|\\.)*)"', query)
    pattern = re.compile(keep.group(1)) if keep else None
    if m and m.group(1) in recorded.RUNS:
        return recorded.logs(m.group(1), start, min(end, c.clock()), pattern, limit)

    found = [
        (at, service, pod, line)
        for service in services
        for at, pod, line in log_lines(c, service, start, end)
        if not pattern or pattern.search(line)
    ]
    found = sorted(found, reverse=True)[:limit]  # newest first, like Loki's default direction
    streams: Dict[Tuple[str, str], List[List[str]]] = {}
    for at, service, pod, line in found:
        streams.setdefault((service, pod), []).append([str(int(at * 1e9)), line])
    return [{"stream": {"app": s, "pod": p, "namespace": NAMESPACE}, "values": v} for (s, p), v in streams.items()]


# ---------------------------------------------------------------------------
# Kubernetes API objects
# ---------------------------------------------------------------------------


def _meta(name: str, created: float, **extra: Any) -> Dict[str, Any]:
    return {"name": name, "namespace": NAMESPACE, "creationTimestamp": iso(created), **extra}


def _template(service: str, rev: Any) -> Dict[str, Any]:
    return {
        "metadata": {"labels": {"app": service}},
        "spec": {
            "containers": [
                {
                    "name": "server",
                    "image": rev.image,
                    "env": [{"name": k, "value": v} for k, v in rev.env.items()],
                    "resources": {"limits": {"cpu": "200m", "memory": f"{rev.limit_mb}Mi"}},
                }
            ]
        },
    }


def deployments(c: Cluster) -> Dict[str, Any]:
    items = [
        {
            "metadata": _meta(s, c.booted, labels={"app": s}),
            "spec": {"replicas": c.replicas[s], "selector": {"matchLabels": {"app": s}}, "template": _template(s, c.current(s))},
            "status": {},
        }
        for s in SERVICES
    ]
    return {"kind": "DeploymentList", "apiVersion": "apps/v1", "metadata": {}, "items": items}


def replicasets(c: Cluster) -> Dict[str, Any]:
    items = []
    for s, revisions in c.revisions.items():
        for rev in revisions:
            current = rev is revisions[-1]
            items.append(
                {
                    "metadata": _meta(
                        c.replicaset(s, rev), rev.created, labels={"app": s},
                        annotations={"deployment.kubernetes.io/revision": str(rev.number)},
                        ownerReferences=[{"apiVersion": "apps/v1", "kind": "Deployment", "name": s, "uid": s}],
                    ),
                    "spec": {"replicas": c.replicas[s] if current else 0, "selector": {"matchLabels": {"app": s}}, "template": _template(s, rev)},
                    "status": {"replicas": c.replicas[s] if current else 0},
                }
            )
    return {"kind": "ReplicaSetList", "apiVersion": "apps/v1", "metadata": {}, "items": items}


def pods(c: Cluster, app: Optional[str] = None) -> Dict[str, Any]:
    now, items = c.clock(), []
    for s in SERVICES:
        if app and s != app:
            continue
        deaths = c.deaths(s, now)
        oom = c._fault("oom", s) is not None
        status: Dict[str, Any] = {
            "name": "server", "image": c.current(s).image, "imageID": "", "ready": c.down_share(s, now) < 0.5,
            "restartCount": len(deaths), "state": {"running": {"startedAt": iso(deaths[-1] + 6 if deaths else c.current(s).created)}}, "lastState": {},
        }
        if deaths:
            status["lastState"] = {
                "terminated": {
                    "exitCode": 137 if oom else 2, "reason": "OOMKilled" if oom else "Error",
                    "startedAt": iso(deaths[-1] - (OOM_PERIOD_S if oom else CRASH_PERIOD_S) + 6), "finishedAt": iso(deaths[-1]),
                }
            }
        items.append(
            {
                "metadata": _meta(c.pod(s), c.current(s).created, labels={"app": s}),
                "spec": {"containers": _template(s, c.current(s))["spec"]["containers"]},
                "status": {"phase": "Running", "containerStatuses": [status]},
            }
        )
    return {"kind": "PodList", "apiVersion": "v1", "metadata": {}, "items": items}


def events(c: Cluster) -> Dict[str, Any]:
    now, items = c.clock(), []

    def add(at: float, kind: str, name: str, typ: str, reason: str, message: str, count: int = 1) -> None:
        if at <= now:
            items.append(
                {
                    "metadata": _meta(f"{name}.{int(at):x}{len(items):x}", at), "type": typ, "reason": reason, "message": message, "count": count,
                    "involvedObject": {"kind": kind, "name": name, "namespace": NAMESPACE}, "firstTimestamp": iso(at), "lastTimestamp": iso(at),
                }
            )

    for s, revisions in c.revisions.items():
        for prev, rev in zip(revisions, revisions[1:]):
            add(rev.created, "Deployment", s, "Normal", "ScalingReplicaSet", f"Scaled up replica set {c.replicaset(s, rev)} to 1")
            add(rev.created + 2, "Pod", c.pod(s, rev), "Normal", "Started", "Started container server")
            add(rev.created + 9, "Deployment", s, "Normal", "ScalingReplicaSet", f"Scaled down replica set {c.replicaset(s, prev)} to 0")
        deaths = c.deaths(s, now)
        if deaths:
            pod = c.pod(s)
            if len(deaths) > 1:
                add(deaths[-1] + 3, "Pod", pod, "Warning", "BackOff", f"Back-off restarting failed container server in pod {pod}", len(deaths) - 1)
            add(deaths[-1] + 1, "Pod", pod, "Warning", "Unhealthy", f'Readiness probe failed: timeout: failed to connect service ":{SERVICES[s].port}" within 1s', len(deaths))
            add(deaths[-1] + 6, "Pod", pod, "Normal", "Started", "Started container server", len(deaths))
    # An unrelated blip that is always there.
    blip = now - 11 * 60 - now % 60
    add(blip, "Pod", c.pod("shippingservice"), "Warning", "Unhealthy", "Readiness probe failed: timeout: health rpc did not complete within 1s")
    return {"kind": "EventList", "apiVersion": "v1", "metadata": {}, "items": items}
