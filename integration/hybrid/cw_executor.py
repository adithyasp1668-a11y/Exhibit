"""Loopback only, one disposable CustomWorks project and one approved manifest."""
import base64
from contextlib import closing
from datetime import datetime, timezone
import json
import re
import secrets
import sqlite3
import threading
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from fastapi import Depends, FastAPI, Header, HTTPException

from integration.hybrid.cw_worker import BASE, HEAD

SERVICE = "customworks-api"
FIX = dict(type="set_config", key="PORT", from_value="4001", to_value="4000")
ORDER = dict(workspace="customworks", environment="staging", service=SERVICE, base_revision=BASE, change=FIX)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def executor(token, public_key, policy_revision, journal, worker, check_ci):
    """Never accept a path, repo, command, deployment target or image from HTTP."""
    if len(token) < 32 or not token.isascii():
        raise ValueError("Dedicated token required")

    def auth(authorization: str = Header("")):
        if not secrets.compare_digest(authorization.encode(), ("Bearer " + token).encode()):
            raise HTTPException(401)

    app = FastAPI(dependencies=[Depends(auth)], docs_url=None, redoc_url=None, openapi_url=None)
    lock = threading.Lock()
    previews = {}
    with closing(sqlite3.connect(journal)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, digest TEXT, state TEXT)")

    def validate(body):
        plan = body.get("plan_id")
        try:
            if str(UUID(plan)) != plan or any(body.get(k) != v for k, v in ORDER.items()):
                raise ValueError
        except (AttributeError, TypeError, ValueError):
            raise HTTPException(403) from None
        return plan

    def base_ready():
        reading = worker("read")
        return (reading["sha"], reading["port"], reading["healthy"]) == (BASE, "4001", False)

    @app.post("/v2/preview")
    def preview(body: dict):
        plan = validate(body)
        if set(body) != {*ORDER, "plan_id"}:
            raise HTTPException(422)
        with lock:
            if not check_ci() or not base_ready():
                raise HTTPException(409)
            ref = previews.setdefault(plan, secrets.token_hex(24))
            return dict(plan_id=plan, preview_ref=ref, base_revision=BASE,
                        tests=[dict(name="Catalogue control and base", ok=True,
                                    detail="4000 passed before the fault. Now 4000 refuses and 4001 serves the test product."),
                               dict(name="PR 46", ok=True, detail=f"Security CI passed for {HEAD}. Only the staging port changes.")],
                        rollback="Stop and remove the disposable project. Do not merge or retry automatically.")

    @app.get("/v2/operations/{plan}")
    def lookup(plan: str):
        with closing(sqlite3.connect(journal)) as db:
            row = db.execute("SELECT state FROM operations WHERE id=?", (plan,)).fetchone()
        if not row:
            raise HTTPException(404)
        return dict(plan_id=plan, state=row[0])

    @app.post("/v2/execute")
    def execute(body: dict):
        plan = validate(body)
        if set(body) != {*ORDER, "plan_id", "kind", "plan_digest", "preview_ref", "policy_revision",
                         "approved_by", "approved_at", "expires_at", "approval_assertion"}:
            raise HTTPException(422)
        try:
            signature = base64.b64decode(body.pop("approval_assertion"), validate=True)
            public_key.verify(signature, canonical(body))
            UUID(body["approved_by"])
            approved = datetime.fromisoformat(body["approved_at"])
            expires = datetime.fromisoformat(body["expires_at"])
            if (not approved.tzinfo or not expires.tzinfo or body["kind"] != "v2_change"
                    or body["policy_revision"] != policy_revision
                    or not re.fullmatch("[0-9a-f]{64}", body["plan_digest"])):
                raise ValueError
        except (InvalidSignature, AttributeError, TypeError, ValueError):
            raise HTTPException(403) from None

        def current():
            return approved <= datetime.now(timezone.utc) < expires and (expires-approved).total_seconds() <= 900

        with lock, closing(sqlite3.connect(journal)) as db:
            old = db.execute("SELECT digest FROM operations WHERE id=?", (plan,)).fetchone()
            if old:
                if old[0] != body["plan_digest"]:
                    raise HTTPException(409)
                return lookup(plan)
            if not current() or not previews.get(plan) or previews[plan] != body["preview_ref"]:
                raise HTTPException(403)
            if not check_ci() or not base_ready() or not current():
                raise HTTPException(409)
            # Record uncertainty before any side effect. A crash must never cause a second dispatch.
            with db:
                db.execute("INSERT INTO operations VALUES (?, ?, 'unknown')", (plan, body["plan_digest"]))
            try:
                result = worker("repair " + expires.isoformat())
            except Exception:
                return lookup(plan)
            if (result["sha"], result["port"], result["healthy"]) == (HEAD, "4000", True):
                with db:
                    db.execute("UPDATE operations SET state='applied' WHERE id=?", (plan,))
            return lookup(plan)

    return app
