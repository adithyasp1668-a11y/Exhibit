"""One change, from a person's proposal to independent proof that it helped.

    proposed -> approved -> executing -> applied -> verified
    blocked     rejected    unknown                 not_recovered
                expired     failed
                invalidated

- A plan is bound to one service, base revision, change, test result, policy revision and expiry. Its digest covers all
  of them, and a decision names the digest that the person saw.
- Every limit is checked again when it is approved and when it is sent, with fresh readings.
- It is sent once. The claim is saved before the executor is called, so neither a second click nor a restart sends it
  again. A lost answer is unknown and blocks every other change of that service until somebody knows.
- "applied" is what the executor says. "verified" needs later readings from a source, which has another credential.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastapi import HTTPException
from sqlalchemy import func, insert, select, update

from ..sessions import roles_for
from ..shipping import signature
from . import base, executor
from .contract import Decision, Execution, PlanIn, Settlement
from .incidents import Incidents, observations
from .policy import Policy, find
from .tables import PlanRow

LIVE = ("approved", "executing", "unknown", "applied")
OPEN = ("proposed", "approved")
STUCK = timedelta(seconds=60)  # longer than the executor may take to answer
LATE = timedelta(seconds=60)  # allowed for between the executor's clock and ours
PROOFS = 2  # healthy request checks in a row, so that one lucky answer proves nothing
GRACE = timedelta(seconds=60)  # a new version may still be starting
BOUND = ("plan_id", "workspace", "environment", "incident_id", "service", "check_service", "base_revision", "change",
         "evidence_ids", "policy_revision", "preview_ref", "tests", "rollback", "expires_at", "proposed_by")


class Plans:
    def __init__(self, incidents: Incidents, may_review: Callable[[str, str], bool]) -> None:
        self.incidents, self.may_review = incidents, may_review
        self._engine, self._write = incidents._engine, incidents._write

    # -- proposing ----------------------------------------------------------------------------

    def propose(self, workspace: str, incident_id: str, given: PlanIn, actor: str) -> Dict[str, Any]:
        """Has the executor test the change in isolation. Nothing is changed, whatever comes out."""
        with self._engine.connect() as db:
            row = self.incidents.row(db, workspace, incident_id)
            base.need(not row.closed_at, "This incident is closed.")
            policy = find(workspace, row.environment)
            base.need(policy.mode != "observe", f"{row.environment} is read-only. Its policy does not allow proposals.")
            against = policy.permits(given)
            base.need(not against, " ".join(against))
            self.incidents.cited(db, row, given.evidence_ids)
            if row.environment == "test-shop" and os.getenv("EXHIBIT_SHOP_RECOVERY") == "1":
                items = self.incidents.evidence(db, row, given.evidence_ids)
                failed = [e for e in items if e["kind"] == "event" and e["source"] == "checkout-lab"
                          and e["healthy"] is False]
                base.need(len(failed) == 1 and len(given.evidence_ids) == 2 and failed[0]["evidence_id"] in given.evidence_ids
                          and (given.check_service or given.service) == given.service
                          and any(e["evidence_id"] in given.evidence_ids and e["kind"] == "request"
                                  and e["service"] == given.service and e["source"] == "checkout-lab"
                                  and e["healthy"] is False and e["deployed_sha"] == given.base_revision
                                  and "trace://" + ((e["probe"] or {}).get("trace_id") or "") == failed[0]["evidence_ref"]
                                  for e in items), "Select the failed checkout and its matching request.")
            doc = {
                "plan_id": str(uuid4()), "workspace": workspace, "environment": row.environment, "incident_id": row.id,
                "service": given.service, "check_service": given.check_service or given.service,
                "base_revision": given.base_revision, "change": given.change.model_dump(mode="json"),
                "evidence_ids": given.evidence_ids, "policy_revision": policy.revision, "proposed_by": actor,
            }
            now = self._readings(db, doc)
            base.need(all(item["ok"] for item in now), base.failed(now))
        tested = executor.preview(policy, {key: doc[key] for key in (
            "plan_id", "workspace", "environment", "service", "base_revision", "change")})
        at = base.now()
        doc.update(preview_ref=tested.preview_ref, tests=[test.model_dump() for test in tested.tests], rollback=tested.rollback,
                   expires_at=(at + timedelta(seconds=policy.plan_valid_s)).isoformat())
        doc.update(digest=base.digest({key: doc[key] for key in BOUND}), reason=given.reason, proposed_at=at.isoformat())
        wrong = [test.name for test in tested.tests if not test.ok]
        state = "blocked" if wrong else "proposed"
        doc["detail"] = f"The test {', '.join(wrong)} failed, so this can't be approved." if wrong else ""
        with self._write() as db:
            db.execute(insert(PlanRow).values(
                id=doc["plan_id"], workspace=workspace, environment=row.environment, service=given.service, incident_id=row.id,
                state=state, created_at=at.isoformat(), expires_at=doc["expires_at"], data=base.canonical(doc)))
            self._note(db, doc, actor, "proposal", state, given.reason, change=doc["change"], base_revision=doc["base_revision"],
                       plan_digest=doc["digest"], evidence_ids=doc["evidence_ids"], policy_revision=doc["policy_revision"])
        return self.get(workspace, doc["plan_id"], actor)

    # -- the limits ---------------------------------------------------------------------------

    def _seen(self, db: Any, doc: Dict[str, Any], service: str, kind: Optional[str] = None, since: str = "") -> List[Dict[str, Any]]:
        return observations(db, doc["workspace"], doc["environment"], since, None, service, kind)

    def _readings(self, db: Any, doc: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Whether the world is still as it was when the change was proposed."""
        change, service, seen = doc["change"], doc["service"], self._seen(db, doc, doc["service"])
        deployed = next((item for item in seen if item["deployed_sha"]), None)
        checks = [base.check(
            "base_revision", deployed and not deployed["stale"] and deployed["deployed_sha"] == doc["base_revision"],
            f"{service} runs the revision that this change was made for.",
            f"No source reported which revision of {service} runs." if not deployed else
            f"The last report of the running revision of {service} is too old." if deployed["stale"] else
            f"{service} runs another revision than this change was made for.")]
        if change["type"] == "set_config":
            key = change["key"]
            shown = next((item for item in seen if key in item["config"]), None)
            checks.append(base.check(
                "running_setting", shown and not shown["stale"] and shown["config"][key] == change["from_value"],
                f"{key} still has the value that this change replaces.",
                f"No source reported the running value of {key}." if not shown else
                f"The last report of {key} is too old." if shown["stale"] else f"{key} no longer has the value to replace."))
        asked = self._seen(db, doc, doc["check_service"], "request")
        newest = asked[0] if asked else None
        if doc["environment"] == "test-shop" and os.getenv("EXHIBIT_SHOP_RECOVERY") == "1":
            checks.append(base.check("checkout", newest and newest["source"] == "checkout-lab"
                                     and newest["evidence_id"] in doc["evidence_ids"],
                                     "The same checkout still needs recovery.", "The active checkout changed."))
        checks.append(base.check(
            "still_failing", newest and not newest["stale"] and not newest["healthy"],
            f"The request check of {doc['check_service']} still fails.",
            f"No source repeated a customer's request to {doc['check_service']}." if not newest else
            f"The last request check of {doc['check_service']} is too old." if newest["stale"] else
            f"Requests to {doc['check_service']} work again, so this change is not needed."))
        return checks

    def _checks(self, db: Any, row: Any, doc: Dict[str, Any], policy: Policy) -> List[Dict[str, Any]]:
        """Everything that must hold when a plan is approved, and again when it is sent."""
        incident = self.incidents.row(db, row.workspace, row.incident_id)
        cause = self.incidents.cause(incident)
        other = db.scalar(select(func.count()).select_from(PlanRow).where(
            PlanRow.workspace == row.workspace, PlanRow.environment == row.environment, PlanRow.service == row.service,
            PlanRow.id != row.id, PlanRow.state.in_(LIVE)))
        against = policy.permits(PlanIn.model_validate({**{key: doc[key] for key in (
            "service", "check_service", "base_revision", "change", "evidence_ids")}, "reason": doc["reason"]}))
        if policy.mode != "controlled":
            against.append(f"The policy of {row.environment} does not allow changes right now.")
        return [
            base.check("not_expired", base.now() < datetime.fromisoformat(row.expires_at), "The test result is still valid.",
                       "The time for this plan ran out. Propose the change again."),
            base.check("policy", not against and policy.revision == doc["policy_revision"], "The policy allows this change.",
                       " ".join(against) or "The policy changed after this was proposed. Propose the change again."),
            base.check("tests", all(test["ok"] for test in doc["tests"]), "Every test in isolation passed.", "A test failed."),
            base.check("diagnosis", cause and cause["service"] == row.service and not incident.closed_at,
                       f"A person confirmed {row.service} as the cause.",
                       "No person has confirmed the cause yet." if not cause else
                       "The incident is closed." if incident.closed_at else
                       f"A person named {cause['service']} as the cause, which this change does not touch."),
            base.check("one_change", not other, f"No other change of {row.service} is under way.",
                       f"Another change of {row.service} is under way."),
            *self._readings(db, doc),
        ]

    # -- deciding and sending -----------------------------------------------------------------

    def _row(self, db: Any, workspace: str, plan_id: str) -> Any:
        row = db.execute(select(PlanRow).where(PlanRow.workspace == workspace, PlanRow.id == plan_id)).first()
        base.need(row, "Unknown plan", 404)
        return row

    @staticmethod
    def _note(db: Any, doc: Dict[str, Any], actor: str, kind: str, result: str, reason: str = "", **data: Any) -> None:
        base.note(db, doc["workspace"], doc["environment"], actor, kind, result, reason, doc["incident_id"], doc["plan_id"], **data)

    @staticmethod
    def _save(db: Any, row: Any, doc: Dict[str, Any], state: str) -> None:
        db.execute(update(PlanRow).where(PlanRow.id == row.id).values(state=state, data=base.canonical(doc)))

    def _attempt(self, workspace: str, plan_id: str, actor: str, kind: str, step: Callable[[Any, Any, Dict[str, Any]], Any]) -> Any:
        """Runs one step in one database transaction. A refused attempt changes nothing but the audit trail.

        Plans whose time, policy or approver is gone lapse first, so no step below ever sees one as open.
        """
        refusal = None
        with self._write() as db:
            self._lapse(db, workspace)
            row = self._row(db, workspace, plan_id)
            doc = json.loads(row.data)
            try:
                with db.begin_nested():
                    result = step(db, row, doc)
            except HTTPException as error:
                refusal = error
                self._note(db, doc, actor, kind, "refused", str(error.detail))
        if refusal:
            raise refusal
        return result

    def decide(self, workspace: str, plan_id: str, given: Decision, actor: str) -> Dict[str, Any]:
        approve = given.decision == "approve"

        def step(db: Any, row: Any, doc: Dict[str, Any]) -> None:
            base.need(given.plan_digest == doc["digest"], "This is not the plan that you saw. Read it again.")
            if not approve:
                base.need(row.state in OPEN, f"This plan is already {row.state.replace('_', ' ')}.")
                doc["detail"] = given.reason
                self._save(db, row, doc, "rejected")
                self._note(db, doc, actor, "rejection", "rejected", given.reason)
                return
            base.need(row.state == "proposed", doc["detail"] or f"This plan is already {row.state.replace('_', ' ')}.")
            policy = find(workspace, row.environment)
            base.need(not policy.separate_approver or actor != doc["proposed_by"],
                      "Somebody else has to approve a change that you proposed.", 403)
            checks = self._checks(db, row, doc, policy)
            base.need(all(item["ok"] for item in checks), base.failed(checks))
            at = base.now().isoformat()
            doc.update(approved_by=actor, approved_at=at, signed=self._sign(doc, actor, at))
            self._save(db, row, doc, "approved")
            self._note(db, doc, actor, "approval", "approved", given.reason, plan_digest=doc["digest"], checks=checks)

        self._attempt(workspace, plan_id, actor, "approval" if approve else "rejection", step)
        return self.get(workspace, plan_id, actor)

    @staticmethod
    def _sign(doc: Dict[str, Any], actor: str, at: str) -> Dict[str, Any]:
        """What the executor gets. A name is replaced by a stable ID, because it need not know who works here."""
        said = {key: doc[key] for key in ("plan_id", "workspace", "environment", "service", "base_revision", "change",
                                          "preview_ref", "policy_revision", "expires_at")}
        said.update(kind="v2_change", plan_digest=doc["digest"], approved_at=at,
                    approved_by=str(uuid5(NAMESPACE_URL, f"{doc['workspace']}/{actor}")))
        return {**said, "approval_assertion": signature(said)}

    def execute(self, workspace: str, plan_id: str, given: Execution, actor: str) -> Dict[str, Any]:
        def claim(db: Any, row: Any, doc: Dict[str, Any]) -> Any:
            base.need(given.plan_digest == doc["digest"], "This is not the plan that was approved. Read it again.")
            if doc.get("dispatched_at"):
                return None  # it was sent already, so this is only a question about it
            base.need(row.state == "approved", doc["detail"] or "This plan is not approved.")
            policy = find(workspace, row.environment)
            checks = self._checks(db, row, doc, policy)
            base.need(all(item["ok"] for item in checks), base.failed(checks))
            doc.update(dispatched_by=actor, dispatched_at=base.now().isoformat())
            self._save(db, row, doc, "executing")
            self._note(db, doc, actor, "execution", "started", plan_digest=doc["digest"])
            return policy, doc["signed"]

        claimed = self._attempt(workspace, plan_id, actor, "execution", claim)
        if claimed:
            self._answered(workspace, plan_id, executor.execute(*claimed), actor)
        return self.get(workspace, plan_id, actor)

    def _answered(self, workspace: str, plan_id: str, answer: executor.Operation, actor: str) -> None:
        state = {"applied": "applied", "refused": "failed", "unknown": "unknown", "in_progress": "executing"}[answer.state]
        with self._write() as db:
            row = self._row(db, workspace, plan_id)
            if row.state not in ("executing", "unknown") or state == row.state:
                return
            doc = json.loads(row.data)
            doc["detail"] = answer.detail
            if state == "applied":
                doc["applied_at"] = base.now().isoformat()
            self._save(db, row, doc, state)
            self._note(db, doc, actor, "execution", {"failed": "not_applied"}.get(state, state), answer.detail)

    # -- finding out what happened ------------------------------------------------------------

    def _proof(self, db: Any, doc: Dict[str, Any]) -> Dict[str, Any]:
        """Reads what sources saw after the change was applied. The executor's word counts for nothing here."""
        since, change, service = doc["applied_at"], doc["change"], doc["service"]

        def later(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            # A source's clock may run ahead, so a reading that was already here proves nothing either.
            return [item for item in items if item["received_at"] > since]

        seen = later(self._seen(db, doc, service, since=since))
        asked = later(self._seen(db, doc, doc["check_service"], "request", since))[:PROOFS]
        if doc["environment"] == "test-shop" and os.getenv("EXHIBIT_SHOP_RECOVERY") == "1":
            original = next((e for e in self._seen(db, doc, service, "request")
                             if e["evidence_id"] in doc["evidence_ids"] and e["source"] == "checkout-lab"
                             and e["healthy"] is False), None)
            trace = (original["probe"] or {}).get("trace_id") if original else None
            asked = [e for e in asked if trace and e["source"] == "checkout-lab"
                     and (e["probe"] or {}).get("trace_id") == trace and e["deployed_sha"] == doc["base_revision"]]
            seen = asked
        if change["type"] == "set_config":
            what, wanted = change["key"], change["to_value"]
            shown = next((item for item in seen if what in item["config"]), None)
            value = shown and shown["config"][what]
        else:
            what, wanted = "the revision", change["revision"]
            shown = next((item for item in seen if item["deployed_sha"]), None)
            value = shown and shown["deployed_sha"]
        healthy = len(asked) == PROOFS and all(item["healthy"] for item in asked)
        checks = [
            base.check("running_change", shown and value == wanted, f"A source saw {what} changed on {service}.",
                       f"A source still sees another value for {what} on {service}." if shown else
                       f"No source has reported {what} of {service} since the change."),
            base.check("customer_request", healthy, f"{PROOFS} request checks of {doc['check_service']} in a row passed.",
                       f"{sum(bool(i['healthy']) for i in asked)} of the last {len(asked)} request checks of "
                       f"{doc['check_service']} since the change passed. {PROOFS} in a row are needed."),
            base.check("fresh", asked and shown and not asked[0]["stale"] and not shown["stale"], "These readings are fresh.",
                       "There are no fresh readings since the change."),
        ]
        settled = base.now() - datetime.fromisoformat(since) >= GRACE
        broken = (len(asked) == PROOFS and not any(i["healthy"] for i in asked)) or (shown and value != wanted)
        result = "verified" if all(c["ok"] for c in checks) else "not_recovered" if broken and settled else "waiting"
        return {"result": result, "checked_at": base.now().isoformat(), "checks": checks,
                "evidence_ids": sorted({item["evidence_id"] for item in [*([shown] if shown else []), *asked]})}

    def verify(self, workspace: str, plan_id: str, actor: str) -> Dict[str, Any]:
        with self._write() as db:
            row = self._row(db, workspace, plan_id)
            doc = json.loads(row.data)
            if row.state == "applied":
                found = doc["verification"] = self._proof(db, doc)
                self._save(db, row, doc, "applied" if found["result"] == "waiting" else found["result"])
                self._remember(db, row, doc, found["result"])
                if found["result"] != "waiting" or actor != base.SYSTEM:
                    self._note(db, doc, actor, "verification", {"waiting": "not_confirmed"}.get(found["result"], found["result"]),
                               base.failed(found["checks"]), evidence_ids=found["evidence_ids"])
            else:
                base.need(doc.get("applied_at"), "This change was not applied, so there is nothing to verify.")
        return self.get(workspace, plan_id, actor)

    def _remember(self, db: Any, row: Any, doc: Dict[str, Any], result: str) -> None:
        """Only a proven change becomes a verified solution, and one that failed takes the same earlier solution back."""
        if result in ("verified", "not_recovered"):
            incident = self.incidents.row(db, row.workspace, row.incident_id)
            if result == "verified":
                self.incidents.memory.keep(db, incident, self.incidents.cause(incident), doc)
            else:
                self.incidents.memory.failed(db, incident, doc)

    def reconcile(self, workspace: str, plan_id: str, given: Settlement, actor: str) -> Dict[str, Any]:
        """For what neither the executor nor the readings can answer. A person decides, with evidence from afterwards."""
        def step(db: Any, row: Any, doc: Dict[str, Any]) -> None:
            fits = {"applied": ("unknown",), "not_applied": ("unknown",), "not_recovered": ("applied",)}[given.outcome]
            base.need(row.state in fits, f"A plan that is {row.state.replace('_', ' ')} can't be settled as {given.outcome.replace('_', ' ')}.")
            seen = {item["evidence_id"]: item for service in {doc["service"], doc["check_service"]}
                    for item in self._seen(db, doc, service, since=doc["dispatched_at"])}
            proof = seen.get(given.evidence_id)
            base.need(proof and proof["received_at"] > doc["dispatched_at"],
                      f"Cite an observation of {doc['service']} from after the change was sent.", 422)
            doc["detail"] = given.reason
            if given.outcome == "applied":
                doc["applied_at"] = doc["dispatched_at"]  # the earliest it can have been
            self._save(db, row, doc, {"not_applied": "failed"}.get(given.outcome, given.outcome))
            self._remember(db, row, doc, given.outcome)
            self._note(db, doc, actor, "reconciliation", given.outcome, given.reason, evidence_ids=[given.evidence_id])

        self._attempt(workspace, plan_id, actor, "reconciliation", step)
        return self.get(workspace, plan_id, actor)

    def _over(self, row: Any, doc: Dict[str, Any]) -> Optional[Tuple[str, str]]:
        """Why an open plan can't go on: its time, policy or approver is gone."""
        if base.now() >= datetime.fromisoformat(row.expires_at):
            return "expired", "The time for this plan ran out. Propose the change again."
        if row.state == "approved" and not self.may_review(doc["approved_by"], row.workspace):
            return "invalidated", "The person who approved this may no longer do so."
        try:
            if find(row.workspace, row.environment).revision != doc["policy_revision"]:
                return "invalidated", "The policy changed after this was proposed. Propose the change again."
        except HTTPException:
            pass  # an unreadable policy allows nothing anyway, and may be a half-saved file
        return None

    def _lapse(self, db: Any, workspace: Optional[str] = None) -> None:
        """Ends plans whose time, policy or approver is gone. For good: a policy that is switched back revives nothing."""
        wanted = PlanRow.state.in_(OPEN)
        if workspace:
            wanted &= PlanRow.workspace == workspace
        for row in db.execute(select(PlanRow).where(wanted)).all():
            doc = json.loads(row.data)
            over = self._over(row, doc)
            if over:
                state, why = over
                doc["detail"] = why
                self._save(db, row, doc, state)
                self._note(db, doc, base.SYSTEM, "rejection", state, why)

    def follow_up(self) -> None:
        """What happens without a click: plans lapse, and sent ones are looked up and verified. Never sends anything."""
        with self._write() as db:
            self._lapse(db)
        with self._engine.connect() as db:
            rows = db.execute(select(PlanRow).where(PlanRow.state.in_(("executing", "unknown", "applied")))).all()
        for row in rows:
            doc = json.loads(row.data)
            if row.state == "applied":
                self.verify(row.workspace, row.id, base.SYSTEM)
                continue
            if row.state == "executing" and base.now() - datetime.fromisoformat(doc["dispatched_at"]) < STUCK:
                continue
            try:
                answer = executor.lookup(find(row.workspace, row.environment), row.id)
            except HTTPException:
                continue
            if answer is None:
                # Without a record it never began, and the executor refuses an approval that ran out. So it can't begin any more.
                over = base.now() >= datetime.fromisoformat(row.expires_at) + LATE
                answer = executor.Operation(plan_id=row.id, state="refused" if over else "unknown", detail=(
                    "The executor never started it, so nothing was changed." if over else "The executor has no record of it yet."))
            if answer.state == "in_progress" and row.state == "unknown":
                continue
            self._answered(row.workspace, row.id, answer, base.SYSTEM)

    # -- reading ------------------------------------------------------------------------------

    @staticmethod
    def _allowed(state: str, ready: bool, own: bool, actor: str) -> List[str]:
        """What this person could do right now, for showing only. Every step above checks again for itself."""
        roles = [] if actor == base.SYSTEM else roles_for(actor)
        return [action for action, role, possible in (
            ("approve", "reviewer", state == "proposed" and ready and not own),
            ("reject", "reviewer", state in OPEN),
            ("execute", "operator", state == "approved" and ready),
            ("verify", "operator", state == "applied"),
            ("reconcile", "operator", state in ("unknown", "applied")),
        ) if possible and role in roles]

    def _view(self, db: Any, row: Any, actor: str) -> Dict[str, Any]:
        doc = json.loads(row.data)
        state, checks, detail, own = row.state, [], doc["detail"], False
        if state in OPEN:
            try:
                policy = find(row.workspace, row.environment)
                checks, own = self._checks(db, row, doc, policy), policy.separate_approver and actor == doc["proposed_by"]
            except HTTPException as error:
                checks = [base.check("policy", False, "", str(error.detail))]
            state, detail = self._over(row, doc) or (state, detail)
        return {
            **{key: doc.get(key) for key in (
                "plan_id", "incident_id", "environment", "service", "check_service", "base_revision", "change", "evidence_ids",
                "reason", "tests", "rollback", "policy_revision", "expires_at", "proposed_by", "proposed_at", "approved_by",
                "approved_at", "dispatched_by", "dispatched_at", "applied_at", "verification")},
            "state": state, "plan_digest": doc["digest"], "detail": detail, "checks": checks,
            "allowed_actions": self._allowed(state, all(item["ok"] for item in checks), own, actor),
        }

    def get(self, workspace: str, plan_id: str, actor: str) -> Dict[str, Any]:
        with self._engine.connect() as db:
            return self._view(db, self._row(db, workspace, plan_id), actor)

    def list(self, workspace: str, limit: int, offset: int, actor: str, incident_id: Optional[str] = None) -> Dict[str, Any]:
        """Newest first."""
        mine = PlanRow.workspace == workspace
        if incident_id:
            mine &= PlanRow.incident_id == incident_id
        with self._engine.connect() as db:
            rows = db.execute(select(PlanRow).where(mine).order_by(PlanRow.created_at.desc(), PlanRow.id).limit(limit).offset(offset))
            return {"items": [self._view(db, row, actor) for row in rows.all()],
                    "total": db.scalar(select(func.count()).select_from(PlanRow).where(mine))}
