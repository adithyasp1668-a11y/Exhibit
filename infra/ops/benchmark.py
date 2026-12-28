"""Bounded passive sampling. Separate historical F08 timing from present monitoring coverage."""
import argparse
import json
import math
from pathlib import Path
from statistics import median
import time

from telemetry import ROOT, collect, complete, stamp, utc
from report import save


def timing(proof):
    events = proof["events"]
    if (proof["window_expired"] is not True or
            [e["event_type"] for e in events] != ["CHECKOUT_STARTED", "CART_VALIDATED", "PAYMENT_SUCCEEDED",
                                                   "SHIPPING_STARTED", "SHIPPING_REJECTED"] or
            any(e["transaction_id"] != proof["transaction_id"] or e["trace_id"] != proof["trace_id"]
                or e["sequence"] != index for index, e in enumerate(events, 1)) or
            events[-1]["dispatch_state"] != "rejected_before_dispatch" or
            proof["calls"]["ShipOrder"]["client_error"] is not True):
        raise ValueError("Not a verified F08 record")
    rows = proof["alert_window"]
    if (len(rows) != 2 or {r["status"] for r in rows} != {"firing", "resolved"} or
            len({(r["fingerprint"], r["started"]) for r in rows}) != 1):
        raise ValueError("Ambiguous alert window")
    times = {row["status"]: stamp(row["received"]) for row in rows}
    failure = stamp(events[-1]["observed_at"])
    detected = stamp(rows[0]["started"])
    if not failure <= detected <= times["firing"] <= times["resolved"] or detected-failure > 90:
        raise ValueError("Inconsistent timestamps")
    return {"journal_rejection_utc": utc(failure), "alert_start_utc": utc(detected),
            "rejection_to_alert_start_s": round(detected-failure, 3),
            "alert_start_to_receipt_s": round(times["firing"]-detected, 3),
            "rejection_to_receipt_s": round(times["firing"]-failure, 3)}


def summarize(name, values, total):
    observed = sorted(v for v in values if v is not None)
    return dict(measure=name, observed=len(observed), attempted=total,
                median=round(median(observed), 4) if observed else None,
                p95=observed[math.ceil(len(observed)*.95)-1] if len(observed) >= 20 else None,
                maximum=max(observed) if observed else None)


def sample():
    at, start = time.time(), time.monotonic()
    probes = collect(at)
    values = {r["metric"]: r["value"] for r in probes["metrics"]["rows"]}
    measurements = dict(cpu_cores=values.get("boutique_cpu_cores_1m"),
                        memory_MiB=values.get("boutique_memory_MiB"),
                        checkout_p95_ms=values.get("checkout_p95_ms_2m"),
                        collection_ms=round((time.monotonic()-start)*1000, 2))
    return {"at_utc": utc(at), "coverage": complete(probes), **measurements,
            **{name: item["state"] for name, item in probes.items()}}


def build(samples, historical):
    total = len(samples)
    good = sum(s["coverage"] for s in samples)
    measures = [summarize(name, [s[name] for s in samples], total)
                for name in ("cpu_cores", "memory_MiB", "checkout_p95_ms", "collection_ms")]
    coverage = []
    for name in ("targets", "metrics", "traces", "logs", "alerts"):
        states = [s[name] for s in samples]
        count = states.count("ok") + (states.count("empty") if name == "alerts" else 0)
        coverage.append(dict(source=name, usable=count, attempted=total, empty=states.count("empty"),
                             unavailable=states.count("unavailable"), partial=states.count("partial")))
    return dict(title="Monitoring benchmark", subtitle=f"{good}/{total} complete observations, "
                f'{samples[0]["at_utc"]} to {samples[-1]["at_utc"]}', complete=good == total,
                notes=["Passive sampling under existing traffic. Coverage describes these probes only. "
                       "Five-minute log and trace windows overlap. Empty alert history counts as a successful query.",
                       "CPU is a one-minute rate in cores. Memory is the working set of Boutique containers. "
                       "Checkout p95 is a two-minute histogram estimate. Collection time includes failed probes. "
                       "Summary p95 requires at least 20 readings and uses nearest rank.",
                       "Historical timing uses one saved F08 rejection and a matching shipping alert window. "
                       "Time correlation alone cannot attribute a service alert to an order. "
                       "This is independent of the current sampling run." if historical else
                       "Detection timing unavailable. No historical record supplied and no fault injected."],
                sections={"source_coverage": dict(state="ok" if good == total else "partial", rows=coverage),
                          "measurements": dict(state="ok" if all(m["observed"] == total for m in measures)
                                               else "partial", rows=measures),
                          "observations": dict(state="ok" if good == total else "partial", rows=samples),
                          "historical_F08_timing": dict(state="ok" if historical else "unavailable",
                                                       rows=[historical] if historical else [])})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=6)
    parser.add_argument("--interval", type=int, default=10, help="minimum seconds between starts")
    parser.add_argument("--proof", type=Path, help="private verify_run.py F08 record outside Git")
    args = parser.parse_args()
    if not 2 <= args.samples <= 60 or not 5 <= args.interval <= 60:
        parser.error("Use 2-60 samples and a 5-60 second interval.")
    historical = None
    if args.proof:
        try:
            if args.proof.resolve().is_relative_to(ROOT) or args.proof.stat().st_size > 2_000_000:
                raise ValueError()
            historical = timing(json.loads(args.proof.read_text(encoding="utf-8-sig")))
        except (KeyError, OSError, ValueError, TypeError, OverflowError, IndexError, AttributeError):
            parser.error("Use one unambiguous, verified F08 record outside Git.")
    samples = []
    for i in range(args.samples):
        start = time.monotonic()
        row = sample()
        samples.append(row)
        print(i+1, row["at_utc"], "complete" if row["coverage"] else "partial", flush=True)
        if i+1 < args.samples:
            time.sleep(max(0, args.interval-(time.monotonic()-start)))
    doc = build(samples, historical)
    save("benchmark", doc)
    raise SystemExit(0 if doc["complete"] else 1)
