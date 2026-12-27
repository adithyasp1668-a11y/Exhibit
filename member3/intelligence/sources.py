"""Fixed lab endpoints only. Snapshot writer supplied by M2 returns an Evidence."""

import json
import math
import os
from datetime import UTC, datetime, timedelta

import httpx
from pydantic import TypeAdapter

from .dna import RULES, validate
from .models import Evidence, Name, Span, Trace, dt, stamp


def instant(seconds):
    return stamp(datetime.fromtimestamp(seconds, UTC))


class Lab:
    def __init__(self, job, writer, progress, services, traces):
        self.job, self.writer, self.progress = job, writer, progress
        self.services = {TypeAdapter(Name).validate_python(s) for s in services}
        self.traces = {TypeAdapter(Trace).validate_python(t) for t in traces}
        self.spans = []

    async def read(self, service, query):
        if (
            service not in self.services
            or query not in RULES
            or query == "rejected_before_dispatch"
        ):
            raise ValueError("outside scope")
        source, unit, *_ = RULES[query]
        j = self.job
        step = service + "/" + query

        async def event(status, ids):
            await self.progress(
                dict(step=step, status=status, observed_at=stamp(), evidence_ids=ids)
            )

        await event("running", [])
        try:
            async with httpx.AsyncClient(timeout=4, trust_env=False) as client:
                data = await self._query(client, source, service, query)
        except (
            httpx.HTTPError,
            KeyError,
            IndexError,
            ValueError,
            TypeError,
            OverflowError,
        ):
            data = None
        status = "unavailable" if data is None else "empty" if not data else "ok"
        rows = []
        for item in (data or [{}])[:12]:
            span = item.pop("span", None)
            draft = dict(
                incident_id=j.incident_id,
                evidence_version=j.evidence_version,
                source=source,
                service=service,
                namespace="boutique",
                query=query,
                window_start=j.window_start,
                window_end=j.window_end,
                observed_at=None,
                received_at=stamp(),
                status=status,
                value=None,
                unit=unit,
                excerpt=query,
                source_ref=step,
                trace_id=None,
                span_id=None,
            )
            draft.update(item)
            # Reject malformed readings before handing data to storage.
            trial = Evidence(
                evidence_id="00000000-0000-0000-0000-000000000000", **draft
            )
            validate(j.model_copy(update={"evidence_ids": []}), [trial])
            row = await self.writer(draft.copy())
            if row.model_dump(exclude={"evidence_id"}) != draft:
                raise ValueError("snapshot changed")
            rows.append(row)
            if span:
                self.spans.append(dict(**span, evidence_id=row.evidence_id))
        await event(status, [r.evidence_id for r in rows])
        return rows

    async def _query(self, c, src, s, q):
        j = self.job
        start, end = dt(j.window_start).timestamp(), dt(j.window_end).timestamp()

        async def get(key, path, params, headers=None):
            resp = await c.get(
                os.environ[key].rstrip("/") + path, params=params, headers=headers
            )
            resp.raise_for_status()
            return resp.json()

        def item(t, v, **kw):
            return dict(observed_at=t, value=v, **kw)

        result = []
        if src == "prometheus":
            labels = f'service="{s}",namespace="boutique"'
            expr = (
                "sum(increase(exibit_requests_total{"
                + labels
                + ',outcome=~"ERROR|error"}[5m]))'
                if q == "errors"
                else "histogram_quantile(0.95,sum by(le)(rate(exibit_request_duration_seconds_bucket{"
                + labels
                + "}[5m]))) * 1000"
            )
            values = (
                await get(
                    "PROMETHEUS_URL",
                    "/api/v1/query",
                    dict(query=expr, time=end - 0.001),
                )
            )["data"]["result"]
            for row in values:
                t, v = row["value"]
                if math.isfinite(float(v)):
                    result.append(
                        item(
                            instant(t),
                            round(float(v)) if q == "errors" else float(v),
                            source_ref=expr,
                        )
                    )
        elif src == "loki":
            expr = '{namespace="boutique",service="'+s+'"}'
            if self.traces:
                expr += ' |~ "' + "|".join(sorted(self.traces)) + '"'
            for stream in (
                await get(
                    "LOKI_URL",
                    "/loki/api/v1/query_range",
                    dict(
                        query=expr,
                        start=int(start * 1e9),
                        end=int(end * 1e9) - 1,
                        limit=250,
                    ),
                )
            )["data"]["result"]:
                for ns, line, *_ in stream["values"]:
                    d = (json.loads(line) if line.startswith("{") else
                         dict(field.split("=",1) for field in line.split() if "=" in field))
                    if d.get("trace_id") not in self.traces:
                        continue
                    if q == "rejection_log" and (
                        s != "shippingservice"
                        or d.get("operation") != "ShipOrder"
                        or d.get("outcome") != "rejected_before_dispatch"
                    ):
                        continue
                    if q == "log_error" and str(d.get("severity")).upper() != "ERROR":
                        continue
                    result.append(
                        item(
                            instant(int(ns) / 1e9),
                            1,
                            trace_id=d["trace_id"],
                            source_ref=expr + "@" + ns,
                        )
                    )
        elif src == "jaeger":
            for trace in sorted(self.traces):
                for data in (await get("JAEGER_URL", "/api/traces/" + trace, {}))[
                    "data"
                ]:
                    for sp in data["spans"]:
                        if (
                            sp["traceID"] != trace
                            or data["processes"][sp["processID"]]["serviceName"] != s
                        ):
                            continue
                        t = sp["startTime"] / 1e6
                        if not start <= t < end:
                            continue
                        tags = {a["key"]: a["value"] for a in sp["tags"]}
                        error = (
                            tags.get("error") is True
                            or tags.get("otel.status_code") == "ERROR"
                        )
                        server = tags.get("span.kind") == "server"
                        op = sp["operationName"].split("/")[-1]
                        if q == "server_rejected" and not (
                            s == "shippingservice"
                            and server
                            and error
                            and op == "ShipOrder"
                            and tags.get("exibit.outcome") == "rejected_before_dispatch"
                        ):
                            continue
                        if q == "server_duration" and not server:
                            continue
                        if q == "rpc_error" and not error:
                            continue
                        sid = sp["spanID"]
                        parent = next(
                            (
                                x["spanID"]
                                for x in sp["references"]
                                if x["refType"] == "CHILD_OF" and x["traceID"] == trace
                            ),
                            None,
                        )
                        span = dict(
                            trace_id=trace,
                            span_id=sid,
                            parent_span_id=TypeAdapter(Span | None).validate_python(
                                parent
                            ),
                            service=s,
                            operation=op
                            if op in ("Charge", "PlaceOrder", "GetQuote", "ShipOrder")
                            else "other",
                            started_at=instant(t),
                            duration_ms=sp["duration"] / 1000,
                            status="error" if error else "unknown",
                        )
                        result.append(
                            item(
                                instant(t),
                                span["duration_ms"] if q == "server_duration" else 1,
                                trace_id=trace,
                                span_id=sid,
                                source_ref=trace + "/" + sid,
                                span=span,
                            )
                        )
        else:
            kind = {"ready": "readiness", "endpoint_mismatch": "config_diff"}.get(q, q)
            if os.getenv("EXIBIT_LAB") == "1":
                d = await get("OBSERVATION_URL","/lab/v1/observations",
                              dict(service=s,kind=kind,window_start=j.window_start,window_end=j.window_end),
                              {"Authorization":"Bearer "+os.environ["OBSERVE_TOKEN"]})
                if (d["environment_id"],d["service"],d["kind"]) != ("exibit-lab",s,kind):
                    raise ValueError("scope")
                points = [(dt(x["observed_at"]),x) for x in d["items"]]
                points = sorted(((t,x) for t,x in points if start<=t.timestamp()<end),key=lambda p:p[0])
                if not points:
                    return []
                t,last = points[-1]
                if kind=="readiness":
                    value = int(last["value"]>0)
                elif kind=="events":
                    value = len(points)
                elif kind=="config_diff":
                    value = int(any(x["changed"] for _,x in points))
                else:
                    previous = {}
                    value = 0
                    for _,x in points:
                        value += max(0,int(x["value"]-previous.get(x["series"],x["value"])))
                        previous[x["series"]] = x["value"]
                return [item(stamp(t),value)]
            d = await get(
                "LAB_ADAPTER_URL",
                "/observations",
                dict(
                    service=s,
                    kind=kind,
                    window_start=j.window_start,
                    window_end=j.window_end,
                ),
                {"Authorization": "Bearer " + os.environ["LAB_READ_TOKEN"]},
            )
            for x in d["items"]:
                if x["service"] != s or x["kind"] != kind:
                    raise ValueError("scope")
                result.append(
                    item(x["observed_at"], x["value"], status=x.get("status", "ok"))
                )
        return result


def current_health(row, now):
    if row.status != "ok" or not row.observed_at:
        return "unknown"
    if now - dt(row.observed_at) > timedelta(seconds=60):
        return "stale"
    return (
        ("healthy" if row.value else "unavailable")
        if row.query == "ready"
        else "unknown"
    )
