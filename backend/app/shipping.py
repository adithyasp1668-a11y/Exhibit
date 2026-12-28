"""One human-approved shipping retry, with durable claims and independent reads."""
import base64
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from fastapi import APIRouter, Depends, Header, HTTPException
import httpx
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from .api.deps import get_store
from .auth import require_reviewer, load_reviewers
from .db import ShippingPlan as Plan
from .purchases import canonical, case_id, current, writer, guard, check
from . import safety

router = APIRouter(prefix="/orders")
ENV = "exibit-lab"


def lab(path, body=None):
    read, run = os.getenv("LAB_READ_TOKEN",""), os.getenv("LAB_EXEC_TOKEN","")
    token = read if body is None else run
    check(min(len(read),len(run)) >= 32 and read != run and
          not {read,run}.intersection([*load_reviewers(),os.getenv("EVENT_TOKEN")]),
          "Configure separate lab read and execution identities",503)
    try:
        url = guard().destination(os.environ["LAB_ADAPTER_URL"]) + "/lab/v1" + path
        reply = httpx.request("GET" if body is None else "POST", url, json=body,
                              headers={"Authorization":"Bearer "+token}, timeout=25, trust_env=False)
        if reply.status_code == 409:
            raise HTTPException(409,"Adapter refused this order. Check retained inputs, revision and health.")
        if reply.status_code == 404 and path.startswith("/operations/"):
            raise HTTPException(404,"The lab has no record of this shipment. It is not sent again.")
        result = reply.raise_for_status().json()
        check(isinstance(result,dict),"Invalid adapter response",502)
        return result
    except (KeyError, ValueError, httpx.HTTPError):
        raise HTTPException(503,"Lab unavailable. Reconcile by action ID before proceeding.")


def signature(payload):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    try:
        key = load_pem_private_key(Path(os.environ["APPROVAL_SIGNING_KEY_FILE"]).read_bytes(), None)
        check(isinstance(key,Ed25519PrivateKey),"Expected Ed25519 key",503)
        return base64.b64encode(key.sign(canonical(payload).encode())).decode()
    except (KeyError, ValueError, OSError, TypeError):
        raise HTTPException(503,"Approval signing key unavailable")


def eligible(db, key):
    rows, view = current(db,key)
    check(view["state"] == "rejected" and len(rows)==5 and view["payment_count"]==1)
    return rows[-1]


@router.get("/health")
def health(actor=Depends(require_reviewer)):
    result = lab("/health")
    check(result.get("environment_id")==ENV and result.get("cluster_context")=="kind-exibit-lab"
          and result.get("namespace")=="boutique" and any(
              s["service"]=="shippingservice" and s["state"]=="healthy" for s in result.get("services",[])),
          "Shipping readiness is not verified",503)
    return {"checked_at":result["checked_at"],"state":"healthy"}


def healthy():
    """A fresh answer that shipping works. Silence is not health."""
    try:
        checked_at = datetime.fromisoformat(health()["checked_at"])
        # The lab's clock may be a little ahead of ours.
        return abs((datetime.now(timezone.utc) - checked_at).total_seconds()) <= 60
    except (HTTPException, KeyError, TypeError, ValueError):
        return False


def look(key):
    """The lab's own record of the order and its health, for the safeguards."""
    try:
        remote = lab("/orders/"+key)
    except HTTPException:
        return safety.Seen(None, False)
    return safety.Seen(remote, healthy())


def prepare(order, store):
    key = str(order)
    with store.engine.connect() as db:
        safety.require(safety.judge(db, key))  # refuse on our own records before asking the lab
        last = eligible(db,key)
    seen = look(key)
    with store.engine.connect() as db:
        checked = safety.judge(db, key, seen)
        safety.require(checked)
    action = str(uuid4())
    request = dict(action_id=action, environment_id=ENV, kind="retry_shipping",
                   target=dict(environment_id=ENV,namespace="boutique",service="shippingservice"),
                   parameters=dict(transaction_id=key, order_revision=5, receipt_ref=last["receipt_ref"],
                                   rejected_event_id=last["event_id"]))
    p = lab("/preview", request)
    check(all(p.get(k)==v for k,v in request.items()) and p.get("plan_version")==1
          and p.get("estimated_effect")=={"max_shipments":1,"new_payments":0}
          and all(p.get(k) for k in ("target_revision","expires_at","preview_ref","checks","scope")),
          "Preview failed scope checks")
    return dict(p, safety=checked)


