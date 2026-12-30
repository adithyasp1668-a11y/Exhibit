"""Trace-scoped observed paths. Only parent links may supplement visible evidence."""

import networkx as nx

from .reliability import screen


def trace_paths(job, rows, limits, parents):
    result = screen(job, rows, limits)
    graph = nx.DiGraph()
    lookup = {}
    for r in rows:
        if r.source != "journal" or r.status != "ok" or not r.trace_id or not r.span_id:
            raise ValueError("Expected observed journal spans")
        key = (r.trace_id, r.span_id)
        if key not in graph:
            graph.add_node(
                key,
                service=r.service,
                source_ref=r.source_ref,
                observed=r.observed_at,
                ids=[],
                failed=None,
            )
        d = graph.nodes[key]
        if (r.service, r.source_ref, r.observed_at) != (
            d["service"],
            d["source_ref"],
            d["observed"],
        ):
            raise ValueError("Conflicting span identity")
        if r.query in {"request_failed", "rejected_before_dispatch"}:
            if d["failed"] is not None:
                raise ValueError("Repeated span outcome")
            d["failed"] = bool(r.value)
        d["ids"].append(r.evidence_id)
        lookup[r.evidence_id] = key
    if set(parents) != set(graph):
        raise ValueError("Parent map outside evidence scope")
    for key, p in parents.items():
        if graph.nodes[key]["failed"] is None:
            raise ValueError("Missing span outcome")
        if p is None:
            continue
        caller = (key[0], p)
        if caller not in graph:
            raise ValueError("Missing parent in trace")
        graph.add_edge(caller, key)
    if not nx.is_directed_acyclic_graph(graph):
        raise ValueError("Cyclic trace")
    nodes = [
        dict(
            trace_id=t,
            span_id=s,
            parent_span_id=parents[t, s],
            service=d["service"],
            failed=d["failed"],
            evidence_ids=d["ids"],
        )
        for (t, s), d in graph.nodes.data()
    ]
    paths = []
    if result["reason"] == "eligible":
        signal = result["signals"][0]
        for eid in signal["supports"]:
            node = lookup[eid]
            slow = signal["fault_type"] == "latency"
            if not slow and not graph.nodes[node]["failed"]:
                continue
            route = [node]
            while graph.in_degree(node):
                node = next(graph.predecessors(node))
                if not slow and not graph.nodes[node]["failed"]:
                    break
                route.append(node)
            kind = (
                "latency_context"
                if slow
                else "failed_chain"
                if len(route) > 1
                else "local_failure"
            )
            paths.append(
                dict(
                    kind=kind,
                    trace_id=node[0],
                    fault_type=signal["fault_type"],
                    support=eid,
                    services=[graph.nodes[k]["service"] for k in route],
                    span_ids=[s for t, s in route],
                    evidence_ids=[graph.nodes[k]["ids"] for k in route],
                )
            )
    return dict(reason=result["reason"], nodes=nodes, paths=paths)
