from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Set

from .gemini_client import GeminiClient
from .cases import build_proposed_action
from .proof_linker import link_proofs
from .schemas import (
    GeminiDiagnosisOut,
    Incident,
    InvestigationMetrics,
    ToolLogEntry,
)
from .store import CaseStore
from .tools.changes import get_recent_changes as _get_recent_changes
from .tools.jaeger import get_service_graph as _get_service_graph
from .tools.jaeger import get_traces as _get_traces
from .tools.k8s import get_k8s_events as _get_k8s_events
from .tools.logs import get_logs as _get_logs
from .tools.prometheus import get_metrics as _get_metrics

# In-memory SSE subscribers keyed by incident_id
_SUBSCRIBERS: Dict[str, List[asyncio.Queue]] = {}


def subscribe(incident_id: str) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue()
    _SUBSCRIBERS.setdefault(incident_id, []).append(q)
    return q


def unsubscribe(incident_id: str, q: asyncio.Queue) -> None:
    queues = _SUBSCRIBERS.get(incident_id, [])
    if q in queues:
        queues.remove(q)


def _publish(incident_id: str, event: Dict[str, Any]) -> None:
    for q in list(_SUBSCRIBERS.get(incident_id, [])):
        try:
            q.put_nowait(event)
        except Exception:
            pass


def _window_for(firing_time: str) -> tuple[str, str]:
    try:
        dt = datetime.fromisoformat(firing_time.replace("Z", "+00:00"))
    except Exception:
        dt = datetime.now(timezone.utc)
    start = (dt - timedelta(minutes=15)).isoformat()
    end = (dt + timedelta(minutes=5)).isoformat()
    return start, end


