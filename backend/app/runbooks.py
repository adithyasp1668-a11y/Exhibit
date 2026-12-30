from __future__ import annotations

from typing import Dict, List

RUNBOOKS: List[Dict[str, object]] = [
    {
        "id": "RB-LATENCY",
        "title": "High Service Latency Playbook",
        "match_keywords": ("latency", "duration", "slow", "timeout", "p95", "p99"),
        "steps": [
            "1. Call get_service_graph() to map upstream callers and downstream dependencies.",
            "2. Call get_traces(service) on the alerting service to find which downstream span holds the critical path.",
            "3. Call get_metrics() on the suspected downstream service to confirm latency jump onset.",
            "4. Call get_k8s_events() and get_recent_changes() to rule out pod restarts or bad rollouts.",
        ],
        "caution": "Do not blame the edge/frontend service if trace spans show >70% time waiting on a downstream RPC.",
    },
    {
        "id": "RB-OOM",
        "title": "OOMKilled & Memory Exhaustion Playbook",
        "match_keywords": ("oom", "memory", "mem", "working_set", "rss"),
        "steps": [
            "1. Call get_k8s_events() to check for OOMKilling or BackOff container events.",
            "2. Call get_metrics(service, metric='memory') to confirm working-set memory climbing toward the cgroup limit.",
            "3. Call get_recent_changes() to see if a recent deployment lowered memory limits or changed workload.",
        ],
        "caution": "Look for cgroup memory limits before assuming a code-level leak.",
    },
    {
        "id": "RB-CRASH",
        "title": "Pod CrashLoop & Restarts Playbook",
        "match_keywords": ("restart", "crash", "backoff", "killed", "unavailable", "probe"),
        "steps": [
            "1. Call get_k8s_events() for Killing, Unhealthy, or BackOff events.",
            "2. Call get_logs(service) on the crashing service and its callers for exit/panic errors.",
            "3. Call get_traces() to verify upstream 5xx / Unavailable cascade.",
        ],
        "caution": "Pod restarts often surface first as 5xx errors in upstream callers.",
    },
    {
        "id": "RB-CONFIG",
        "title": "Error Spike & Bad Config Playbook",
        "match_keywords": ("error", "5xx", "grpc", "config", "fail", "refused"),
        "steps": [
            "1. Call get_recent_changes() first to check for recent env var or image rollouts.",
            "2. Call get_logs(service, level='ERROR') to match connection refused / bad address errors.",
            "3. Call get_metrics(service, metric='error_rate') to correlate error onset with rollout timestamp.",
        ],
        "caution": "If errors began right after a deployment revision, verify the env diff before blaming infra.",
    },
]


def match_runbook(alert_name: str, metric: str) -> Dict[str, object]:
    """Match an alert and metric to the best SRE troubleshooting playbook."""
    haystack = f"{alert_name} {metric}".lower()
    for rb in RUNBOOKS:
        if any(kw in haystack for kw in rb["match_keywords"]):
            return rb
    return RUNBOOKS[0]


ISSUE_TYPES = {"RB-LATENCY": "latency", "RB-OOM": "memory", "RB-CRASH": "crash", "RB-CONFIG": "errors"}


def issue_type(alert_name: str, metric: str) -> str:
    """latency, memory, crash or errors, as judged from the alert before anything is known about the cause."""
    return ISSUE_TYPES[str(match_runbook(alert_name, metric)["id"])]
