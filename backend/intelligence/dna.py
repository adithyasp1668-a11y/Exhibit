"""Independent checks. Each rule describes an observation, never an injected label."""

from itertools import combinations

import networkx as nx

from .models import Cell, Sensitivity, dt

# source, unit, expected cause on positive, cost, mutually inconsistent causes
RULES = {
    "journal_ready": ("journal", "bool", "unavailable", 1, set()),
    "journal_endpoint_mismatch": ("journal", "bool", "bad_endpoint", 1, set()),
    "journal_completed_duration": (
        "journal",
        "ms",
        "latency",
        1,
        {"unavailable", "operation_rejected"},
    ),
    "request_failed": ("journal", "bool", None, 1, set()),
    "ready": ("kubernetes", "bool", "unavailable", 1, set()),
    "endpoint_mismatch": ("kubernetes", "bool", "bad_endpoint", 2, set()),
    "server_rejected": ("jaeger", "bool", "operation_rejected", 2, {"unavailable"}),
    "rejected_before_dispatch": (
        "journal",
        "bool",
        "operation_rejected",
        1,
        {"unavailable"},
    ),
    "rejection_log": ("loki", "bool", "operation_rejected", 2, {"unavailable"}),
    "server_duration": ("jaeger", "ms", "latency", 2, {"unavailable"}),
    "p95": ("prometheus", "ms", "latency", 1, set()),
    "errors": ("prometheus", "count", None, 1, set()),
    "rpc_error": ("jaeger", "bool", None, 2, set()),
    "log_error": ("loki", "bool", None, 2, set()),
    "restarts": ("kubernetes", "count", None, 1, set()),
    "events": ("kubernetes", "count", None, 2, set()),
}


def validate(job, rows):
    ids = set()
    for r in rows:
        if r.evidence_id in ids or (
            r.incident_id,
            r.evidence_version,
            r.window_start,
            r.window_end,
        ) != (job.incident_id, job.evidence_version, job.window_start, job.window_end):
            raise ValueError("duplicate or foreign evidence")
        ids.add(r.evidence_id)
        dt(r.received_at)
        if r.observed_at:
            dt(r.observed_at)
            if not job.window_start <= r.observed_at < job.window_end:
                raise ValueError("outside window")
        if r.query not in RULES or RULES[r.query][0] != r.source:
            raise ValueError("source mismatch")
        if r.status != "ok":
            continue
        if (
            not r.observed_at
            or r.unit != RULES[r.query][1]
            or r.value is None
            or not r.source_ref
        ):
            raise ValueError("incomplete observation")
        if (
            r.unit == "bool"
            and r.value not in (0, 1)
            or r.unit == "count"
            and type(r.value) != int
        ):
            raise ValueError("predicate domain")
        if r.query.startswith("journal_"):
            permitted = {
                "journal_ready": {"paymentservice"},
                "journal_endpoint_mismatch": {"checkoutservice"},
                "journal_completed_duration": {"shippingservice", "paymentservice"},
            }
            if not r.trace_id or not r.span_id or r.service not in permitted[r.query]:
                raise ValueError("Invalid scoped journal measurement")
        if r.source == "jaeger" and not (r.span_id and r.trace_id):
            raise ValueError("missing span")
        if r.query in (
            "server_rejected",
            "rejected_before_dispatch",
            "rejection_log",
        ) and (r.service != "shippingservice" or not r.trace_id):
            raise ValueError("unlinked rejection")
    if not set(job.evidence_ids) <= ids:
        raise ValueError("missing snapshot IDs")


def verdict(h, r, limits):
    if r.status != "ok":
        return "unknown"
    if h.service != r.service:
        return "neutral"
    _, unit, target, _, exclusive = RULES[r.query]
    if not target:
        return "neutral"
    if unit == "ms":
        if r.service not in limits:
            return "unknown"
        if r.value > limits[r.service] and h.fault_type in exclusive:
            return "contradicts"
        return (
            "supports"
            if h.fault_type == target and r.value > limits[r.service]
            else "neutral"
        )
    positive = r.value == int(r.query not in ("ready", "journal_ready"))
    if positive and h.fault_type in exclusive:
        return "contradicts"
    if h.fault_type != target:
        return "neutral"
    return "supports" if positive else "contradicts"


