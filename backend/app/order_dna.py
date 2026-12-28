"""Read-only trace graph and Member 3 diagnosis over one frozen order."""
import asyncio
from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from fastapi import APIRouter, Depends, HTTPException
import httpx
from sqlalchemy import select, update, delete

from .api.deps import get_store
from .gemini_client import provider_models, selected_provider
from .auth import require_reviewer
from .db import Diagnosis
from .purchases import ROOT, case_id, current, writer, canonical, check

router = APIRouter()


def traces(tid=None):
    base = os.getenv("JAEGER_URL","http://127.0.0.1:16686").rstrip("/")+"/api/traces"
    try:
        r = httpx.get(base+("/"+tid if tid else ""), timeout=5, trust_env=False,
                      params=None if tid else {"service":"checkoutservice","lookback":"5m","limit":15})
        return r.raise_for_status().json()["data"] or []
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return []


def edges(data):
    pairs = set()
    for trace in data:
        names = {s["spanID"]:trace["processes"][s["processID"]]["serviceName"] for s in trace["spans"]}
        for s in trace["spans"]:
            for ref in s.get("references") or []:
                caller, callee = names.get(ref["spanID"]), names[s["spanID"]]
                if (ref["refType"]=="CHILD_OF" and ref["traceID"]==trace["traceID"] and caller
                        and caller != callee and all(re.fullmatch("[a-z][a-z0-9-]{0,62}",x) for x in (caller,callee))):
                    pairs.add((caller,callee))
    return [dict(caller=a,callee=b) for a,b in sorted(pairs)]


@router.get("/services")
def services(store=Depends(get_store)):
    from .records import evidence
    data = traces()
    graph = edges(data)
    names = {name for edge in graph for name in edge.values()}
    samples = {}
    with store.engine.connect() as db:
        for row in db.scalars(select(evidence.c.data)):
            name = row["service"]
            names.add(name)
            if row["status"] == "ok" and row["query"] == "ready" and (
                    name not in samples or samples[name]["observed_at"] < row["observed_at"]):
                samples[name] = row
    items = []
    for name in sorted(names):
        row = samples.get(name)
        state = "unknown"
        if row:
            age = datetime.now(timezone.utc) - datetime.fromisoformat(row["observed_at"])
            state = "stale" if age.total_seconds() > 60 else "healthy" if row["value"] else "degraded"
        items.append(dict(service=name, state=state, last_sample_at=row["observed_at"] if row else None,
                          evidence_ids=[row["evidence_id"]] if row else []))
    return dict(items=items, next_cursor=None, edges=graph, trace_count=len(data))


def snapshot(rows, data, model):
    from intelligence.models import stamp
    trace = rows[0]["trace_id"]
    original = [r for r in rows if r["trace_id"]==trace]
    end = datetime.fromisoformat(original[-1]["observed_at"])+timedelta(seconds=1)
    start = end-timedelta(minutes=5)
    scope = dict(incident_id=case_id(rows[0]["transaction_id"]),
                 evidence_version=len(rows),window_start=stamp(start),window_end=stamp(end))
    evidence = []
    def add(source,service,query,when,value,ref,span=None):
        if not scope["window_start"]<=stamp(when)<scope["window_end"]:
            return
        evidence.append(dict(**scope, evidence_id=str(uuid5(NAMESPACE_URL,source+ref+query)),
                             source=source,service=service,namespace="boutique",query=query,
                             observed_at=stamp(when),received_at=stamp(),status="ok",value=int(value),
                             unit="bool",excerpt=query,source_ref=ref,trace_id=trace,span_id=span))
    for e in original:
        kind = e["event_type"]
        when = datetime.fromisoformat(e["observed_at"])
        if kind in ("SHIPPING_REJECTED","SHIPPING_SUCCEEDED"):
            add("journal","shippingservice","rejected_before_dispatch",when,
                kind=="SHIPPING_REJECTED",e["event_id"])
        if kind in ("ORDER_CONFIRMED","SHIPPING_REJECTED","PAYMENT_FAILED"):
            add("journal","checkoutservice","request_failed",when,kind!="ORDER_CONFIRMED",e["event_id"])
    for t in data:
        if t["traceID"]!=trace:
            continue
        for s in t["spans"]:
            service = t["processes"][s["processID"]]["serviceName"]
            if service not in ("shippingservice","paymentservice","checkoutservice"):
                continue
            tags = {tag["key"]:tag["value"] for tag in s.get("tags") or []}
            if tags.get("span.kind") not in ("server","client"):
                continue
            observed = datetime.fromtimestamp(s["startTime"]/1e6,timezone.utc)
            # A business rejection can lack a server status. Never infer success from that absence.
            code = str(tags.get("rpc.grpc.status_code",""))
            failed = (tags.get("error") is True or tags.get("otel.status_code")=="ERROR"
                      or (code.isdigit() and int(code)!=0))
            if failed or code=="0" or tags.get("otel.status_code")=="OK":
                add("jaeger",service,"rpc_error",observed,failed,s["spanID"],s["spanID"])
            if (service=="shippingservice" and tags["span.kind"]=="server"
                    and s["operationName"].endswith("/ShipOrder") and code=="9"):
                add("jaeger",service,"server_rejected",observed,1,s["spanID"],s["spanID"])
    job = dict(**scope,job_id=str(uuid4()),environment_id="exibit-lab",alert_ids=[],
               evidence_ids=[e["evidence_id"] for e in evidence], model_id=model,max_calls=1,
               deadline_at=stamp(datetime.now(timezone.utc)+timedelta(seconds=40)))
    return job,evidence