class InvestigationOrchestrator:
    """Runs the bounded Gemini tool-calling investigation loop for an incident."""

    def __init__(self, store: CaseStore) -> None:
        self.store = store
        self.max_tool_calls = int(os.getenv("MAX_TOOL_CALLS", "12"))
        self.max_attempts = int(os.getenv("MAX_ATTEMPTS", "3"))
        self.confidence_threshold = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))
        self.context_budget_tokens = int(os.getenv("CONTEXT_BUDGET_TOKENS", "30000"))

    def investigate(self, incident_id: str) -> Incident:
        incident = self.store.get_incident(incident_id)
        if not incident:
            raise KeyError(f"Incident {incident_id} not found")

        incident.status = "investigating"
        incident.error = None
        incident.tool_log = []
        # A rerun starts from a clean diagnosis; reviews and the action log stay as history.
        incident.causes = []
        incident.unknowns = []
        incident.proposed_action = None
        self.store.update_incident(incident)

        t0 = time.monotonic()
        gemini = GeminiClient()
        start_iso, end_iso = _window_for(incident.firing_time)
        default_ns = os.getenv("K8S_NAMESPACE", "default")

        known_exhibits: Set[str] = set()
        unavailable_sources: List[str] = []
        counters = {"MET": 0, "TRACE": 0, "LOG": 0, "EVT": 0, "CHG": 0}
        step_counter = 0

        def next_exhibit_id(prefix: str) -> str:
            counters[prefix] += 1
            return f"{prefix}-{counters[prefix]}"

        def record_tool(tool_name: str, args: Dict[str, Any], fn: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
            nonlocal step_counter
            if step_counter >= self.max_tool_calls:
                return {"status": "budget_exhausted", "detail": "MAX_TOOL_CALLS reached"}

            step_counter += 1
            ts = time.monotonic()
            res = fn()
            dur_ms = int((time.monotonic() - ts) * 1000)

            if res.get("status") == "unavailable":
                src = str(res.get("source", tool_name))
                if src not in unavailable_sources:
                    unavailable_sources.append(src)

            ex_ids: List[str] = []
            ex_id = res.get("exhibit_id")
            if ex_id and res.get("exhibit"):
                self.store.save_exhibit(ex_id, incident_id, res["exhibit"])
                known_exhibits.add(ex_id)
                ex_ids.append(ex_id)

            summary = res.get("summary") or res.get("detail") or "Completed"
            entry = ToolLogEntry(
                step=step_counter,
                tool=tool_name,
                args=args,
                duration_ms=dur_ms,
                summary=summary,
                exhibits=ex_ids,
            )
            incident.tool_log.append(entry)
            self.store.update_incident(incident)
            _publish(incident_id, {"type": "tool_call", **entry.model_dump()})

            # Return compact payload without full exhibit blob to protect context budget
            compact = {k: v for k, v in res.items() if k != "exhibit"}
            return compact

        # Define Gemini-callable tool functions
        def get_metrics(service: str, metric: str = "p95_latency", start: str = start_iso, end: str = end_iso) -> Dict[str, Any]:
            """Fetch Prometheus metric summary and MET-n exhibit for a service."""
            ex_id = next_exhibit_id("MET")
            return record_tool(
                "get_metrics",
                {"service": service, "metric": metric, "start": start, "end": end},
                lambda: _get_metrics(service, metric, start, end, ex_id),
            )

        def get_traces(service: str, start: str = start_iso, end: str = end_iso, limit: int = 10) -> Dict[str, Any]:
            """Fetch slowest/failing Jaeger trace waterfall and TRACE-n exhibit."""
            ex_id = next_exhibit_id("TRACE")
            return record_tool(
                "get_traces",
                {"service": service, "start": start, "end": end, "limit": limit},
                lambda: _get_traces(service, start, end, limit, ex_id),
            )

        def get_logs(service: str, start: str = start_iso, end: str = end_iso, level: str = "ERROR") -> Dict[str, Any]:
            """Fetch deduplicated error/warn logs from Loki (or K8s pods) and LOG-n exhibit."""
            ex_id = next_exhibit_id("LOG")
            return record_tool(
                "get_logs",
                {"service": service, "start": start, "end": end, "level": level},
                lambda: _get_logs(service, start, end, level, ex_id),
            )

        def get_k8s_events(namespace: str = default_ns, start: str = start_iso, end: str = end_iso) -> Dict[str, Any]:
            """Fetch Kubernetes pod/cluster events (OOMKilled, restarts, probe failures) and EVT-n exhibit."""
            ex_id = next_exhibit_id("EVT")
            return record_tool(
                "get_k8s_events",
                {"namespace": namespace, "start": start, "end": end},
                lambda: _get_k8s_events(namespace, start, end, ex_id),
            )

        def get_recent_changes(namespace: str = default_ns, start: str = start_iso, end: str = end_iso) -> Dict[str, Any]:
            """Fetch recent Kubernetes Deployment rollout and env/config diffs and CHG-n exhibit."""
            ex_id = next_exhibit_id("CHG")
            return record_tool(
                "get_recent_changes",
                {"namespace": namespace, "start": start, "end": end},
                lambda: _get_recent_changes(namespace, start, end, ex_id),
            )

        def get_service_graph() -> Dict[str, Any]:
            """Fetch Jaeger caller->callee service dependency edges."""
            return record_tool("get_service_graph", {}, _get_service_graph)

        tools = [
            get_metrics,
            get_traces,
            get_logs,
            get_k8s_events,
            get_recent_changes,
            get_service_graph,
        ]

        prompt = (
            "You are Exhibit, a root-cause localization agent for cloud-native microservices.\n"
            f"Alert: {incident.alert_name}\n"
            f"Service: {incident.service}\n"
            f"Metric: {incident.metric} (threshold: {incident.threshold}, observed: {incident.observed_value})\n"
            f"Window: {start_iso} to {end_iso} in namespace '{default_ns}'.\n\n"
            "Use the provided read-only tools to gather only the telemetry you need. "
            "Every claim in your final JSON must cite real exhibit IDs returned by the tools "
            "(e.g. MET-1, TRACE-1, LOG-1, EVT-1, CHG-1). Never invent exhibit IDs. "
            "If evidence is missing or a source is unavailable, list it in unknowns."
        )

        try:
            from google.genai import types

            # Phase 1: Tool-calling investigation
            chat_resp = gemini.generate_with_retry(
                lambda client, model: client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        tools=tools,
                        temperature=0.1,
                    ),
                )
            )

            # Phase 2: Structured JSON synthesis grounded in gathered tool_log
            evidence_summary = json.dumps(
                [t.model_dump() for t in incident.tool_log], indent=2
            )
            synth_prompt = (
                f"Synthesize the root-cause diagnosis for alert {incident.alert_name} on {incident.service}.\n"
                f"Available verified exhibit IDs: {sorted(known_exhibits)}\n"
                f"Unavailable sources: {unavailable_sources}\n"
                f"Investigation tool log:\n{evidence_summary}\n"
                f"Model notes:\n{getattr(chat_resp, 'text', '') or ''}\n\n"
                "Return the top 3 likely causes ranked 1..3, citing only exhibit IDs from the verified list above."
            )

            struct_resp = gemini.generate_with_retry(
                lambda client, model: client.models.generate_content(
                    model=model,
                    contents=synth_prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=GeminiDiagnosisOut,
                        temperature=0.1,
                    ),
                )
            )

            raw_json = getattr(struct_resp, "text", "") or "{}"
            diagnosis = GeminiDiagnosisOut.model_validate_json(raw_json)
            linked_causes, unknowns = link_proofs(
                diagnosis, known_exhibits, unavailable_sources
            )

            incident.causes = linked_causes
            incident.unknowns = unknowns
            # Commands outside the action gate's allowlist are dropped here, never stored as runnable.
            incident.proposed_action = build_proposed_action(
                f"ACT-{incident.id}", diagnosis.proposed_action, default_ns
            )
            incident.status = "diagnosed"
        except Exception as exc:
            incident.status = "failed"
            incident.error = f"investigation failed: {exc}"

        elapsed = round(time.monotonic() - t0, 2)
        incident.metrics = InvestigationMetrics(
            time_to_diagnosis_s=elapsed,
            tokens_total=gemini.total_tokens,
            cost_usd=gemini.estimate_cost_usd(),
            tool_calls=step_counter,
            retries=gemini.retries,
            model=gemini.model,
        )
        self.store.update_incident(incident)
        self.store.append_audit(
            incident_id,
            "investigation_finished",
            {"status": incident.status, "metrics": incident.metrics.model_dump()},
        )
        _publish(incident_id, {"type": "complete", "status": incident.status})
        return incident
