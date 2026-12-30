"""Private shipping adapter. Bind to loopback and mount only the approval public key."""
import base64
from datetime import datetime
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
from typing import Literal
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
import grpc
import httpx
from pydantic import BaseModel, ConfigDict, Field

import demo_pb2 as pb
import journal as j
import retry

SECRETS = Path("/etc/recovery")
KUBE = Path("/var/run/secrets/kubernetes.io/serviceaccount")
SHIPPING = "shippingservice.boutique:50051"
api = "/lab/v1"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Target(Strict):
    environment_id: Literal["exibit-lab"]
    namespace: Literal["boutique"]
    service: Literal["shippingservice"]


class Params(Strict):
    transaction_id: UUID
    receipt_ref: UUID
    rejected_event_id: UUID
    order_revision: int = Field(strict=True, ge=1)


class Plan(Strict):
    action_id: UUID
    kind: Literal["retry_shipping"]
    environment_id: Literal["exibit-lab"]
    target: Target
    parameters: Params


class Execution(Plan):
    preview_ref: UUID
    target_revision: str = Field(min_length=1, max_length=256)
    plan_version: Literal[1]
    approved_at: str
    expires_at: str
    actor_id: UUID
    approval_assertion: str = Field(max_length=128)


def require_identity(authorization, role):
    try:
        token = (SECRETS / role).read_text().strip()
        other = (SECRETS / ("LAB_READ_TOKEN" if role == "LAB_EXEC_TOKEN" else "LAB_EXEC_TOKEN")).read_text().strip()
    except OSError:
        raise HTTPException(503, "Identity unavailable")
    if len(token) < 32 or token == other or not hmac.compare_digest(
            authorization.encode(), ("Bearer " + token).encode()):
        raise HTTPException(401, "Invalid lab identity")


def canonical(body):
    return json.dumps(body, separators=(",", ":"), sort_keys=True, ensure_ascii=True).encode()