async def diagnose(rows):
    if str(ROOT/"member3") not in sys.path:
        sys.path.append(str(ROOT/"member3"))
    model = provider_models()[selected_provider()][0]
    from intelligence.handoff import investigate
    from intelligence.models import InvestigationInput, Evidence
    from intelligence.sources import Lab
    data = await asyncio.to_thread(traces,rows[0]["trace_id"])
    job, evidence = snapshot(rows,data,model)
    check(evidence,"No scoped evidence yet")
    progress = []
    async def emit(event):
        progress.append(event)
    if os.getenv("EXIBIT_LAB")=="1":
        async def write(draft):
            return Evidence(evidence_id=str(uuid4()),**draft)
        lab = Lab(InvestigationInput.model_validate(job),write,emit,
                  ["shippingservice","checkoutservice"],[rows[0]["trace_id"]])
        checks = [("shippingservice","errors"),("shippingservice","log_error"),
                  ("shippingservice","ready"),("checkoutservice","endpoint_mismatch")]
        for batch in await asyncio.gather(*(lab.read(*pair) for pair in checks)):
            evidence.extend(r.model_dump(mode="json") for r in batch)
        job["evidence_ids"] = [e["evidence_id"] for e in evidence]
    finding = await investigate(job,evidence,emit)
    return dict(job=job, evidence=evidence, progress=progress, edges=edges(data),
                finding=finding.model_dump(mode="json"))


@router.post("/orders/{order}/investigate")
async def investigate_order(order:UUID,store=Depends(get_store),actor=Depends(require_reviewer)):
    key = str(order)
    now = datetime.now(timezone.utc).timestamp()
    # Keep slow optional SDK imports and their initialization off the API event loop.
    with writer(store) as db:
        rows, view = current(db,key)
        check(view["state"]!="manual_review","Resolve conflicting or uncertain evidence first")
        ident = key+"/"+str(len(rows))+"/"+provider_models()[selected_provider()][0]
        prior = json.loads(db.scalar(select(Diagnosis.data).where(Diagnosis.id==ident)) or "{}")
        if prior.get("finding") and (prior["finding"]["outcome"]!="unavailable" or now-prior["at"]<60):
            return prior
        check(now-prior.get("at",0)>60,"Investigation in progress. Wait before retrying.")
        db.execute(delete(Diagnosis).where(Diagnosis.id==ident))
        db.execute(Diagnosis.__table__.insert().values(id=ident,data=canonical(dict(at=now))))
    try:
        result = await asyncio.to_thread(lambda: asyncio.run(diagnose(rows)))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503,"Fault DNA unavailable. Check the Member 3 dependencies and model settings.")
    result["at"] = now
    with writer(store) as db:
        fresh, state = current(db,key)
        check(rows==fresh and state["state"]!="manual_review")
        db.execute(update(Diagnosis).where(Diagnosis.id==ident).values(data=canonical(result)))
    return result