@router.post("/{order}/preview")
def preview(order:UUID, store=Depends(get_store), actor=Depends(require_reviewer)):
    key = str(order)
    p = prepare(order, store)
    action = p["action_id"]
    with writer(store) as db:
        check(eligible(db,key)["event_id"] == p["parameters"]["rejected_event_id"])
        db.execute(Plan.__table__.insert().values(id=action,purchase=key,state="preview",
                   data=canonical(dict(preview=p,reviewer=actor))))
    return {k:p[k] for k in ("action_id","preview_ref","target_revision","expires_at","scope","checks","estimated_effect")}


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    preview_ref: UUID
    target_revision: str
    reason: str = Field(min_length=5,max_length=400)
    accept_rejection: bool = Field(strict=True)


def require_legacy_order(db, key):
    from .records import get_case
    from .purchases import case_id
    case = get_case(db, case_id(key))
    check(not case["job_id"] and not case["review"] and case["evidence_version"] == 1,
          "Use the reviewed case workflow", 403)


def trail(db, key, aid, actor, state, reason="", step=None):
    from . import records
    records.trail(db, case_id(key), "retry_"+state,
                  dict(actor_id=actor, action_id=aid, transaction_id=key, reason=reason, step=step))


@contextmanager
def keep_refusals(store, key, aid, actor, step):
    """An attempt that is stopped belongs in the audit trail too."""
    try:
        yield
    except HTTPException as refusal:
        if refusal.status_code not in (404, 422):
            with writer(store) as db:
                trail(db, key, aid, actor, "denied", refusal.detail, step)
        raise


def sign_plan(plan, actor):
    now = datetime.now(timezone.utc)
    check(now < datetime.fromisoformat(plan["expires_at"]) <= now + timedelta(seconds=180))
    fields = ("action_id", "kind", "environment_id", "target", "parameters",
              "preview_ref", "target_revision", "plan_version", "expires_at")
    payload = {key: plan[key] for key in fields}
    payload.update(actor_id=str(uuid5(NAMESPACE_URL, ENV + "/" + actor)), approved_at=now.isoformat())
    payload["approval_assertion"] = signature(payload)
    return payload


def record(db, key, aid):
    row = db.execute(select(Plan.state,Plan.data).where(Plan.id==aid,Plan.purchase==key)).first()
    check(row,"Unknown plan",404)
    return row.state,json.loads(row.data)


@router.post("/{order}/actions/{action}/approve")
def approve(order:UUID, action:UUID, approval:Approval, actor=Depends(require_reviewer),store=Depends(get_store)):
    key, aid = str(order),str(action)
    seen = look(key)
    with keep_refusals(store, key, aid, actor, "approve"), writer(store) as db:
        last = eligible(db,key)
        state, doc = record(db,key,aid)
        check("binding" not in doc, "Use the case action route", 403)
        require_legacy_order(db, key)
        p = doc["preview"]
        p["safety"] = safety.judge(db, key, seen, doc)
        safety.require(p["safety"])
        now = datetime.now(timezone.utc)
        check(state=="preview" and actor==doc["reviewer"] and approval.accept_rejection and
              str(approval.preview_ref)==p["preview_ref"] and approval.target_revision==p["target_revision"]
              and last["event_id"]==p["parameters"]["rejected_event_id"] and
              now < datetime.fromisoformat(p["expires_at"]) <= now+timedelta(seconds=180))
        payload = sign_plan(p, actor)
        doc.update(signed=payload, reason=approval.reason)
        db.execute(update(Plan).where(Plan.id==aid).values(state="approved",data=canonical(doc)))
        trail(db, key, aid, actor, "approved", approval.reason)
    return dict(action_id=aid,state="approved")


