"""Collect a sanitized five-minute snapshot. Read-only. No model calls."""
import argparse
import time

from report import save
from telemetry import collect, complete, utc, stamp, TRACE, WINDOW


def snapshot(end, trace=None):
    sections = collect(end, trace)
    return dict(title="Checkout evidence", subtitle=f"{utc(end-WINDOW)} to {utc(end)}",
                complete=complete(sections),
                notes=["One trace selected for logs and spans." if trace else
                       "Samples include up to five checkout traces, 200 client and server spans and 80 recent log entries.",
                       "The metrics describe service traffic at the window end. Alert receipts are drawn from the latest "
                       "100 notifications. Neither identifies a particular purchase. An empty alert table does not prove recovery.",
                       "T labels correlate traces within this file only. A missing trace field means no link was available. "
                       "An error tag describes one span. Several spans can belong to one request.",
                       "Source coverage is complete for the requested checks." if complete(sections) else
                       "Partial coverage. Check empty, unavailable or partial sources before drawing conclusions."],
                sections=sections)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", type=stamp, help="ISO timestamp with UTC offset, default now")
    parser.add_argument("--trace", help="32 lowercase hex characters, never included in output")
    args = parser.parse_args()
    if args.trace is not None and not TRACE.fullmatch(args.trace):
        parser.error("Invalid trace ID")
    now = time.time()
    end = now if args.end is None else args.end
    if not now-21600 <= end <= now:
        parser.error("Select a window ending within the last six hours")
    doc = snapshot(end, args.trace)
    save("evidence", doc)
    for key, group in doc["sections"].items():
        print(key, group["state"], len(group["rows"]))
    raise SystemExit(0 if doc["complete"] else 1)
