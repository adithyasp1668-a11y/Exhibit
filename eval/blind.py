"""Blind, offline simulator rehearsal. Run python -m eval.blind with no network or API key."""
import argparse
import json
import random
from datetime import datetime, timezone

from simulator.app import load_scenarios
from simulator.model import Cluster, SERVICES
from simulator.telemetry import jaeger_traces

NOW = datetime(2026, 12, 13, 12, tzinfo=timezone.utc).timestamp()


def cases():
    pool = [(s["simulate"], s["ground_truth"], "standard") for s in load_scenarios().values()]
    for service, delay, kind in [
        ("shippingservice", 1150, "held-out"),
        ("productcatalogservice", 510, "conflicting"),
        ("currencyservice", 670, "missing-traces"),
        ("recommendationservice", 920, "misleading"),
    ]:
        spec = dict(kind="latency", service=service, added_ms=delay)
        if kind == "misleading":
            spec["decoys"] = [dict(service="frontend", minutes_before=2, env={"LOG_LEVEL":"debug"})]
        pool.append((spec, dict(service=service, cause_type="latency"), kind))
    pool.append((None, None, "healthy"))
    return pool


def observe(spec, mode):
    """Build a fresh cluster each time. Only observations are returned to the reviewer."""
    cluster = Cluster(clock=lambda: NOW)
    if spec:
        cluster.inject(spec, 240)
    metrics, changes = {}, []
    for service in sorted(SERVICES):
        revisions = cluster.revisions[service]
        for old, new in zip(revisions, revisions[1:]):
            for key, value in new.env.items():
                if old.env.get(key) != value:
                    changes.append([service, key, old.env.get(key), value])
        metrics[service] = {
            "p95_ms_before": round(cluster.latency_ms(service,NOW-600),1),
            "p95_ms_now": round(cluster.latency_ms(service,NOW),1),
            "error_pct": round(100*cluster.error_share(service,NOW),1),
            "restarts": len(cluster.deaths(service,NOW)),
            "peak_memory_pct": round(max(100*cluster.memory_mb(service,NOW-i)/cluster.limit_mb(service,NOW-i)
                                          for i in range(0,240,5)),1),
        }
    if mode == "conflicting":
        # Synthesise a stale metric in the current slot while preserving independent spans.
        metrics["productcatalogservice"]["p95_ms_now"] = metrics["productcatalogservice"]["p95_ms_before"]
    traces = None
    if mode != "missing-traces":
        traces = {}
        for trace in jaeger_traces(cluster,"frontend",NOW-180,NOW,20):
            for span in trace["spans"]:
                name = span["processID"]
                traces[name] = max(traces.get(name,0),round(span["duration"]/1000,1))
    return {"source":"synthetic exercise", "metrics":metrics, "rollouts":changes, "max_span_ms":traces}


def rehearse(seed=None, ask=input, show=print):
    pool = cases()
    random.Random(seed).shuffle(pool)
    for index, (spec, truth, mode) in enumerate(pool, 1):
        show(json.dumps(observe(spec,mode),indent=2))
        guess = ask(f"Case {index}. Enter service and fault type, healthy, unsure or quit: ").strip()
        if guess.lower() == "quit":
            return
        if not guess:
            raise ValueError("A prediction or explicit abstention is required before reveal")
        expected = f"{truth['service']} {truth['cause_type']}" if truth else "healthy"
        show(f"Reveal · {mode} · {expected} · " + ("match" if guess.lower() == expected else "miss or abstention"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int)
    rehearse(parser.parse_args().seed)