@router.post("/{order}/actions/{action}/execute",status_code=202)
def execute(order:UUID,action:UUID,idempotency_key:str=Header(""),
            actor=Depends(require_reviewer),store=Depends(get_store)):
    key, aid = str(order),str(action)
    check(idempotency_key==aid,"Use the action ID as the idempotency key",422)
    seen = look(key)
    with keep_refusals(store, key, aid, actor, "execute"), writer(store) as db:
        state, doc = record(db,key,aid)
        check("binding" not in doc, "Use the case action route", 403)
        require_legacy_order(db, key)
        check(doc["reviewer"]==actor and state in ("approved","submitted","verified"),"Approval required",403)
        if state!="approved":
            return dict(action_id=aid,state=state)
        safety.require(safety.judge(db, key, seen, doc))
        rows, view = current(db,key)
        check(view["action_id"]==aid)
        signed = doc["signed"]
        check(view["state"]=="awaiting_verification" and len(rows)==5 and
              rows[-1]["event_id"]==signed["parameters"]["rejected_event_id"] and
              datetime.now(timezone.utc)<datetime.fromisoformat(signed["expires_at"]))
        db.execute(update(Plan).where(Plan.id==aid).values(state="submitted"))
        trail(db, key, aid, actor, "executing")
    # Never resend after an uncertain response, including a process crash.
    try:
        lab("/execute",signed)
    except HTTPException as answer:
        with writer(store) as db:
            trail(db, key, aid, actor, "unknown", answer.detail)
        raise
    # The sender delivers the final three events asynchronously. Verification is read-only.
    return dict(action_id=aid,state="submitted")


@router.post("/{order}/actions/{action}/verify", name="verify")
def check_result(order:UUID,action:UUID,actor=Depends(require_reviewer),store=Depends(get_store)):
    with store.engine.connect() as db:
        record(db, str(order), str(action))
    try:
        return verify(order, action, actor, store)
    except HTTPException as answer:
        with writer(store) as db:
            trail(db, str(order), str(action), actor, "unverified", answer.detail)
        raise


def verify(order, action, actor, store):
    key,aid = str(order),str(action)
    with store.engine.connect() as db:
        state,doc = record(db,key,aid)
        check(state in ("submitted","verified"))
        if state == "verified":
            return dict(action_id=aid, state="verified")
    operation = lab("/operations/"+aid)
    remote = lab("/orders/"+key)
    params = doc["signed"]["parameters"]
    check(operation.get("action_id")==aid and operation.get("state")=="verified" and
          remote==operation.get("result") and remote.get("transaction_id")==key and
          remote.get("receipt_ref")==params["receipt_ref"] and remote.get("payment_calls")==1 and
          remote.get("shipment_count")==1 and remote.get("tracking_ref") and remote.get("confirmed") is True
          and remote.get("dispatch_state")=="acknowledged" and remote.get("revision")==8,
          "Shipment outcome uncertain. Reconcile manually and do not retry.")
    with writer(store) as db:
        rows, view = current(db,key)
        check(view["state"]!="manual_review" and len(rows)==8 and
              rows[-1]["tracking_ref"]==remote["tracking_ref"] and
              operation.get("evidence_refs")==[params["rejected_event_id"],rows[-1]["trace_id"]],
              "Waiting for matching recovery events. Verify again without executing.")
        doc.update(operation=operation,verified_by=actor)
        db.execute(update(Plan).where(Plan.id==aid,Plan.state=="submitted").values(state="verified",data=canonical(doc)))
        if "binding" not in doc:  # the case workflow writes its own, with the state of the service
            trail(db, key, aid, actor, "verified")
    return dict(action_id=aid,state="verified")
