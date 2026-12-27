from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

import httpx

from .kube import REQUEST_TIMEOUT, kube_client
from .redact import redact_text
from .validate import invalid_service
from .window import clock, in_window, parse_time

# What counts as an error line. Services log in different formats, so match words, not a field.
ERROR_PATTERN = "error|fail|panic|fatal|exception|refused|unavailable"
WARN_PATTERN = ERROR_PATTERN + "|warn"
_ERROR_RE = re.compile(f"(?i){ERROR_PATTERN}")
_WARN_RE = re.compile("(?i)warn")
MAX_PATTERNS = 15

# (time or None, pod, message)
LogLine = Tuple[Optional[datetime], str, str]


def _level(msg: str) -> str:
    return "ERROR" if _ERROR_RE.search(msg) else ("WARN" if _WARN_RE.search(msg) else "INFO")


def _from_loki(service: str, start: str, end: str, level: str) -> List[LogLine]:
    loki_url = os.getenv("LOKI_URL", "http://localhost:3100").rstrip("/")
    query = f'{{app="{service}"}}'
    if level == "ERROR":
        query += f' |~ "(?i)({ERROR_PATTERN})"'
    elif level == "WARN":
        query += f' |~ "(?i)({WARN_PATTERN})"'
    with httpx.Client(timeout=4.0) as client:
        resp = client.get(
            f"{loki_url}/loki/api/v1/query_range",
            params={"query": query, "start": start, "end": end, "limit": 500},
        )
        resp.raise_for_status()
        streams = resp.json().get("data", {}).get("result", [])
    return [
        (datetime.fromtimestamp(int(ts) / 1e9, tz=timezone.utc), st.get("stream", {}).get("pod", service), msg)
        for st in streams
        for ts, msg in st.get("values", [])
    ]


def _from_pods(service: str, namespace: str, start: str, end: str, level: str) -> List[LogLine]:
    v1 = kube_client().CoreV1Api()
    pods = v1.list_namespaced_pod(namespace=namespace, label_selector=f"app={service}", _request_timeout=REQUEST_TIMEOUT)
    out: List[LogLine] = []
    for pod in pods.items[:3]:
        try:
            text = v1.read_namespaced_pod_log(
                name=pod.metadata.name, namespace=namespace, tail_lines=500, timestamps=True, _request_timeout=REQUEST_TIMEOUT
            )
        except Exception:
            continue
        for line in (text or "").splitlines():
            stamp, _, msg = line.partition(" ")
            when = parse_time(re.sub(r"(\.\d{6})\d+", r"\1", stamp))  # nanoseconds -> microseconds
            if when and not in_window(when, start, end):
                continue
            out.append((when, pod.metadata.name, msg if when else line))
    if level in ("ERROR", "WARN"):
        wanted = ("ERROR",) if level == "ERROR" else ("ERROR", "WARN")
        out = [entry for entry in out if _level(entry[2]) in wanted]
    return out


def _deduplicate(raw: Iterable[LogLine]) -> List[Dict[str, Any]]:
    groups: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for when, pod, msg in raw:
        msg = redact_text(msg.strip())
        if not msg:
            continue
        g = groups.setdefault((pod, msg), {"count": 0, "first": when, "last": when})
        g["count"] += 1
        if when:
            g["first"] = min(g["first"] or when, when)
            g["last"] = max(g["last"] or when, when)

    lines = []
    for (pod, msg), g in sorted(groups.items(), key=lambda kv: kv[1]["count"], reverse=True):
        first, last = clock(g["first"]), clock(g["last"])
        lines.append(
            {
                "timestamp": first if first == last else f"{first} to {last}",
                "level": _level(msg),
                "pod": pod,
                "count": g["count"],
                "message": msg[:400],
            }
        )
    lines.sort(key=lambda ln: {"ERROR": 0, "WARN": 1}.get(ln["level"], 2))  # stable, so counts still order each level
    return lines


def get_logs(
    service: str,
    start: str,
    end: str,
    level: str,
    exhibit_id: str,
) -> Dict[str, Any]:
    """Query Loki for deduplicated logs, falling back to Kubernetes pod logs."""
    refused = invalid_service(service, exhibit_id)
    if refused:
        return refused
    level = (level or "ERROR").upper()
    source = "loki"
    try:
        raw = _from_loki(service, start, end, level)
    except Exception:
        if os.getenv("EXIBIT_LAB") == "1":
            return {"status":"unavailable", "source":"loki", "detail":"Sanitized lab logs unavailable"}
        source = "kubernetes-pod-logs"
        try:
            raw = _from_pods(service, os.getenv("K8S_NAMESPACE", "default"), start, end, level)
        except Exception as exc:
            return {
                "status": "unavailable",
                "source": "loki+k8s-logs",
                "detail": f"Loki and Kubernetes pod logs unavailable: {exc}",
            }

    lines = _deduplicate(raw)
    if not lines:
        return {
            "status": "ok",
            "exhibit_id": None,
            "summary": f"No {level} logs for {service} in this window (source: {source}).",
        }

    exhibit = {
        "id": exhibit_id,
        "type": "log",
        "title": f"{service} deduplicated logs ({source})",
        "service": service,
        "lines": lines[:MAX_PATTERNS],
    }
    top = " | ".join(f"[{ln['level']} x{ln['count']}, {ln['timestamp']}] {ln['message'][:260]}" for ln in lines[:5])
    return {
        "status": "ok",
        "exhibit_id": exhibit_id,
        "exhibit": exhibit,
        "summary": f"{len(lines)} distinct log patterns for {service} ({source}). Top: {top}",
    }
