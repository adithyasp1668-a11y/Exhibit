"""Replays what a real program did in a test run, for services that the simulated cluster does not have.

A file in faults/recordings holds one test run: every request with its answer and timing. The run repeats, so there is
always something recent to investigate. Times are moved to now. Nothing else is changed or added.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

FOLDER = Path(os.getenv("RECORDINGS_DIR", Path(__file__).resolve().parent.parent / "faults" / "recordings"))
RATE_S = 60  # as in the [1m] of Exhibit's queries


def load(folder: Path = FOLDER) -> Dict[str, Dict[str, Any]]:
    found = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]
    return {run["service"]: run for run in found}


RUNS = load()


def _requests(run: Dict[str, Any], start: float, end: float) -> Iterator[Tuple[float, Dict[str, Any]]]:
    length = run["seconds"]
    for turn in range(int(start // length) - 1, int(end // length) + 1):
        for request in run["requests"]:
            at = turn * length + request["offset_ms"] / 1000
            if start <= at <= end:
                yield at, request


def _pod(run: Dict[str, Any]) -> str:
    return f"{run['service']}-test-run-{run['commit'][:7]}"


def _wrong(request: Dict[str, Any]) -> bool:
    return request.get("order") is not None and request["order_quantity"] != request["requested_quantity"]


def metric(service: str, query: str, start: float, end: float, step: float) -> List[Dict[str, Any]]:
    run, values = RUNS[service], []
    if not re.search(r"duration_milliseconds_bucket|STATUS_CODE_ERROR|calls_total", query):
        return []  # a test run has no pods, so nobody measured memory, processor or restarts
    seen = list(_requests(run, start - RATE_S, end))
    t = start
    while t <= end:
        recent = [request for at, request in seen if t - RATE_S < at <= t]
        if recent:
            if "duration_milliseconds_bucket" in query:
                times = sorted(request["duration_ms"] for request in recent)
                value = times[min(len(times) - 1, int(len(times) * 0.95))]
            elif "STATUS_CODE_ERROR" in query:
                value = 100 * sum(request["status"] >= 500 for request in recent) / len(recent)
            else:
                value = len(recent) / RATE_S
            values.append([round(t, 3), f"{value:.4f}"])
        t += step
    return [{"metric": {}, "values": values}] if values else []


def logs(service: str, start: float, end: float, pattern: Any, limit: int) -> List[Dict[str, Any]]:
    run, lines = RUNS[service], []
    for at, request in _requests(run, start, end):
        if "header_present" in request:
            lines.append((at, f"WARN practice replay: checkout refused: code={request['code']} "
                              f"status={request['status']} Idempotency-Key present={request['header_present']} "
                              f"commit={run['commit']}"))
            continue
        line = (f"INFO {request['method']} /api/orders{request['route']} {request['status']} request_key={request['key']} "
                f"requested_quantity={request['requested_quantity']} order={request['order']} order_quantity={request['order_quantity']}")
        if request["code"]:  # the same refusal has the same line, so that Exhibit can count it
            line = (f"WARN checkout refused: code={request['code']} pincode_characters={request.get('pincode_characters')} "
                    f"requested_quantity={request['requested_quantity']} status={request['status']}")
        lines.append((at, line))
        if _wrong(request):
            lines.append((at, f"ERROR order check failed: {request['requested_quantity']} requested, order {request['order']} has "
                              f"{request['order_quantity']}. request_key={request['key']} status={request['status']}"))
    lines = sorted((entry for entry in lines if not pattern or pattern.search(entry[1])), reverse=True)[:limit]
    return [{"stream": {"app": service, "pod": _pod(run)}, "values": [[str(int(at * 1e9)), line] for at, line in lines]}] if lines else []


def traces(service: str, start: float, end: float, limit: int) -> List[Dict[str, Any]]:
    run, out = RUNS[service], []
    for at, request in sorted(_requests(run, start, end), key=lambda row: -row[0])[:limit]:
        trace_id = f"{int(at * 1000):032x}"
        tags = [{"key": "http.status_code", "type": "int64", "value": request["status"]}]
        if "header_present" in request:
            tags.append({"key": "practice.rejection", "type": "string",
                         "value": f"Replay HTTP {request['status']} {request['code']} commit={run['commit']}"})
        if request["status"] >= 500 or ("header_present" in request and request["status"] >= 400):
            tags.append({"key": "error", "type": "bool", "value": True})
        out.append({"traceID": trace_id, "processes": {"p1": {"serviceName": service, "tags": []}}, "spans": [{
            "traceID": trace_id, "spanID": trace_id[-16:], "operationName": f"{request['method']} /api/orders{request['route']}",
            "processID": "p1", "startTime": int(at * 1e6), "duration": int(request["duration_ms"] * 1000), "references": [], "tags": tags}]})
    return out
