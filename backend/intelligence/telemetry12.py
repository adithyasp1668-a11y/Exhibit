"""M3 read-only integration checks. Return only normalized fields."""

import asyncio
import json
import math
import os
import re
from datetime import timedelta

import httpx
import networkx as nx

from .models import dt, stamp

SERVICES = ("checkoutservice", "paymentservice", "shippingservice")
KEYS = {
    "prometheus": "PROMETHEUS_URL",
    "loki": "LOKI_URL",
    "jaeger": "JAEGER_URL",
    "adapter": "LAB_ADAPTER_URL",
}


def config():
    result = {}
    for key in KEYS.values():
        url = os.getenv(key, "")
        match = re.fullmatch(
            r"https?://(?:127\.0\.0\.1|localhost|\[::1\]):([1-9][0-9]{0,4})/?", url
        )
        result[key] = (
            "missing"
            if not url
            else "configured"
            if match and int(match[1]) <= 65535
            else "invalid"
        )
    result["LAB_READ_TOKEN"] = (
        "configured" if os.getenv("LAB_READ_TOKEN", "").strip() else "missing"
    )
    return result


def lineage(data, trace, start, end):
    graph = nx.DiGraph()
    for group in data["data"]:
        for sp in group["spans"]:
            if sp["traceID"] != trace:
                raise ValueError("scope")
            sid = sp["spanID"]
            if not re.fullmatch("[0-9a-f]{16}", sid) or sid in graph:
                raise ValueError("span")
            if not start <= sp["startTime"] / 1e6 < end:
                continue
            parents = [
                r["spanID"]
                for r in sp["references"]
                if r["refType"] == "CHILD_OF" and r["traceID"] == trace
            ]
            if len(parents) > 1 or any(
                not re.fullmatch("[0-9a-f]{16}", p) for p in parents
            ):
                raise ValueError("parents")
            tags = {t["key"]: t["value"] for t in sp["tags"]}
            svc = group["processes"][sp["processID"]]["serviceName"]
            op = sp["operationName"].split("/")[-1]
            ms = sp["duration"] / 1000
            if not 0 <= ms < 1e9:
                raise ValueError("duration")
            graph.add_node(
                sid,
                service=svc if svc in SERVICES else "other",
                operation=op
                if op in ("Charge", "GetQuote", "PlaceOrder", "ShipOrder")
                else "other",
                server=tags.get("span.kind") == "server",
                parent=next(iter(parents), None),
                ms=ms,
            )
    for sid, d in graph.nodes.data():
        if d["parent"] in graph:
            graph.add_edge(d["parent"], sid)
    if not nx.is_directed_acyclic_graph(graph):
        raise ValueError("cycle")
    links = []
    for sid, d in graph.nodes.data():
        if (
            d["server"]
            and d["service"] == "checkoutservice"
            and d["operation"] == "PlaceOrder"
        ):
            descendants = nx.descendants(graph, sid)
            for target in sorted(descendants):
                child = graph.nodes[target]
                if child["server"] and (child["service"], child["operation"]) in {
                    ("paymentservice", "Charge"),
                    ("shippingservice", "GetQuote"),
                    ("shippingservice", "ShipOrder"),
                }:
                    links.append(
                        dict(
                            service=child["service"],
                            operation=child["operation"],
                            path=nx.shortest_path(graph, sid, target),
                        )
                    )
            if {x["service"] for x in links if x["path"][0] == sid} == set(
                SERVICES[1:]
            ):
                break
    complete = any(
        {x["service"] for x in links if x["path"][0] == k} == set(SERVICES[1:])
        for k in {x["path"][0] for x in links}
    )
    return dict(
        status="observed" if complete else "partial" if graph else "empty",
        links=links,
        spans=[dict(span_id=k, **v) for k, v in graph.nodes.data()],
    )