def analyze(hs, rows, limits):
    matrix = [
        Cell(
            hypothesis_id=h.hypothesis_id,
            evidence_id=r.evidence_id,
            verdict=verdict(h, r, limits),
            predicate=f"{r.service}.{r.query}={r.value} {r.unit}"
            + (f" threshold={limits.get(r.service)}" if r.unit == "ms" else ""),
        )
        for h in hs
        for r in rows
    ]
    marks = {
        h.hypothesis_id: {
            c.evidence_id: c.verdict
            for c in matrix
            if c.hypothesis_id == h.hypothesis_id
        }
        for h in hs
    }
    pairs = set(combinations(marks, 2))
    cover = {}
    for r in rows:
        mask = frozenset(
            (a, b)
            for a, b in pairs
            if {marks[a][r.evidence_id], marks[b][r.evidence_id]}
            == {"supports", "contradicts"}
        )
        if mask:
            cover.setdefault(mask, r.evidence_id)
    possible = set().union(*cover)
    # Three hypotheses imply at most seven distinct nonempty masks.
    critical = next(
        [cover[m] for m in subset]
        for n in range(len(cover) + 1)
        for subset in combinations(cover, n)
        if set().union(*subset) == possible
    )
    eligible = [
        k
        for k, v in marks.items()
        if "supports" in v.values() and "contradicts" not in v.values()
    ]
    lead = eligible[0] if len(eligible) == 1 and possible == pairs else None
    if lead and not critical:
        critical = [next(i for i, v in marks[lead].items() if v == "supports")]
    missing = {}
    for a, b in pairs - possible:
        x, y = [next(h for h in hs if h.hypothesis_id == k) for k in (a, b)]
        for q, (_, _, target, cost, exclusive) in RULES.items():
            if q.startswith("journal_"):
                continue
            if target == "operation_rejected" and x.service != "shippingservice":
                continue
            if target == "latency" and x.service not in limits:
                continue
            if x.service == y.service and (
                (x.fault_type == target and y.fault_type in exclusive)
                or (y.fault_type == target and x.fault_type in exclusive)
            ):
                key = x.service + "/" + q
                if not any(
                    r.service == x.service and r.query == q and r.status == "ok"
                    for r in rows
                ):
                    missing[key] = missing.get(key, 0) + 1 / cost
    return lead, critical, matrix, sorted(missing, key=lambda k: (-missing[k], k))


def sensitivity(hs, rows, limits, lead, critical):
    result = []
    for key in critical + sorted({r.source for r in rows}):
        source = key not in critical
        after = analyze(
            hs,
            [r for r in rows if (r.source if source else r.evidence_id) != key],
            limits,
        )[0]
        result.append(
            Sensitivity(
                omitted_source=key if source else None,
                omitted_evidence_id=None if source else key,
                lead_id=after,
                outcome="inconclusive"
                if not after or not lead
                else "stable"
                if after == lead
                else "changed",
            )
        )
    return result


def propagation(spans, service):
    """Caller -> callee. Return observed failed paths per trace, not causal claims."""
    graphs = {}
    for s in spans:
        graphs.setdefault(s["trace_id"], nx.DiGraph()).add_node(s["span_id"], **s)
    paths = []
    for trace, g in graphs.items():
        for node, d in g.nodes.data():
            if d["parent_span_id"] in g:
                g.add_edge(d["parent_span_id"], node)
        if not nx.is_directed_acyclic_graph(g):
            raise ValueError("cyclic trace")
        for n, d in g.nodes.data():
            if d["service"] == service and d["status"] == "error":
                path = [n]
                while g.in_degree(path[-1]):
                    parent = next(g.predecessors(path[-1]))
                    if g.nodes[parent]["status"] != "error":
                        break
                    path.append(parent)
                paths.append(
                    dict(
                        trace_id=trace,
                        services=[g.nodes[p]["service"] for p in path],
                        evidence_ids=[g.nodes[p]["evidence_id"] for p in path],
                    )
                )
    return paths
