"""Isolated replay client. Its per-case config is stored with the case, never written to GitHub."""
import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

import httpx

from .cases import Conflict, Forbidden
from .schemas import CodeFix
from .tools.mapped_source import practice_replay

PATH = "integration/customworks/recording/client.json"
ROOT = Path(__file__).resolve().parents[2]
REVISION = "99544ee2de40da0eb73cdc492e0bb562b684d481"
SERVICE = "customworks-header-lab"


def _plan(inc):
    review = inc.source_review
    if not (practice_replay(inc.service) and inc.data_source == "simulated" and review and
            review.repository.lower() == "arnavpaniya/customworks" and review.revision == REVISION and
            review.path == "backend/routes/orders.js" and review.signal == "IDEMPOTENCY_KEY_REQUIRED" and
            any(x.startswith("LOG-") for x in review.runtime) and any(x.startswith("TRACE-") for x in review.runtime)):
        raise Conflict("The isolated checkout recording, source revision, log and trace must agree.")
    cited = {ref for c in inc.causes[0].claims if c.status == "supported" for ref in c.exhibits}
    if review.exhibit_id not in cited or not cited.intersection(review.runtime):
        raise Conflict("The diagnosis needs citations to both source and recorded evidence.")
    original = (ROOT / PATH).read_text(encoding="utf-8")
    if json.loads(original) != {"idempotency": "off"}:
        raise Conflict("The practice client baseline changed.")
    updated = original.replace('"off"', '"per_checkout"')
    return original, updated


def _request(config, checkout):
    # Build the outgoing request only. No HTTP transport, credential, order or payment.
    headers = {}
    if json.loads(config)["idempotency"] == "per_checkout":
        headers["Idempotency-Key"] = checkout
    return httpx.Request("POST", "https://practice.invalid/api/orders/checkout", headers=headers)


def verify(config):
    key = uuid4().hex
    first, retry, other = [_request(config, k).headers.get("Idempotency-Key", "") for k in (key, key, uuid4().hex)]
    # Header format enforced by the pinned orders.js checkout guard.
    if not re.fullmatch(r"[A-Za-z0-9._:-]{8,200}", first) or first != retry or first == other:
        raise Conflict("Practice client failed header validation or retry isolation.")
    return "Request checks passed. Valid header, same key on retry, different key for a new checkout. No request sent."


def run(code, incident_id, actor, step, fix_id=None):
    with code.store.unit() as unit:
        inc = code._case(unit, incident_id)
        code._ready(inc)
        before, after = _plan(inc)
        diff = code._diff(before, after, PATH)
        digest = hashlib.sha256(diff.encode()).hexdigest()
        if step == "preview":
            if inc.code_fix and inc.code_fix.status not in ("closed", "blocked"):
                raise Conflict("Reload to review the current plan.")
            if _request(before, uuid4().hex).headers.get("Idempotency-Key"):
                raise Conflict("The baseline no longer reproduces the missing header.")
            note = verify(after)
            fix = CodeFix(id="LAB-" + uuid4().hex[:12], repository="arnavpaniya/Exhibit", path=PATH,
                          before=before, after=after, diff=diff, reason="Set a stable key per practice checkout.",
                          author=actor, created_at=code.cases.now(), base_revision=REVISION, file_version=digest,
                          note=note, tests="passed")
            return code._save(unit, inc, fix, "code_fix_dry_run", actor, sandbox=True)
        fix = code._fix(inc, fix_id, "checked" if step == "deploy" else "working")
        if (fix.file_version, fix.path, fix.diff, fix.after, fix.before, fix.base_revision) != (digest, PATH, diff, after, before, REVISION):
            raise Conflict("The reviewed practice diff has changed.")
        if step == "deploy":
            if actor in (inc.submitted_by, fix.author):
                raise Forbidden("Another operator must approve the practice deployment.")
            fix.status, fix.decided_by = "working", actor
            fix.settled_by, fix.settled_at = actor, code.cases.now()
        elif step != "check":
            raise Conflict("Unknown practice operation")
        # A subsequent check reloads the active per-case configuration from the store.
        fix.note = verify(fix.after)
        return code._save(unit, inc, fix, "practice_" + step, actor, sandbox=True, digest=digest)
