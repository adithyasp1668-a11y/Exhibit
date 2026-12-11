from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .action_gate import approve_and_execute, block_action, run_dry_run
from .orchestrator import InvestigationOrchestrator, subscribe, unsubscribe
from .schemas import AlertIn, Incident, ReviewEntry, ReviewIn
from .store import CaseStore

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
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = CaseStore()
orchestrator = InvestigationOrchestrator(store)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/api/alerts", response_model=Incident)
def submit_alert(payload: AlertIn) -> Incident:
    inc_id = f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    firing = payload.firing_time or datetime.now(timezone.utc).isoformat()
    summary = payload.summary or f"{payload.service} triggered {payload.metric} ({payload.threshold})"
    incident = Incident(
        id=inc_id,
        alert_name=payload.alert_name,
        service=payload.service,
        metric=payload.metric,
        threshold=payload.threshold,
        observed_value=payload.observed_value,
        firing_time=firing,
        status="new",
        severity=payload.severity,
        summary=summary,
    )
    store.create_incident(incident)
    store.append_audit(inc_id, "alert_received", payload.model_dump())
    return incident


@app.get("/api/incidents", response_model=List[Incident])
def list_incidents() -> List[Incident]:
    return store.list_incidents()


@app.get("/api/incidents/{incident_id}", response_model=Incident)
def get_incident(incident_id: str) -> Incident:
    inc = store.get_incident(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    return inc


@app.post("/api/incidents/{incident_id}/investigate", response_model=Incident)
def start_investigation(incident_id: str, background_tasks: BackgroundTasks) -> Incident:
    inc = store.get_incident(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    inc.status = "investigating"
    store.update_incident(inc)
    background_tasks.add_task(orchestrator.investigate, incident_id)
    return inc


@app.get("/api/incidents/{incident_id}/stream")
async def stream_investigation(incident_id: str):
    inc = store.get_incident(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")

    async def event_generator():
        q = subscribe(incident_id)
        try:
            # Emit already-recorded tool calls first
            for entry in inc.tool_log:
                yield f"data: {json.dumps({'type': 'tool_call', **entry.model_dump()})}\n\n"
            if inc.status in ("diagnosed", "confirmed", "rejected", "failed"):
                yield f"data: {json.dumps({'type': 'complete', 'status': inc.status})}\n\n"
                return

            while True:
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"data: {json.dumps(evt)}\n\n"
                    if evt.get("type") == "complete":
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            unsubscribe(incident_id, q)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/api/exhibits/{exhibit_id}")
def get_exhibit(exhibit_id: str) -> Dict[str, Any]:
    ex = store.get_exhibit(exhibit_id)
    if not ex:
        raise HTTPException(status_code=404, detail=f"Exhibit {exhibit_id} not found")
    return ex


@app.post("/api/incidents/{incident_id}/review", response_model=Incident)
def submit_review(incident_id: str, payload: ReviewIn) -> Incident:
    inc = store.get_incident(incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")

    entry = ReviewEntry(
        decision=payload.decision,
        reason=payload.reason or f"Marked as {payload.decision}",
        corrected_cause=payload.corrected_cause,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    inc.reviews.insert(0, entry)
    if payload.decision in ("accept", "correct"):
        inc.status = "confirmed"
    elif payload.decision == "reject":
        inc.status = "rejected"

    store.update_incident(inc)
    store.append_audit(incident_id, "human_review", entry.model_dump())
    return inc


@app.post("/api/incidents/{incident_id}/actions/{action_id}/dry-run")
def dry_run_incident_action(incident_id: str, action_id: str) -> Dict[str, Any]:
    inc = store.get_incident(incident_id)
    if not inc or not inc.proposed_action or inc.proposed_action.id != action_id:
        raise HTTPException(status_code=404, detail="Action not found")
    try:
        updated = run_dry_run(inc.proposed_action)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    inc.proposed_action = updated
    store.update_incident(inc)
    store.append_audit(incident_id, "action_dry_run", updated.model_dump())
    return updated.model_dump()


@app.post("/api/incidents/{incident_id}/actions/{action_id}/approve")
def approve_incident_action(incident_id: str, action_id: str) -> Dict[str, Any]:
    inc = store.get_incident(incident_id)
    if not inc or not inc.proposed_action or inc.proposed_action.id != action_id:
        raise HTTPException(status_code=404, detail="Action not found")
    try:
        updated, output = approve_and_execute(inc.proposed_action)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    inc.proposed_action = updated
    store.update_incident(inc)
    store.append_audit(incident_id, "action_approved", {"action": updated.model_dump(), "output": output})
    return updated.model_dump()


@app.post("/api/incidents/{incident_id}/actions/{action_id}/block")
def block_incident_action(
    incident_id: str, action_id: str, body: Dict[str, str] = None
) -> Dict[str, Any]:
    inc = store.get_incident(incident_id)
    if not inc or not inc.proposed_action or inc.proposed_action.id != action_id:
        raise HTTPException(status_code=404, detail="Action not found")
    reason = (body or {}).get("reason", "Blocked by operator")
    updated = block_action(inc.proposed_action, reason=reason)
    inc.proposed_action = updated
    store.update_incident(inc)
    store.append_audit(incident_id, "action_blocked", updated.model_dump())
    return updated.model_dump()


@app.get("/api/eval/latest")
def get_latest_evaluation() -> Dict[str, Any]:
    results_dir = Path(__file__).resolve().parent.parent.parent / "eval" / "results"
    if results_dir.exists():
        json_files = sorted(results_dir.glob("*/summary.json"), reverse=True)
        if json_files:
            return json.loads(json_files[0].read_text())
    return {
        "run_id": "no-eval-run-yet",
        "model": os.getenv("GEMINI_MODEL", "gemini-flash-latest"),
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