async def collect(trace, end, transport=None):
    if not re.fullmatch("[0-9a-f]{32}", trace) or int(trace, 16) == 0:
        raise ValueError("Expected a nonzero 32-character lowercase hex trace ID")
    start = end - timedelta(minutes=5)
    a, b = start.timestamp(), end.timestamp()
    settings = config()
    checks = {}
    async with httpx.AsyncClient(
        timeout=5, trust_env=False, follow_redirects=False, transport=transport
    ) as client:

        async def get(src, path, params):
            headers = {}
            if src == "adapter":
                headers["Authorization"] = "Bearer " + os.environ["LAB_READ_TOKEN"]
            async with client.stream(
                "GET",
                os.environ[KEYS[src]].rstrip("/") + path,
                params=params,
                headers=headers,
            ) as res:
                res.raise_for_status()
                body = bytearray()
                async for chunk in res.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 4_000_000:
                        raise ValueError("oversize")
                return json.loads(body)

        async def query(src, s, kind):
            if src == "jaeger":
                return lineage(await get(src, "/api/traces/" + trace, {}), trace, a, b)
            if src == "prometheus":
                labels = 'service="' + s + '",namespace="boutique"'
                expr = (
                    "sum(increase(exibit_requests_total{" + labels + "}[5m]))"
                    if kind == "requests"
                    else "histogram_quantile(0.95,sum by(le)(rate(exibit_request_duration_seconds_bucket{"
                    + labels
                    + "}[5m]))) * 1000"
                )
                response = await get(
                    src, "/api/v1/query", dict(query=expr, time=b - 0.001)
                )
                if response["status"] != "success":
                    raise ValueError()
                rows = response["data"]["result"]
                if not rows:
                    return dict(status="empty")
                if len(rows) != 1:
                    raise ValueError()
                t, v = rows[0]["value"]
                v = float(v)
                if not math.isfinite(v):
                    return dict(status="empty")
                if v < 0 or not a <= t < b:
                    raise ValueError()
                return dict(
                    status="inactive" if kind == "requests" and not v else "observed",
                    value=v,
                )
            if src == "loki":
                expr = (
                    '{environment="exibit-lab",namespace="boutique",service="'
                    + s
                    + '"} | json | trace_id="'
                    + trace
                    + '"'
                )
                response = await get(
                    src,
                    "/loki/api/v1/query_range",
                    dict(
                        query=expr,
                        start=int(a * 1000) * 1000000,
                        end=int(b * 1000) * 1000000 - 1,
                        limit=100,
                    ),
                )
                if response["status"] != "success":
                    raise ValueError()
                n = 0
                for group in response["data"]["result"]:
                    if group["stream"].get("service") != s:
                        raise ValueError()
                    for ns, line, *_ in group["values"]:
                        row = json.loads(line)
                        if (
                            row.get("trace_id") == trace
                            and a <= int(ns) / 1e9 < b
                            and all(
                                row.get(k)
                                for k in (
                                    "operation",
                                    "severity",
                                    "outcome",
                                    "transaction_id",
                                )
                            )
                        ):
                            n += 1
                return dict(status="observed" if n else "empty", matched=n)
            resp = await get(
                src,
                "/observations",
                dict(
                    service=s,
                    kind=kind,
                    window_start=stamp(start),
                    window_end=stamp(end),
                ),
            )
            items = resp["items"]
            valid = []
            for item in items:
                if item["service"] != s or item["kind"] != kind:
                    raise ValueError()
                if item.get("status", "ok") != "ok":
                    continue
                t = dt(item["observed_at"])
                v = item["value"]
                if (
                    not start <= t < end
                    or type(v) != int
                    or v < 0
                    or (kind in ("readiness", "config_diff") and v > 1)
                ):
                    raise ValueError()
                valid.append((t, v))
            if not valid:
                return dict(status="empty" if not items else "unavailable")
            t, v = max(valid, key=lambda p: p[0])
            return dict(
                status="stale" if (end - t).total_seconds() > 60 else "observed",
                value=v,
                observed_at=stamp(t),
            )

        async def one(src, s, kind):
            key = "/".join((src, s, kind))
            if settings[KEYS[src]] != "configured" or (
                src == "adapter" and settings["LAB_READ_TOKEN"] != "configured"
            ):
                checks[key] = dict(status="unconfigured")
                return
            try:
                checks[key] = await asyncio.wait_for(query(src, s, kind), 10)
            except httpx.HTTPStatusError as exc:
                checks[key] = dict(status="http_error", code=exc.response.status_code)
            except (httpx.HTTPError, TimeoutError):
                checks[key] = dict(status="unreachable")
            except (
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                OverflowError,
                IndexError,
            ):
                checks[key] = dict(status="invalid_response")

        tasks = [one("jaeger", "checkoutservice", "lineage")]
        for s in SERVICES:
            for src, kinds in [
                ("prometheus", ("requests", "p95_ms")),
                ("loki", ("trace_logs",)),
                ("adapter", ("readiness", "events", "restarts", "config_diff")),
            ]:
                tasks.extend(one(src, s, k) for k in kinds)
        await asyncio.gather(*tasks)
    return dict(
        window_start=stamp(start), window_end=stamp(end), trace_id=trace, checks=checks
    )
