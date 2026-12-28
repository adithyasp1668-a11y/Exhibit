"""Local rehearsal only. Uses Exhibit evidence and review logic with deterministic rules."""
import os
import re
from types import SimpleNamespace

SIM = "http://127.0.0.1:19900"
if (os.environ.get("EXHIBIT_SIMULATOR_URL") != SIM or
        any(os.environ.get(k) != SIM for k in ("LOKI_URL", "PROMETHEUS_URL", "JAEGER_URL")) or
        os.environ.get("OPENAI_API_KEY") or os.environ.get("GEMINI_API_KEY") or os.environ.get("PYTHON_DOTENV_DISABLED") != "1"):
    raise RuntimeError("Start only via demo/api.sh")

from fastapi import Request

from app.cases import NotFound
from app.factory import create_app
from app.sessions import COOKIE, authorize
from app.orchestrator import InvestigationOrchestrator
from app.schemas import AskOut, GeminiDiagnosisOut
from app.services.copilot import Copilot
from app.services.system import get_config
from app.store import CaseStore


def local_stats():
    return SimpleNamespace(total_tokens=0, peak_prompt_tokens=0, calls=0, retries=0,
                           cost_usd=0, model_label="Offline demo · local rules")


class OfflineInvestigation(InvestigationOrchestrator):
    def __init__(self, store, gemini_factory):
        super().__init__(store, gemini_factory)
        self.compact = False
        self.max_attempts = 1

    def _opening(self, incident, evidence):
        if incident.data_source != "simulated":
            raise ValueError("Simulator required")
        return []

    def _collect(self, gemini, contents, evidence):
        service = evidence.incident.service
        evidence.call("get_service_graph", {})
        trace = evidence.call("get_traces", {"service": service})
        spans = (self.store.get_exhibit(trace["exhibit_id"]) or {}).get("spans", []) if trace.get("exhibit_id") else []
        slowest = max(spans, key=lambda s: s["self_ms"], default={"service": service})["service"]
        for target in dict.fromkeys([service, slowest]):
            for metric in ["p95_latency", "error_rate"]:
                evidence.call("get_metrics", {"service": target, "metric": metric})
            evidence.call("get_logs", {"service": target, "level": "WARN"})
        evidence.call("get_k8s_events", {})
        evidence.call("get_recent_changes", {})
        return slowest

    def _diagnose(self, gemini, incident, evidence, notes):
        def find(tool, term="", service=None):
            return next((t for t in incident.tool_log if t.tool == tool and t.exhibits
                         and term in t.summary and (not service or t.args.get("service") == service)), None)

        change = find("get_recent_changes", "PAYMENT_SERVICE_ADDR")
        port = re.search(r"PAYMENT_SERVICE_ADDR .*?-> 'paymentservice:(\d+)'", change.summary) if change else None
        logs = find("get_logs", f":{port[1]}: connect: connection refused", "checkoutservice") if port else None
        latency = find("get_metrics", "p95_latency: baseline", notes)
        trace = find("get_traces", notes)
        action = None
        if incident.service == "checkoutservice" and change and logs:
            service, kind, score = "checkoutservice", "bad_config", 0.87
            summary = "The checkout payment address changed and payment calls are failing."
            support = [change, logs]
            action = dict(description="Restore the previous simulated checkout configuration.",
                          command="kubectl rollout undo deployment/checkoutservice -n default")
        elif latency and "ANOMALY from" in latency.summary and trace:
            service, kind, score = notes, "latency", 0.82
            summary = f"{notes} has the highest self time in the sampled trace and elevated latency."
            support = [latency, trace]
        else:
            service, kind, score = incident.service, "downstream_cascade", 0.1
            summary = "The demo rules could not isolate a cause. Check the available signals."
            support = []
        claims = [dict(text=t.summary, exhibits=t.exhibits) for t in support]
        if action:
            claims[1]["text"] = f"Checkout reported a refused connection to payment port {port[1]}."
        return GeminiDiagnosisOut(
            causes=[dict(rank=1, service=service, cause_type=kind, confidence=score,
                         summary=summary, claims=claims)],
            proposed_action=action,
            unknowns=["Offline simulation. Scores are illustrative. No Gemini calls or production data."],
        )


class OfflineCopilot(Copilot):
    """Keyword lookup over the collected evidence. No model."""

    def ask(self, incident_id: str, question: str) -> AskOut:
        inc = self.store.get_incident(incident_id)
        if not inc:
            raise NotFound("Case not found")
        terms = set(question.lower().split())
        rows = [t for t in inc.tool_log if t.exhibits and t.status == "ok"]
        if not rows:
            return AskOut(answer="Run a simulated investigation to collect evidence first.")
        best = max(rows, key=lambda t: len(terms.intersection((t.tool.replace("_", " ") + " " + t.summary).lower().split())))
        return AskOut(answer="Offline evidence lookup · " + best.summary, cited_exhibits=best.exhibits)


def offline_config():
    return {**get_config(), "models": ["Offline demo · local rules"], "offline_demo": True, "ai_provider": None, "ai_providers": {}}


store = CaseStore()
orchestrator = OfflineInvestigation(store, local_stats)
orchestrator.max_attempts = 1
app = create_app(store=store, orchestrator=orchestrator, copilot=OfflineCopilot(store))


def offline_authorize(request: Request):
    """Anyone may look around the demo. A browser that signed in follows the normal rules."""
    if app.state.sessions.get(request.cookies.get(COOKIE, "")):
        authorize(request)


app.dependency_overrides[authorize] = offline_authorize
app.dependency_overrides[get_config] = offline_config