def verify(signed, assertion):
    try:
        key = load_pem_public_key((SECRETS / "APPROVAL_VERIFY_KEY").read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError
        key.verify(base64.b64decode(assertion, validate=True), canonical(signed))
        stamps = [datetime.fromisoformat(signed[k]) for k in ("approved_at", "expires_at")]
        if any(d.tzinfo is None for d in stamps):
            raise ValueError
        return [d.timestamp() for d in stamps]
    except (InvalidSignature, OSError, ValueError, TypeError, OverflowError):
        raise HTTPException(403, "Invalid approval")


def live_revision():
    """Fail closed without live availability, recent successful RPCs and a clear alert state."""
    try:
        with httpx.Client(timeout=4, trust_env=False, verify=str(KUBE / "ca.crt")) as kube:
            dep = kube.get("https://kubernetes.default.svc/apis/apps/v1/namespaces/boutique/deployments/shippingservice",
                           headers={"Authorization": "Bearer " + (KUBE/"token").read_text().strip()}).raise_for_status().json()
        meta, state = dep["metadata"], dep["status"]
        revision = meta["uid"] + ":" + str(meta["generation"])
        image = dep["spec"]["template"]["spec"]["containers"][0]["image"]
        retry.check(meta["namespace"] == "boutique" and image.startswith("exibit-shipping:")
                    and image == os.environ.get("EXPECTED_SHIPPING_IMAGE")
                    and state["observedGeneration"] == meta["generation"]
                    and all(state.get(k) == 1 for k in ("replicas", "readyReplicas", "updatedReplicas", "availableReplicas")),
                    "shipping revision not ready")
        with httpx.Client(timeout=4, trust_env=False) as http:
            def result(query):
                return http.get("http://lab-prometheus.observability:9090/api/v1/query",
                                params={"query": query}).raise_for_status().json()["data"]["result"]
            now = time.time()
            samples = result('kube_deployment_status_replicas_available{namespace="boutique",deployment="shippingservice"}[40s]')[0]["values"]
            recent = [(ts, n) for ts, n in samples if 0 <= now-ts <= 35]
            retry.check(len(recent) >= 2 and recent[-1][0] - recent[0][0] >= 10
                        and now-recent[-1][0] < 20 and all(float(n) == 1 for _, n in recent),
                        "two fresh availability samples required")
            success = result('sum(increase(exibit_requests_total{namespace="boutique",service="checkoutservice",'
                             'span_kind="SPAN_KIND_CLIENT",operation=~".*/ShipOrder",outcome=~"OK|UNSET"}[1m])) > 0')
            retry.check(bool(success), "recent successful shipping RPC required")
            alerts = http.get("http://alertmanager.observability:9093/api/v2/alerts").raise_for_status().json()
            retry.check(not any(a["labels"].get("service") in ("checkoutservice", "shippingservice")
                                or a["labels"].get("alertname") == "LabScrapeFailed" for a in alerts),
                        "service or monitoring alert still active")
            return revision
    except (httpx.HTTPError, KeyError, IndexError, OSError, TypeError):
        raise HTTPException(503, "Shipping health could not be verified")


def ship(key, trace, fixture):
    """One fixed ShipOrder RPC. No checkout, email, cart or payment client."""
    request = pb.ShipOrderRequest(
        address=pb.Address(street_address="1 Test Street", city="Mountain View", state="CA",
                           country="United States", zip_code=94043),
        items=[pb.CartItem(product_id=fixture.split(":", 1)[1], quantity=1)])
    with grpc.insecure_channel(SHIPPING, options=(("grpc.enable_retries", 0),)) as channel:
        rpc = channel.unary_unary("/hipstershop.ShippingService/ShipOrder",
                                 request_serializer=pb.ShipOrderRequest.SerializeToString,
                                 response_deserializer=pb.ShipOrderResponse.FromString)
        return rpc(request, timeout=5, metadata=(("x-exibit-transaction-id", key),
                   ("traceparent", f"00-{trace}-{secrets.token_hex(8)}-01"))).tracking_id


@app.exception_handler(ValueError)
def refused(_, exc):
    return JSONResponse(status_code=409, content={"detail": str(exc) if isinstance(exc, retry.Blocked)
                                                  else "Invalid transaction or state"})


@app.exception_handler(sqlite3.Error)
def storage_failure(_, exc):
    return JSONResponse(status_code=503, content={"detail": "Reconcile by action ID before proceeding"})


@app.get(api + "/orders/{key}")
def inspect_order(key: UUID, authorization: str = Header(default="")):
    require_identity(authorization, "LAB_READ_TOKEN")
    with j.transaction() as db:
        return retry.order(db, str(key))


@app.get(api + "/health")
def health(authorization: str = Header(default="")):
    require_identity(authorization, "LAB_READ_TOKEN")
    revision = live_revision()
    ts = j.utc(time.time())
    return dict(environment_id=j.ENV, checked_at=ts, cluster_context="kind-exibit-lab",
                namespace="boutique", target_revision=revision,
                services=[dict(service=j.SERVICE, state="healthy", sampled_at=ts,
                               probe_ref="prometheus:checkoutservice/ShipOrder")])


@app.get(api + "/operations/{action}")
def lookup(action: UUID, authorization: str = Header(default="")):
    require_identity(authorization, "LAB_READ_TOKEN")
    result = retry.operation(str(action))
    if result is None:
        raise HTTPException(404, "No operation recorded")
    return result


@app.post(api + "/preview")
def preview(plan: Plan, authorization: str = Header(default="")):
    require_identity(authorization, "LAB_EXEC_TOKEN")
    data = plan.model_dump(mode="json")
    with j.transaction() as db:
        retry.eligible(db, data["parameters"])
    p = retry.preview(data, live_revision())
    return {**data, "preview_ref": p["ref"], "plan_version": 1, "target_revision": p["target"],
            "expires_at": j.utc(p["expires"]), "scope": "one synthetic shipment",
            "estimated_effect": {"max_shipments": 1, "new_payments": 0},
            "checks": ["receipt", "explicit rejection", "retained input", "shipping readiness", "clear alerts"]}


@app.post(api + "/execute", status_code=202)
def execute(request: Execution, authorization: str = Header(default="")):
    require_identity(authorization, "LAB_EXEC_TOKEN")
    signed = request.model_dump(mode="json", exclude={"approval_assertion"})
    approved, expires = verify(signed, request.approval_assertion)
    action = signed["action_id"]
    body = {key: signed[key] for key in Plan.model_fields}
    # An exact replay is a lookup, even if health or expiry changed after dispatch.
    prior = retry.operation(action)
    target = signed["target_revision"] if prior else live_revision()
    claim = retry.claim(body, signed, target, approved, expires)
    if claim:
        tracking = None
        try:
            tracking = ship(claim["id"], claim["trace"], claim["fixture"])
        except grpc.RpcError:
            pass
        finally:
            retry.finish(action, tracking)
    return retry.operation(action)


def start():
    if not (j.ROOT / "orders.db").is_file():
        raise RuntimeError("Expected existing journal")
    retry.init()
    return app
