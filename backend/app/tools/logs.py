from __future__ import annotations

import os
from collections import Counter
from typing import Any, Dict, List

import httpx

from .redact import redact_text
from .validate import invalid_service


def _fetch_k8s_pod_logs(service: str, namespace: str) -> List[Dict[str, Any]]:
    from kubernetes import client, config

    try:
        config.load_incluster_config()
    except Exception:
        config.load_kube_config()

    v1 = client.CoreV1Api()
    pods = v1.list_namespaced_pod(namespace=namespace, label_selector=f"app={service}")
    raw_lines: List[tuple[str, str]] = []
    for pod in pods.items[:3]:
        pod_name = pod.metadata.name
        try:
            log_text = v1.read_namespaced_pod_log(
                name=pod_name, namespace=namespace, tail_lines=100
            )
        except Exception:
            continue
        for line in log_text.splitlines():
            if line.strip():
                raw_lines.append((pod_name, redact_text(line.strip())))

    counts = Counter(raw_lines)
    lines: List[Dict[str, Any]] = []
    for (pod_name, msg), count in counts.most_common(15):
        upper = msg.upper()
        lvl = "ERROR" if "ERROR" in upper or "FAIL" in upper or "PANIC" in upper else (
            "WARN" if "WARN" in upper else "INFO"
        )
        lines.append(
            {
                "timestamp": "recent",
                "level": lvl,
                "pod": pod_name,
                "count": count,
                "message": msg[:400],
            }
        )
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
    loki_url = os.getenv("LOKI_URL", "http://localhost:3100").rstrip("/")
    namespace = os.getenv("K8S_NAMESPACE", "default")
    lines: List[Dict[str, Any]] = []
    source = "loki"

    try:
        query = f'{{app="{service}"}}'
        if level and level.upper() in ("ERROR", "WARN"):
            query = f'{{app="{service}"}} |~ "(?i){level}"'
        with httpx.Client(timeout=4.0) as client:
            resp = client.get(
                f"{loki_url}/loki/api/v1/query_range",
                params={"query": query, "start": start, "end": end, "limit": 100},
            )
            resp.raise_for_status()
            streams = resp.json().get("data", {}).get("result", [])

        counts: Counter = Counter()
        for st in streams:
            pod = st.get("stream", {}).get("pod", service)
            for _, msg in st.get("values", []):
                counts[(pod, redact_text(msg.strip()))] += 1

        for (pod, msg), cnt in counts.most_common(15):
            upper = msg.upper()
            lvl = "ERROR" if "ERROR" in upper else ("WARN" if "WARN" in upper else "INFO")
            lines.append(
                {
                    "timestamp": "window",
                    "level": lvl,
                    "pod": pod,
                    "count": cnt,
                    "message": msg[:400],
                }
            )
    except Exception:
        source = "kubernetes-pod-logs"
        try:
            lines = _fetch_k8s_pod_logs(service, namespace)
        except Exception as exc:
            return {
                "status": "unavailable",
                "source": "loki+k8s-logs",
                "detail": f"Loki and Kubernetes pod logs unavailable: {exc}",
            }

    if not lines:
        return {
            "status": "ok",
            "exhibit_id": None,
            "summary": f"No matching {level} logs found for {service} via {source}.",
        }

    exhibit = {
        "id": exhibit_id,
        "type": "log",
        "title": f"{service} deduplicated logs ({source})",
        "service": service,
        "lines": lines,
    }
    top = lines[0]
    return {
        "status": "ok",
        "exhibit_id": exhibit_id,
        "exhibit": exhibit,
        "summary": (
            f"Found {len(lines)} unique log patterns for {service} via {source}. "
            f"Top ({top['level']} ×{top['count']}): {top['message'][:160]}"
        ),
    }
