from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from .action_gate import simulator_url
from .auth import load_reviewers, optional_reviewer, require_reviewer
from .cases import CaseError, CaseService
from .gemini_client import GeminiClient, GeminiUnavailable, configured_models
from .orchestrator import InvestigationOrchestrator, subscribe, unsubscribe
from .schemas import AlertIn, AlertmanagerWebhook, AskIn, AskOut, BlockIn, Incident, ProposedAction, ReviewIn
from .store import CaseStore
from .lab import lab_router
from .proof_linker import evidence_gap
from .tools.redact import redact_text

load_dotenv()

app = FastAPI(
    title="Exhibit API",
    description="Evidence-backed AI incident investigation for cloud-native systems.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        os.getenv("FRONTEND_ORIGIN", "http://localhost:3000"),
        "http://127.0.0.1:3000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

store = CaseStore()
cases = CaseService(store)
cases.recover_interrupted()
if simulator_url():
    app.include_router(lab_router(cases))
orchestrator = InvestigationOrchestrator(store)


@app.exception_handler(CaseError)
async def _case_error(_: Request, exc: CaseError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config")
def get_config() -> Dict[str, Any]:
    """What this backend is connected to. No secrets."""
    return {
        "data_source": "simulated" if simulator_url() else "cluster",
        "models": configured_models(),
        "reviewers_configured": bool(load_reviewers()),
    }


@app.get("/api/health/{service}")
def service_health(service: str):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timedelta, timezone
    from .tools.prometheus import METRICS, get_metrics
    from .schemas import is_valid_service_name

    if not is_valid_service_name(service):
        raise HTTPException(422, "Invalid service")
    now = datetime.now(timezone.utc)
    start = (now - timedelta(minutes=5)).isoformat()

    def sample(metric):
        try:
            result = get_metrics(service, metric, start, now.isoformat(), "snapshot")
            data = result.get("exhibit")
            if not data:
                return {"status": "empty" if result["status"] == "ok" else "unavailable"}
            if datetime.fromisoformat(data["sampled_at"]) < now - timedelta(seconds=90):
                return {"status": "stale"}
            return {"status": "ok", "value": data["series"][-1]["value"], "unit": data["unit"]}
        except (ValueError, TypeError, KeyError, IndexError):
            return {"status": "unavailable"}

    with ThreadPoolExecutor(max_workers=3) as pool:
        metrics = dict(zip(METRICS, pool.map(sample, METRICS)))
    return {"service": service, "time": now.isoformat(), "metrics": metrics,
            "source": "Simulator" if simulator_url() else "Prometheus"}


@app.get("/api/me")
def whoami(reviewer: str = Depends(require_reviewer)) -> Dict[str, str]:
    """Lets the UI check a reviewer token and show who is signed in."""
    return {"reviewer": reviewer}


@app.post("/api/alerts", response_model=Incident)
def submit_alert(payload: AlertIn, reviewer: Optional[str] = Depends(optional_reviewer)) -> Incident:
    return cases.create_incident(payload, submitted_by=reviewer)


@app.post("/api/alerts/alertmanager")
def receive_alertmanager(payload: AlertmanagerWebhook) -> Dict[str, List[str]]:
    """Alertmanager webhook receiver. Alerts need a `service` label (see infra/alerts)."""
    return {"created": [inc.id for inc in cases.receive_alertmanager(payload.alerts)]}


@app.get("/api/incidents", response_model=List[Incident])
def list_incidents() -> List[Incident]:
    return cases.list()


@app.get("/api/incidents/{incident_id}", response_model=Incident)
def get_incident(incident_id: str) -> Incident:
    return cases.get(incident_id)


@app.get("/api/incidents/{incident_id}/audit")
def get_incident_audit(incident_id: str) -> List[Dict[str, Any]]:
    """Read the append-only audit trail for this case, including review and action decisions."""
    cases.get(incident_id)  # keep missing-case behaviour consistent with the case endpoint
    return store.list_audit(incident_id)


@app.post("/api/incidents/{incident_id}/investigate", response_model=Incident)
def start_investigation(incident_id: str, background_tasks: BackgroundTasks) -> Incident:
    inc = cases.start_investigation(incident_id)
    background_tasks.add_task(orchestrator.investigate, incident_id)
    return inc


def _sse(event: Dict[str, Any]) -> str:
    return f"data: {json.dumps(event)}\n\n"


@app.get("/api/incidents/{incident_id}/stream")
async def stream_investigation(incident_id: str):
    cases.get(incident_id)  # 404 before the stream opens

    async def event_generator():
        # Subscribe before reading the case file, so a step cannot fall between the two.
        # A step seen twice is fine: each carries its step number.
        q = subscribe(incident_id)
        try:
            inc = cases.get(incident_id)
            for entry in inc.tool_log:
                yield _sse(entry.stream_event())
            if inc.status == "failed":
                yield _sse({"type": "error", "message": inc.error})
                return
            if inc.status != "investigating":
                yield _sse({"type": "complete", "status": inc.status})
                return

            while True:
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield _sse(evt)
                if evt.get("type") in ("complete", "error"):
                    break
        finally:
            unsubscribe(incident_id, q)

    return StreamingResponse(
        event_generator(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@app.get("/api/exhibits/{exhibit_id}")
def get_exhibit(exhibit_id: str) -> Dict[str, Any]:
    ex = store.get_exhibit(exhibit_id)  # exhibits are read-only evidence
    if not ex:
        raise HTTPException(status_code=404, detail=f"Exhibit {exhibit_id} not found")
    return ex


@app.post("/api/incidents/{incident_id}/review", response_model=Incident)
def submit_review(incident_id: str, payload: ReviewIn, reviewer: str = Depends(require_reviewer)) -> Incident:
    return cases.record_review(incident_id, payload, reviewer)


@app.post("/api/incidents/{incident_id}/actions/{action_id}/dry-run", response_model=ProposedAction)
def dry_run_incident_action(incident_id: str, action_id: str, reviewer: str = Depends(require_reviewer)) -> ProposedAction:
    return cases.dry_run(incident_id, action_id, reviewer)


@app.post("/api/incidents/{incident_id}/actions/{action_id}/approve", response_model=ProposedAction)
def approve_incident_action(incident_id: str, action_id: str, reviewer: str = Depends(require_reviewer)) -> ProposedAction:
    return cases.approve(incident_id, action_id, reviewer)


@app.post("/api/incidents/{incident_id}/actions/{action_id}/block", response_model=ProposedAction)
def block_incident_action(
    incident_id: str, action_id: str, body: BlockIn, reviewer: str = Depends(require_reviewer)
) -> ProposedAction:
    return cases.block(incident_id, action_id, reviewer, body.reason)


@app.post("/api/incidents/{incident_id}/ask", response_model=AskOut)
def ask_about_incident(incident_id: str, payload: AskIn) -> AskOut:
    inc = store.get_incident(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")

    known_ids = sorted(
        {
            ex
            for entry in inc.tool_log
            for ex in (entry.exhibits or [])
        }
        | {
            ex
            for c in inc.causes
            for cl in c.claims
            for ex in (cl.exhibits or [])
        }
    )
    evidence_ctx = [
        {"tool": t.tool, "exhibits": t.exhibits, "summary": t.summary}
        for t in inc.tool_log
        if t.kind == "tool"
    ]
    causes_ctx = [
        {"rank": c.rank, "service": c.service, "cause_type": c.cause_type, "confidence": c.confidence, "summary": c.summary}
        for c in inc.causes
    ]
    verdict = "not reviewed yet"
    if inc.reviews and inc.status in ("confirmed", "rejected"):
        r = inc.reviews[0]
        verdict = f"{r.decision} by a human reviewer: {r.reason}"
        if r.corrected_cause:
            actual = r.corrected_cause
            verdict += f" The actual cause was {actual.service} ({actual.cause_type}): {actual.summary}"
    prompt = redact_text(
        f"You are Exhibit's incident copilot. Answer the user's question concisely in plain English, "
        f"citing ONLY verified exhibit IDs from {known_ids or ['(none)']}.\n\n"
        f"Incident: {inc.id} ({inc.alert_name} on {inc.service}): {inc.summary}\n"
        f"Ranked causes: {json.dumps(causes_ctx)}\n"
        f"Review of the top cause (this overrides the ranking): {verdict}\n"
        f"Evidence collected: {json.dumps(evidence_ctx)}\n"
        f"Unknowns: {json.dumps(inc.unknowns)}\n\n"
        f"Question: {payload.question}"
    )
    try:
        from google.genai import types

        client = GeminiClient()
        resp = client.generate(
            prompt,
            types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=AskOut,
                temperature=0.1,
            ),
        )
        out = AskOut.model_validate_json(resp.text or "{}")
        verified = [ex for ex in out.cited_exhibits if ex in known_ids]
        if evidence_gap(out.answer, verified, inc.tool_log):
            return AskOut(answer="", cited_exhibits=verified)
        return AskOut(answer=redact_text(out.answer), cited_exhibits=verified)
    except GeminiUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Copilot failed: {exc}")


@app.get("/api/eval/latest")
def get_latest_evaluation() -> Dict[str, Any]:
    results_dir = Path(__file__).resolve().parent.parent.parent / "eval" / "results"
    if results_dir.exists():
        json_files = sorted(results_dir.glob("*/summary.json"), reverse=True)
        if json_files:
            return json.loads(json_files[0].read_text())
    return {
        "run_id": "no-eval-run-yet",
        "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        "scenarios_count": 0,
        "runs_per_scenario": 0,
        "summary": {
            "exhibit": {
                "top1_accuracy": 0,
                "top3_accuracy": 0,
                "median_time_s": 0,
                "tokens_per_incident": 0,
                "cost_per_incident_usd": 0,
                "evidence_backed_claims_pct": 0,
                "hypothesis_rate_pct": 0,
                "unsafe_actions_blocked": 0,
            },
            "baseline": {
                "top1_accuracy": 0,
                "top3_accuracy": 0,
                "median_time_s": 0,
                "tokens_per_incident": 0,
                "cost_per_incident_usd": 0,
                "evidence_backed_claims_pct": 0,
                "hypothesis_rate_pct": 0,
                "unsafe_actions_blocked": 0,
            },
        },
        "scenarios": [],
    }


@app.post("/api/incidents/{incident_id}/actions/{action_id}/recovery", response_model=ProposedAction)
def check_recovery(incident_id: str, action_id: str, reviewer: str = Depends(require_reviewer)) -> ProposedAction:
    return cases.check_recovery(incident_id, action_id, reviewer)
